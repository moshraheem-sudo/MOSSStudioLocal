using System.Drawing;
using System.Drawing.Drawing2D;
using Moss.Native;

static class Program
{
    static int _failed;
    static void Check(bool ok, string name)
    {
        Console.WriteLine((ok ? "PASS: " : "FAIL: ") + name);
        if (!ok) _failed++;
    }

    static Bitmap MakeFixture(int w, int h, float angle, bool gradient, int seed = 7)
    {
        var bmp = new Bitmap(w, h, System.Drawing.Imaging.PixelFormat.Format24bppRgb);
        bmp.SetResolution(96, 96);
        using (var g = Graphics.FromImage(bmp))
        {
            g.Clear(Color.White);
            if (gradient)
            {
                using var brush = new LinearGradientBrush(new Rectangle(0, 0, w, h), Color.FromArgb(205, 205, 205), Color.White, 0f);
                g.FillRectangle(brush, 0, 0, w, h);
            }
            g.TranslateTransform(w / 2f, h / 2f);
            g.RotateTransform(angle);
            g.TranslateTransform(-w / 2f, -h / 2f);
            using var dark = new SolidBrush(Color.FromArgb(25, 25, 25));
            // Text-like horizontal bars (several "lines" of "words").
            for (int line = 0; line < 7; line++)
            {
                int y = 40 + line * (h - 80) / 7;
                for (int word = 0; word < 5; word++)
                {
                    int x = 40 + word * (w - 80) / 5;
                    g.FillRectangle(dark, x, y, (w - 80) / 7, 4 + (line % 3));
                }
            }
        }
        if (!gradient) { }
        // Add light salt noise.
        var rnd = new Random(seed);
        for (int i = 0; i < (w * h) / 400; i++)
        {
            int x = rnd.Next(w), y = rnd.Next(h);
            bmp.SetPixel(x, y, rnd.Next(2) == 0 ? Color.Black : Color.White);
        }
        return bmp;
    }

    static bool IsGray(Bitmap bmp)
    {
        for (int y = 0; y < bmp.Height; y += 17)
            for (int x = 0; x < bmp.Width; x += 17)
            {
                var c = bmp.GetPixel(x, y);
                if (c.R != c.G || c.G != c.B) return false;
            }
        return true;
    }

    static int Main()
    {
        using var straight = MakeFixture(600, 300, 0f, false);
        var straightAngle = ScanEnhancer.EstimateSkewDegrees(straight);
        Console.WriteLine($"straight angle = {straightAngle:F1}");
        Check(Math.Abs(straightAngle) <= 0.5, "straight text lines estimate ~0 degrees");

        using var skewed = MakeFixture(600, 300, 3f, true);
        var skewAngle = ScanEnhancer.EstimateSkewDegrees(skewed);
        Console.WriteLine($"skewed angle = {skewAngle:F1} (expected about +3)");
        Check(skewAngle >= 2.0 && skewAngle <= 4.0, "3-degree skewed text lines detected within 1 degree");

        var enhanced = ScanEnhancer.EnhanceWithInfo(skewed);
        Console.WriteLine($"enhanced size = {enhanced.Image.Width}x{enhanced.Image.Height}, scale={enhanced.UpscaleFactor:F2}, angle={enhanced.SkewDegrees:F1}, gray={enhanced.ResidualGrayMin:F0}-{enhanced.ResidualGrayMax:F0}");
        Check(enhanced.UpscaleFactor > 1.0 && enhanced.Image.Width > skewed.Width, "small image is upscaled toward ~300 DPI");
        Check(IsGray(enhanced.Image), "output is grayscale (R=G=B)");
        Check(enhanced.ResidualGrayMax - enhanced.ResidualGrayMin > 100, "illumination normalization + contrast stretch keep dark text on bright background");
        var residual = ScanEnhancer.EstimateSkewDegrees(enhanced.Image);
        Console.WriteLine($"residual skew after enhancement = {residual:F1}");
        Check(Math.Abs(residual) <= 1.0, "Enhanced output is deskewed (residual skew <= 1 degree)");
        enhanced.Image.Dispose();

        using var large = MakeFixture(1600, 900, -2f, true);
        var largeAngle = ScanEnhancer.EstimateSkewDegrees(large);
        Console.WriteLine($"large angle = {largeAngle:F1} (expected about -2)");
        Check(largeAngle <= -1.0 && largeAngle >= -3.0, "negative skew detected on larger image");
        var noEnhance = ScanEnhancer.EnhanceWithInfo(large);
        Console.WriteLine($"large enhanced size = {noEnhance.Image.Width}x{noEnhance.Image.Height}, scale={noEnhance.UpscaleFactor:F2}");
        Check(noEnhance.UpscaleFactor == 1.0 && noEnhance.Image.Width >= large.Width, "large image is neither upscaled nor downscaled");
        noEnhance.Image.Dispose();

        Console.WriteLine(_failed == 0 ? "PASS: scan enhancer suite" : $"FAIL: {_failed} checks");
        return _failed == 0 ? 0 : 1;
    }
}
