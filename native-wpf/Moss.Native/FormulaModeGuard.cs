using System.Text.RegularExpressions;

namespace Moss.Native;

internal static partial class FormulaModeGuard
{
    // A conservative page-shape hint. This is never an OCR or a hard rejection.
    internal static bool LooksLikeTextPage(byte[] gray, int width, int height, int stride)
    {
        if (width < 800 || height < 550 || stride < width || gray.Length < stride * height) return false;
        var xStep = Math.Max(1, width / 320);
        var yStep = Math.Max(1, height / 300);
        var activeRuns = 0;
        var inRun = false;
        for (var y = 0; y < height; y += yStep)
        {
            var dark = 0;
            var sampled = 0;
            for (var x = 0; x < width; x += xStep)
            {
                if (gray[y * stride + x] < 160) dark++;
                sampled++;
            }
            var active = dark >= Math.Max(5, sampled / 35) && dark < sampled * 3 / 4;
            if (active && !inRun) activeRuns++;
            inRun = active;
        }
        return activeRuns >= 7;
    }

    [GeneratedRegex(@"\\text\s*\{[^}]+\}")]
    private static partial Regex TextCommand();

    [GeneratedRegex(@"\\(?:quad|cdots)\b")]
    private static partial Regex SpacerCommand();

    internal static bool LooksLikeOrdinaryTextLatex(string output)
    {
        if (string.IsNullOrWhiteSpace(output)) return false;
        var textCommands = TextCommand().Matches(output);
        var spacerCount = SpacerCommand().Matches(output).Count;
        return textCommands.Count >= 2 && spacerCount >= 2;
    }
}
