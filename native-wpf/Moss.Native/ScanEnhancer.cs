using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;

namespace Moss.Native;

/// <summary>
/// Optional classic "Enhance scan" pre-processing for OCR:
/// upscale small images toward ~300 DPI, grayscale, projection-profile deskew,
/// illumination normalization, mild median denoise and contrast stretch.
/// Uses only System.Drawing (already in the WPF/WinForms project); no PyTorch
/// restorers and no new dependencies. Off by default.
/// </summary>
public static class ScanEnhancer
{
    public sealed record Result(Bitmap Image, double SkewDegrees, double UpscaleFactor, double ResidualGrayMin, double ResidualGrayMax);

    public static Bitmap Enhance(Bitmap source) => EnhanceWithInfo(source).Image;

    public static Result EnhanceWithInfo(Bitmap source)
    {
        ArgumentNullException.ThrowIfNull(source);
        using var normalized = NormalizeInput(source);
        int w = normalized.Width, h = normalized.Height;

        // 1) Upscale only small images toward ~300 DPI; larger pages are already dense enough.
        double scale = 1.0;
        var smallImage = w < 1200 || h < 700;
        if (smallImage)
        {
            var dpi = source.HorizontalResolution;
            if (dpi >= 48 && dpi < 200) scale = 300.0 / dpi;
            if (w < 800 || h < 500) scale = Math.Max(scale, Math.Min(2.0, 1200.0 / Math.Max(1, w)));
            const long MaxTargetPixels = 12_000_000;
            if (scale > 1.0)
            {
                var pixels = (long)w * h * scale * scale;
                if (pixels > MaxTargetPixels) scale = Math.Sqrt(MaxTargetPixels / ((double)w * h));
            }
            scale = Math.Clamp(scale, 1.0, 3.0);
            if (scale < 1.05) scale = 1.0;
        }
        using var scaled = scale > 1.0
            ? Resize(normalized, (int)Math.Round(w * scale), (int)Math.Round(h * scale))
            : Clone(normalized);

        // 2) Estimate skew from the grayscale projection profile, then deskew.
        var gray = ToGray(scaled);
        var angle = EstimateSkewDegrees(gray, scaled.Width, scaled.Height);
        var deskewed = Math.Abs(angle) >= 0.4;
        using var oriented = deskewed ? Rotate(scaled, angle) : Clone(scaled);

        // 3) Grayscale + illumination normalization + mild denoise + contrast stretch.
        var work = ToGray(oriented);
        var ow = oriented.Width; var oh = oriented.Height;
        var normalizedLight = NormalizeIllumination(work, ow, oh);
        var denoised = Median3x3(normalizedLight, ow, oh);
        StretchContrast(denoised);
        long sum = 0; byte min = 255, max = 0;
        foreach (var b in denoised) { sum += b; if (b < min) min = b; if (b > max) max = b; }
        var result = FromGray(denoised, ow, oh);
        return new Result(result, angle, scale, min, max);
    }

    static Bitmap NormalizeInput(Bitmap source)
    {
        var rect = new Rectangle(0, 0, source.Width, source.Height);
        var result = new Bitmap(source.Width, source.Height, PixelFormat.Format24bppRgb);
        result.SetResolution(Math.Clamp(source.HorizontalResolution, 60f, 600f), Math.Clamp(source.VerticalResolution, 60f, 600f));
        using var g = Graphics.FromImage(result);
        g.Clear(Color.White);
        g.DrawImage(source, rect, 0, 0, source.Width, source.Height, GraphicsUnit.Pixel);
        return result;
    }

    static Bitmap Clone(Bitmap source)
    {
        var result = new Bitmap(source.Width, source.Height, PixelFormat.Format24bppRgb);
        result.SetResolution(source.HorizontalResolution, source.VerticalResolution);
        using var g = Graphics.FromImage(result);
        g.DrawImageUnscaled(source, 0, 0);
        return result;
    }

    static Bitmap Resize(Bitmap source, int width, int height)
    {
        var result = new Bitmap(width, height, PixelFormat.Format24bppRgb);
        result.SetResolution(Math.Clamp(source.HorizontalResolution * width / (float)source.Width, 72f, 600f),
            Math.Clamp(source.VerticalResolution * height / (float)source.Height, 72f, 600f));
        using var g = Graphics.FromImage(result);
        g.Clear(Color.White);
        g.InterpolationMode = InterpolationMode.HighQualityBicubic;
        g.SmoothingMode = SmoothingMode.HighQuality;
        g.PixelOffsetMode = PixelOffsetMode.HighQuality;
        g.DrawImage(source, new Rectangle(0, 0, width, height), 0, 0, source.Width, source.Height, GraphicsUnit.Pixel);
        return result;
    }

