using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;

namespace Moss.Native;

internal static partial class ArabicTextPostProcessor
{
    internal sealed record Options(bool StripDiacritics = false, bool MergeWrappedLines = true,
        bool ConvertDigits = false, bool SearchMode = false);

    [GeneratedRegex(@"```[\s\S]*?```|`[^`\r\n]*`|https?://[^\s<>]+", RegexOptions.IgnoreCase)]
    private static partial Regex Protected();

    [GeneratedRegex(@"[ \t]*([،؛؟])[ \t]*")]
    private static partial Regex ArabicPunctuation();

    [GeneratedRegex(@"[ \t]+(?=[\)\]\}])|(?<=[\(\[\{])[ \t]+")]
    private static partial Regex BracketSpace();

    internal static string Process(string input, Options? options = null)
    {
        options ??= new Options();
        if (string.IsNullOrEmpty(input)) return input;
        var output = new StringBuilder(input.Length);
        var previous = 0;
        foreach (Match match in Protected().Matches(input))
        {
            output.Append(ProcessPlain(input[previous..match.Index], options));
            output.Append(match.Value);
            previous = match.Index + match.Length;
        }
        output.Append(ProcessPlain(input[previous..], options));
        return output.ToString();
    }

    static string ProcessPlain(string input, Options options)
    {
        var text = new StringBuilder(input.Length);
        foreach (var c in input)
        {
            if (c is >= '\u202A' and <= '\u202E' or '\u0640') continue;
            if (options.StripDiacritics && c is >= '\u064B' and <= '\u065F') continue;
            if (c is >= '\uFB50' and <= '\uFDFF' or >= '\uFE70' and <= '\uFEFF')
                text.Append(c.ToString().Normalize(NormalizationForm.FormKC));
            else if (options.ConvertDigits && c is >= '0' and <= '9') text.Append((char)('\u0660' + c - '0'));
            else text.Append(c);
        }
        var result = text.ToString();
        if (!ContainsArabic(result)) return result;
        result = ArabicPunctuation().Replace(result, m => m.Index > 0 && m.Index + m.Length < result.Length &&
            (IsArabic(result[Math.Max(0, m.Index - 1)]) || IsArabic(result[Math.Min(result.Length - 1, m.Index + m.Length)]))
                ? m.Groups[1].Value + " " : m.Value);
        result = BracketSpace().Replace(result, "");
        if (options.MergeWrappedLines) result = MergeLines(result);
        if (options.SearchMode) result = result.Replace('أ', 'ا').Replace('إ', 'ا').Replace('آ', 'ا')
            .Replace('ى', 'ي').Replace('ة', 'ه');
        return result;
    }

    static string MergeLines(string text)
    {
        var lines = text.Replace("\r\n", "\n").Split('\n');
        var output = new StringBuilder(text.Length);
        for (var i = 0; i < lines.Length; i++)
        {
            if (i > 0)
            {
                var previous = lines[i - 1].TrimEnd();
                var current = lines[i].TrimStart();
                var join = previous.Length > 0 && current.Length > 0 &&
                    IsArabic(previous[^1]) && IsArabic(current[0]) &&
                    !previous.EndsWith('؟') && !previous.EndsWith('؛') &&
                    !current.StartsWith('-') && !current.StartsWith('•');
                output.Append(join ? ' ' : '\n');
            }
            output.Append(lines[i]);
        }
        return output.ToString();
    }

    static bool ContainsArabic(string text) => text.Any(IsArabic);
    static bool IsArabic(char c) => c is >= '\u0600' and <= '\u06FF' or >= '\u0750' and <= '\u077F' or >= '\u08A0' and <= '\u08FF';
}
