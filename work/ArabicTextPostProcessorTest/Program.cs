using Moss.Native;

Eq("السلام", ArabicTextPostProcessor.Process("ﺍﻟﺴﻼﻡ"), "presentation forms");
Eq("مرحبا", ArabicTextPostProcessor.Process("مرحبـا"), "tatweel");
Eq("مرحبا، العالم", ArabicTextPostProcessor.Process("مرحبا ،العالم"), "punctuation");
Eq("مرحبا بالعالم", ArabicTextPostProcessor.Process("مرحبا\nبالعالم"), "line wrap");
Eq("Hello 2026 مرحبا", ArabicTextPostProcessor.Process("Hello 2026 مرحبا"), "mixed text");
Eq("https://example.com/مرحبـا", ArabicTextPostProcessor.Process("https://example.com/مرحبـا"), "URL unchanged");
Eq("`مرحبـا`", ArabicTextPostProcessor.Process("`مرحبـا`"), "code unchanged");
Eq("كَتَبَ", ArabicTextPostProcessor.Process("كَتَبَ"), "diacritics retained");
var once = ArabicTextPostProcessor.Process("مرحبا ،العالم\nاليوم");
Eq(once, ArabicTextPostProcessor.Process(once), "idempotency");
Console.WriteLine("PASS: 9 Arabic post-processor cases");

static void Eq(string expected, string actual, string name)
{
    if (expected != actual) throw new Exception($"FAIL {name}: expected '{expected}', got '{actual}'");
}