    static Bitmap Rotate(Bitmap source, double angleDegrees)
    {
        var rad = angleDegrees * Math.PI / 180.0;
        var cos = Math.Abs(Math.Cos(rad)); var sin = Math.Abs(Math.Sin(rad));
        var width = (int)Math.Ceiling(source.Width * cos + source.Height * sin);
        var height = (int)Math.Ceiling(source.Width * sin + source.Height * cos);
        var result = new Bitmap(Math.Max(1, width), Math.Max(1, height), PixelFormat.Format24bppRgb);
        result.SetResolution(source.HorizontalResolution, source.VerticalResolution);
        using var g = Graphics.FromImage(result);
        g.Clear(Color.White);
        g.InterpolationMode = InterpolationMode.HighQualityBicubic;
        g.SmoothingMode = SmoothingMode.HighQuality;
        g.PixelOffsetMode = PixelOffsetMode.HighQuality;
        g.TranslateTransform(result.Width / 2f, result.Height / 2f);
        g.RotateTransform((float)-angleDegrees);
        g.TranslateTransform(-source.Width / 2f, -source.Height / 2f);
        g.DrawImage(source, 0, 0, source.Width, source.Height);
        return result;
    }

    static byte[] ToGray(Bitmap source)
    {
        int w = source.Width, h = source.Height;
        var data = source.LockBits(new Rectangle(0, 0, w, h), ImageLockMode.ReadOnly, PixelFormat.Format24bppRgb);
        try
        {
            var bytes = new byte[w * h];
            var stride = data.Stride;
            var row = new byte[Math.Abs(stride)];
            for (var y = 0; y < h; y++)
            {
                System.Runtime.InteropServices.Marshal.Copy(data.Scan0 + y * stride, row, 0, row.Length);
                var off = y * w;
                for (var x = 0; x < w; x++)
                {
                    int b = row[x * 3], g = row[x * 3 + 1], r = row[x * 3 + 2];
                    bytes[off + x] = (byte)((r * 77 + g * 150 + b * 29) >> 8);
                }
            }
            return bytes;
        }
        finally { source.UnlockBits(data); }
    }

    static Bitmap FromGray(byte[] gray, int w, int h)
    {
        var bmp = new Bitmap(w, h, PixelFormat.Format24bppRgb);
        var data = bmp.LockBits(new Rectangle(0, 0, w, h), ImageLockMode.WriteOnly, PixelFormat.Format24bppRgb);
        try
        {
            var stride = data.Stride;
            var row = new byte[Math.Abs(stride)];
            for (var y = 0; y < h; y++)
            {
                var off = y * w;
                for (var x = 0; x < w; x++)
                {
                    var v = gray[off + x];
                    row[x * 3] = v; row[x * 3 + 1] = v; row[x * 3 + 2] = v;
                }
                System.Runtime.InteropServices.Marshal.Copy(row, 0, data.Scan0 + y * stride, row.Length);
            }
        }
        finally { bmp.UnlockBits(data); }
        return bmp;
    }

    static int OtsuThreshold(byte[] gray)
    {
        var hist = new int[256];
        foreach (var b in gray) hist[b]++;
        long total = gray.Length, sum = 0;
        for (var i = 0; i < 256; i++) sum += i * hist[i];
        long sumB = 0, wB = 0; double best = -1; var threshold = 128;
        for (var i = 0; i < 256; i++)
        {
            wB += hist[i]; if (wB == 0) continue;
            var wF = total - wB; if (wF == 0) break;
            sumB += i * hist[i];
            var mB = sumB / (double)wB; var mF = (sum - sumB) / (double)wF;
            var between = wB * (double)wF * (mB - mF) * (mB - mF);
            if (between > best) { best = between; threshold = i; }
        }
        return threshold;
    }

    /// <summary>Estimates document skew in degrees (positive = lines slope down to the right).</summary>
    public static double EstimateSkewDegrees(Bitmap bitmap)
    {
        using var normalized = NormalizeInput(bitmap);
        var gray = ToGray(normalized);
        return EstimateSkewDegrees(gray, normalized.Width, normalized.Height);
    }

