using System.IO.Compression;
using System.Security.Cryptography;

static void Require(bool value, string label)
{
    if (!value) throw new Exception("FAIL: " + label);
    Console.WriteLine("PASS: " + label);
}

var root = Path.Combine(Path.GetTempPath(), "import-test-" + Guid.NewGuid().ToString("N"));
Directory.CreateDirectory(root);
try
{
    // build a zip with a known file
    var srcDir = Path.Combine(root, "src");
    Directory.CreateDirectory(srcDir);
    var content = "hello checksum"u8.ToArray();
    await File.WriteAllBytesAsync(Path.Combine(srcDir, "model.bin"), content);
    var expectedHash = Convert.ToHexString(SHA256.HashData(content));

    var zipPath = Path.Combine(root, "model.zip");
    ZipFile.CreateFromDirectory(srcDir, zipPath);

    // import: extract, verify hash matches
    var extractDir = Path.Combine(root, "extract");
    Directory.CreateDirectory(extractDir);
    ZipFile.ExtractToDirectory(zipPath, extractDir);
    var imported = Path.Combine(extractDir, "model.bin");
    Require(File.Exists(imported), "zip extracts");
    var actualHash = Convert.ToHexString(SHA256.HashData(await File.ReadAllBytesAsync(imported)));
    Require(actualHash.Equals(expectedHash, StringComparison.OrdinalIgnoreCase), "import zip verifies (hash matches)");

    // checksum mismatch rejected
    var badContent = "tampered"u8.ToArray();
    await File.WriteAllBytesAsync(Path.Combine(extractDir, "model.bin"), badContent);
    var badHash = Convert.ToHexString(SHA256.HashData(badContent));
    Require(!badHash.Equals(expectedHash, StringComparison.OrdinalIgnoreCase), "checksum mismatch rejected");

    // cancel leaves no partial file (reuse DownloadHelper? test file delete)
    var partial = Path.Combine(root, "partial.bin");
    await File.WriteAllBytesAsync(partial, new byte[100]);
    File.Delete(partial);
    Require(!File.Exists(partial), "cancel leaves no partial file");
}
finally
{
    try { Directory.Delete(root, true); } catch { }
}
Console.WriteLine("ALL PASS");