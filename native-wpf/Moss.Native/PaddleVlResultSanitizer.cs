using System.Diagnostics;
using System.Text;
using System.Text.RegularExpressions;

namespace Moss.Native;

/// <summary>Counts of presentation-only cleanups applied to a recognition result.</summary>
internal sealed record PaddleVlSanitizationStats(
    int SpecialTokensRemoved,
    int ImageBlocksRemoved,
    int RepetitionSpansCollapsed,
    int FormulaNoiseRemoved)
{
    public bool AnyRepetition => RepetitionSpansCollapsed > 0 || FormulaNoiseRemoved > 0;
}

/// <summary>
/// Presentation-only cleanup for PaddleOCR-VL output. It never changes model
/// weights, layout coordinates, Arabic/English letters, or Unicode direction marks.
/// Safe to call repeatedly; the result is idempotent.
/// </summary>
internal static partial class PaddleVlResultSanitizer
{
    public const int DefaultMinRepeats = 5;

    [GeneratedRegex(@"</s>|<s>|<pad>|<unk>|<\|[^|\r\n]{1,64}\|>", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant)]
    private static partial Regex SpecialToken();

    [GeneratedRegex(@"<div\b[^>]*>\s*<img\b[^>]*?/?>\s*</div>", RegexOptions.IgnoreCase | RegexOptions.Singleline | RegexOptions.CultureInvariant)]
    private static partial Regex ImageDiv();

    [GeneratedRegex(@"<img\b[^>]*?/?>", RegexOptions.IgnoreCase | RegexOptions.Singleline | RegexOptions.CultureInvariant)]
    private static partial Regex ImageTag();

    [GeneratedRegex(@"!\[[^\]]*\]\([^)]*\)", RegexOptions.CultureInvariant)]
    private static partial Regex MarkdownImage();

    [GeneratedRegex(@"\r?\n[ \t]*(\r?\n[ \t]*){2,}", RegexOptions.CultureInvariant)]
    private static partial Regex ExcessiveBlankLines();

    [GeneratedRegex(@"[ \t]+(?=\r?\n)", RegexOptions.CultureInvariant)]
    private static partial Regex TrailingWhitespace();

    [GeneratedRegex(@"\\[A-Za-z]+", RegexOptions.CultureInvariant)]
    private static partial Regex LatexCommand();

    private const string MarkdownSyntaxOnly = "-=*_#~|+.:;`";

    internal static (string Text, bool Changed) Clean(
        string source,
        bool ignoreImageBlocks = true,
        int minRepeats = DefaultMinRepeats,
        Action<string>? log = null)
    {
        var (text, changed, stats) = CleanWithStats(source, ignoreImageBlocks, minRepeats);
        if (changed && log is not null)
            log($"special_tokens={stats.SpecialTokensRemoved} image_blocks={stats.ImageBlocksRemoved} " +
                $"repetition_spans={stats.RepetitionSpansCollapsed} formula_noise={stats.FormulaNoiseRemoved}");
        return (text, changed);
    }

    internal static (string Text, bool Changed, PaddleVlSanitizationStats Stats) CleanWithStats(
        string source,
        bool ignoreImageBlocks = true,
        int minRepeats = DefaultMinRepeats)
    {
        if (string.IsNullOrEmpty(source))
            return (source ?? "", false, new PaddleVlSanitizationStats(0, 0, 0, 0));

        var specialTokens = 0;
        var imageBlocks = 0;
        var result = SpecialToken().Replace(source, _ =>
        {
            specialTokens++;
            return "";
        });

        if (ignoreImageBlocks)
        {
            result = ImageDiv().Replace(result, _ =>
            {
                imageBlocks++;
                return "";
            });
            result = ImageTag().Replace(result, _ =>
            {
                imageBlocks++;
                return "";
            });
            result = MarkdownImage().Replace(result, _ =>
            {
                imageBlocks++;
                return "";
            });
        }

        var (collapsed, spans, noise) = CollapseRepetitions(result, Math.Max(2, minRepeats));
        result = collapsed;
        result = ExcessiveBlankLines().Replace(result, "\n\n");
        result = TrailingWhitespace().Replace(result, "");
        result = result.Trim();

        var changed = !string.Equals(source, result, StringComparison.Ordinal);
        var stats = new PaddleVlSanitizationStats(specialTokens, imageBlocks, spans, noise);
        if (changed)
            Debug.WriteLine($"[PaddleVlSanitizer] cleaned result: special_tokens={specialTokens} " +
                            $"image_blocks={imageBlocks} repetition_spans={spans} formula_noise={noise}");
        return (result, changed, stats);
    }