    static double EstimateSkewDegrees(byte[] gray, int w, int h)
    {
        var threshold = OtsuThreshold(gray);
        var step = Math.Max(1, (int)Math.Sqrt(w * (double)h / 60000.0));
        var points = new List<(int X, int Y)>();
        for (var y = 0; y < h; y += step)
            for (var x = 0; x < w; x += step)
                if (gray[y * w + x] <= threshold) points.Add((x, y));
        var sampled = ((w + step - 1) / step) * ((h + step - 1) / step);
        if (points.Count < 40 || points.Count > sampled * 0.65) return 0;
        var half = w / 2.0;
        double bestAngle = 0, bestScore = -1;
        double[] broad = [-6, -5, -4, -3, -2, -1.5, -1, -0.5, 0, 0.5, 1, 1.5, 2, 3, 4, 5, 6];
        foreach (var candidate in broad)
        {
            var score = ProjectionScore(points, half, candidate, h);
            if (score > bestScore) { bestScore = score; bestAngle = candidate; }
        }
        for (var candidate = bestAngle - 0.4; candidate <= bestAngle + 0.4 + 1e-9; candidate += 0.1)
        {
            var score = ProjectionScore(points, half, candidate, h);
            if (score > bestScore) { bestScore = score; bestAngle = candidate; }
        }
        return Math.Round(bestAngle, 1);
    }

    static double ProjectionScore(List<(int X, int Y)> points, double halfWidth, double angle, int height)
    {
        var tan = Math.Tan(angle * Math.PI / 180.0);
        var hist = new int[height * 3];
        var offset = height;
        foreach (var (x, y) in points)
        {
            var row = (int)Math.Round(y - (x - halfWidth) * tan) + offset;
            if (row >= 0 && row < hist.Length) hist[row]++;
        }
        double score = 0;
        foreach (var count in hist) score += count * (double)count;
        return score;
    }

    static byte[] NormalizeIllumination(byte[] gray, int w, int h)
    {
        // Summed-area table for a local box background estimate.
        var integral = new long[(w + 1) * (h + 1)];
        for (var y = 0; y < h; y++)
        {
            long rowSum = 0;
            var row = y * w; var prev = y * (w + 1); var cur = (y + 1) * (w + 1);
            for (var x = 0; x < w; x++)
            {
                rowSum += gray[row + x];
                integral[cur + x + 1] = integral[prev + x + 1] + rowSum;
            }
        }
        var radius = Math.Max(12, Math.Max(w, h) / 24);
        var result = new byte[gray.Length];
        for (var y = 0; y < h; y++)
        {
            var y0 = Math.Max(0, y - radius); var y1 = Math.Min(h, y + radius + 1);
            var row = y * w;
            for (var x = 0; x < w; x++)
            {
                var x0 = Math.Max(0, x - radius); var x1 = Math.Min(w, x + radius + 1);
                var area = (long)(x1 - x0) * (y1 - y0);
                var sum = integral[y1 * (w + 1) + x1] - integral[y0 * (w + 1) + x1]
                        - integral[y1 * (w + 1) + x0] + integral[y0 * (w + 1) + x0];
                var background = Math.Max(1.0, sum / (double)area);
                var value = gray[row + x] * 255.0 / background;
                result[row + x] = (byte)Math.Clamp((int)Math.Round(value), 0, 255);
            }
        }
        return result;
    }

    static byte[] Median3x3(byte[] source, int w, int h)
    {
        if (w < 3 || h < 3) return (byte[])source.Clone();
        var horizontal = new byte[source.Length];
        var result = new byte[source.Length];
        for (var y = 0; y < h; y++)
        {
            var row = y * w;
            horizontal[row] = source[row];
            horizontal[row + w - 1] = source[row + w - 1];
            for (var x = 1; x < w - 1; x++)
                horizontal[row + x] = Middle(source[row + x - 1], source[row + x], source[row + x + 1]);
        }
        for (var x = 0; x < w; x++)
        {
            result[x] = horizontal[x];
            result[(h - 1) * w + x] = horizontal[(h - 1) * w + x];
        }
        for (var y = 1; y < h - 1; y++)
            for (var x = 0; x < w; x++)
                result[y * w + x] = Middle(horizontal[(y - 1) * w + x], horizontal[y * w + x], horizontal[(y + 1) * w + x]);
        return result;
    }

    static byte Middle(byte a, byte b, byte c)
    {
        if (a > b) (a, b) = (b, a);
        if (b > c) (b, c) = (c, b);
        if (a > b) (a, b) = (b, a);
        return b;
    }

    static void StretchContrast(byte[] gray)
    {
        if (gray.Length == 0) return;
        var hist = new int[256];
        foreach (var b in gray) hist[b]++;
        long lowTarget = (long)(gray.Length * 0.005), highTarget = (long)(gray.Length * 0.995);
        int low = 0, high = 255; long acc = 0;
        for (var i = 0; i < 256; i++) { acc += hist[i]; if (acc >= lowTarget) { low = i; break; } }
        acc = 0;
        for (var i = 0; i < 256; i++) { acc += hist[i]; if (acc >= highTarget) { high = i; break; } }
        if (high <= low || high - low < 12) return;
        var scale = 255.0 / (high - low);
        for (var i = 0; i < gray.Length; i++)
            gray[i] = (byte)Math.Clamp((int)Math.Round((gray[i] - low) * scale), 0, 255);
    }
}
