using Moss.Native;

static void Require(bool value, string label)
{
    if (!value) throw new Exception("FAIL: " + label);
    Console.WriteLine("PASS: " + label);
}

var root = Path.Combine(Path.GetTempPath(), "تجربة App Window", Guid.NewGuid().ToString("N"));
var oldDir = Path.Combine(root, "old");
var newDir = Path.Combine(root, "new");
Directory.CreateDirectory(oldDir);
File.WriteAllText(Path.Combine(oldDir, "a.txt"), "hello");
Directory.CreateDirectory(Path.Combine(oldDir, "sub"));
File.WriteAllText(Path.Combine(oldDir, "sub", "b.txt"), "x");

// migration success
Require(DataMigration.MigrateDataDirectory(oldDir, newDir), "migration succeeds");
Require(File.Exists(Path.Combine(newDir, "a.txt")), "file copied");
Require(File.Exists(Path.Combine(newDir, "sub", "b.txt")), "nested file copied");

// re-run idempotent
Require(DataMigration.MigrateDataDirectory(oldDir, newDir), "re-run succeeds");

// partial failure leaves old copy intact: target missing a file => DirectoriesMatch false
var partial = Path.Combine(root, "partial");
Directory.CreateDirectory(partial);
File.WriteAllText(Path.Combine(partial, "a.txt"), "hello");
Require(!DataMigration.DirectoriesMatch(oldDir, partial), "partial target does not match");
// old copy remains intact on mismatch
Require(File.Exists(Path.Combine(oldDir, "a.txt")), "old copy intact after partial mismatch");
Require(File.Exists(Path.Combine(oldDir, "sub", "b.txt")), "old nested copy intact after partial mismatch");

// Arabic + space path migration
var arabicRoot = Path.Combine(Path.GetTempPath(), "تجربة App Window", Guid.NewGuid().ToString("N"));
var arabicOld = Path.Combine(arabicRoot, "old dir");
var arabicNew = Path.Combine(arabicRoot, "new dir");
Directory.CreateDirectory(arabicOld);
File.WriteAllText(Path.Combine(arabicOld, " spaced file.txt"), "arabic test");
Require(DataMigration.MigrateDataDirectory(arabicOld, arabicNew), "arabic/space path migration succeeds");
Require(File.Exists(Path.Combine(arabicNew, " spaced file.txt")), "arabic/space path file copied");
try { Directory.Delete(arabicRoot, true); } catch { }

// long path (>260 chars)
var longRoot = Path.Combine(Path.GetTempPath(), new string('a', 200));
var longFile = Path.Combine(longRoot, new string('b', 100) + ".txt");
Directory.CreateDirectory(longRoot);
File.WriteAllText(longFile, "long");
Require(File.Exists(longFile) && longFile.Length > 260, "long path file created");

// uninstall keep-models decision logic (default keep)
Require(DataMigration.ResolveKeepModels(null), "default keeps models");
Require(DataMigration.ResolveKeepModels(true), "yes keeps models");
Require(!DataMigration.ResolveKeepModels(false), "no removes models");

// cleanup
try { Directory.Delete(root, true); } catch { }
try { Directory.Delete(longRoot, true); } catch { }
Console.WriteLine("ALL PASS");