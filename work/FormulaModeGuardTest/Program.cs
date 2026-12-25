using Moss.Native;

var page = Enumerable.Repeat((byte)255, 1200 * 900).ToArray();
for (var line = 0; line < 12; line++)
    for (var y = 65 + line * 60; y < 70 + line * 60; y++)
        for (var x = 100; x < 1050; x++) if (x % 4 == 0) page[y * 1200 + x] = 0;
var formula = Enumerable.Repeat((byte)255, 600 * 180).ToArray();
for (var y = 80; y < 90; y++) for (var x = 40; x < 560; x++) formula[y * 600 + x] = 0;

Require(FormulaModeGuard.LooksLikeTextPage(page, 1200, 900, 1200), "text page");
Require(!FormulaModeGuard.LooksLikeTextPage(formula, 600, 180, 600), "formula crop");
Require(FormulaModeGuard.LooksLikeOrdinaryTextLatex(@"\text{Share}\quad\text{Open}\cdots"), "ordinary words in LaTeX");
Require(!FormulaModeGuard.LooksLikeOrdinaryTextLatex(@"x^2 + y^2 = z^2"), "valid formula");
Console.WriteLine("PASS: 4 formula guard cases");

static void Require(bool condition, string name)
{
    if (!condition) throw new Exception("FAIL: " + name);
}