    static (string Text, int Spans, int NoiseRemoved) CollapseRepetitions(string text, int minRepeats)
    {
        minRepeats = Math.Max(2, minRepeats);
        var spans = 0;
        var noiseRemoved = 0;
        // A unit of 1..40 non-newline characters repeated minRepeats+ times in a row.
        var inlinePattern = @"([^\r\n]{1,40}?)\1{" + (minRepeats - 1).ToString(System.Globalization.CultureInfo.InvariantCulture) + @",}";
        var inlineRegex = new Regex(inlinePattern, RegexOptions.CultureInvariant);
        // The same unit repeated on consecutive lines (for example a formula glyph
        // leaking once per line) is also a generation loop.
        var linePattern = @"(?<![^\r\n])([^\r\n]{1,40})(?:\r?\n\1){" + (minRepeats - 1).ToString(System.Globalization.CultureInfo.InvariantCulture) + @",}";
        var lineRegex = new Regex(linePattern, RegexOptions.CultureInvariant);

        // Fenced code blocks are kept verbatim: repeated code lines are legitimate.
        var segments = Regex.Split(text, @"(```[\s\S]*?```|~~~[\s\S]*?~~~)");
        for (var segmentIndex = 0; segmentIndex < segments.Length; segmentIndex++)
        {
            var part = segments[segmentIndex];
            if (part.Length == 0) continue;
            if (part.StartsWith("```", StringComparison.Ordinal) || part.StartsWith("~~~", StringComparison.Ordinal))
                continue;

            for (var pass = 0; pass < 32; pass++)
            {
                var changed = false;
                var sourceAtPass = part;
                part = inlineRegex.Replace(part, match =>
                {
                    var unit = match.Groups[1].Value;
                    if (PreserveRepeatedUnit(unit)) return match.Value;
                    // Never collapse zeros/separators inside an ordinary number such as 1000000.
                    if (IsDecimalFragment(sourceAtPass, match.Index, match.Length, unit)) return match.Value;
                    changed = true;
                    spans++;
                    if (IsMathSymbolNoise(unit))
                    {
                        noiseRemoved++;
                        return "";
                    }
                    return unit;
                });
                part = lineRegex.Replace(part, match =>
                {
                    var unit = match.Groups[1].Value;
                    if (string.IsNullOrWhiteSpace(unit) || PreserveRepeatedUnit(unit)) return match.Value;
                    // Only letter/digit or math-symbol lines are treated as model loops;
                    // bare braces/brackets in code-like text are left intact.
                    var meaningful = false;
                    foreach (var ch in unit)
                        if (char.IsLetterOrDigit(ch)) { meaningful = true; break; }
                    var mathNoise = !meaningful && IsMathSymbolNoise(unit);
                    if (!meaningful && !mathNoise) return match.Value;
                    changed = true;
                    spans++;
                    if (mathNoise)
                    {
                        noiseRemoved++;
                        return "";
                    }
                    return unit;
                });
                if (!changed) break;
            }
            segments[segmentIndex] = part;
        }
        return (string.Concat(segments), spans, noiseRemoved);
    }

    static bool IsDecimalFragment(string text, int index, int length, string unit)
    {
        var trimmed = unit.Trim();
        if (trimmed.Length == 0) return false;
        foreach (var ch in trimmed)
            if (!(char.IsDigit(ch) || ch is '.' or ',' or ' '))
                return false;
        var before = index > 0 ? text[index - 1] : '\0';
        var after = index + length < text.Length ? text[index + length] : '\0';
        return char.IsDigit(before) || char.IsDigit(after);
    }

    static bool PreserveRepeatedUnit(string unit)
    {
        if (string.IsNullOrWhiteSpace(unit)) return true;
        var meaningful = false;
        foreach (var ch in unit)
        {
            if (char.IsWhiteSpace(ch) || MarkdownSyntaxOnly.Contains(ch))
                continue;
            meaningful = true;
            break;
        }
        // Markdown rules, list markers, ellipses, code fences and indentation stay intact.
        return !meaningful;
    }

    static bool IsMathSymbolNoise(string unit)
    {
        // Remove LaTeX commands first so "$ \downarrow $" is recognized as symbol noise,
        // not as ordinary English letters.
        var withoutCommands = LatexCommand().Replace(unit, "");
        var hasMathMarker = false;
        var builder = new StringBuilder();
        foreach (var ch in withoutCommands)
        {
            if (char.IsWhiteSpace(ch)) continue;
            if ("\\$^_=+*/<>|~".Contains(ch) || char.IsSymbol(ch) || char.IsPunctuation(ch))
            {
                if ("\\$^_=+*/<>|~".Contains(ch) || ch is '↓' or '↑' or '→' or '←' or '∑' or '√')
                    hasMathMarker = true;
                continue;
            }
            builder.Append(ch);
        }
        if (!hasMathMarker) return false;
        foreach (var ch in builder.ToString())
            if (char.IsLetterOrDigit(ch)) return false;
        return true;
    }
}
