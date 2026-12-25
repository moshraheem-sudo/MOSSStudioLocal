using System.IO;

namespace Moss.Native;

public static class DataMigration
{
    public static string StorageConfigPath => File.Exists(Path.Combine(AppContext.BaseDirectory, "no-models.flag"))
        ? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MossOCRStudio", "storage.txt")
        : Path.Combine(AppContext.BaseDirectory, "storage.txt");

    public static void MigrateDataDirectoryIfNeeded()
    {
        try
        {
            if (File.Exists(StorageConfigPath)) return;
            if (!string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("MOSS_DATA_DIR"))) return;
            var oldDir = Path.Combine(AppContext.BaseDirectory, "data");
            var newDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MossOCRStudio");
            if (!Directory.Exists(oldDir)) return;
            if (Directory.Exists(newDir) && Directory.EnumerateFileSystemEntries(newDir).Any()) return;
            Directory.CreateDirectory(newDir);
            CopyDirectory(oldDir, newDir);
            if (!DirectoriesMatch(oldDir, newDir)) return;
            try { Directory.Delete(oldDir, true); } catch { }
        }
        catch { }
    }

    public static bool MigrateDataDirectory(string source, string target)
    {
        try
        {
            if (string.IsNullOrWhiteSpace(source) || string.IsNullOrWhiteSpace(target)) return false;
            if (string.Equals(Path.GetFullPath(source), Path.GetFullPath(target), StringComparison.OrdinalIgnoreCase)) return true;
            Directory.CreateDirectory(target);
            CopyDirectory(source, target);
            return DirectoriesMatch(source, target);
        }
        catch { return false; }
    }

    public static void CopyDirectory(string source, string target)
    {
        Directory.CreateDirectory(target);
        foreach (var dir in Directory.GetDirectories(source, "*", SearchOption.AllDirectories))
        {
            var rel = Path.GetRelativePath(source, dir);
            Directory.CreateDirectory(Path.Combine(target, rel));
        }
        foreach (var file in Directory.GetFiles(source, "*", SearchOption.AllDirectories))
        {
            var rel = Path.GetRelativePath(source, file);
            var dest = Path.Combine(target, rel);
            Directory.CreateDirectory(Path.GetDirectoryName(dest)!);
            if (!File.Exists(dest) || new FileInfo(dest).Length != new FileInfo(file).Length)
                File.Copy(file, dest, true);
        }
    }

    public static bool ResolveKeepModels(bool? userChoice) => userChoice ?? true;

    public static bool DirectoriesMatch(string source, string target)
    {
        try
        {
            var sourceFiles = Directory.GetFiles(source, "*", SearchOption.AllDirectories)
                .Select(p => Path.GetRelativePath(source, p)).OrderBy(x => x).ToList();
            var targetFiles = Directory.GetFiles(target, "*", SearchOption.AllDirectories)
                .Select(p => Path.GetRelativePath(target, p)).OrderBy(x => x).ToList();
            if (sourceFiles.Count != targetFiles.Count) return false;
            for (int i = 0; i < sourceFiles.Count; i++)
            {
                if (!string.Equals(sourceFiles[i], targetFiles[i], StringComparison.Ordinal)) return false;
                var s = new FileInfo(Path.Combine(source, sourceFiles[i]));
                var t = new FileInfo(Path.Combine(target, targetFiles[i]));
                if (!t.Exists || s.Length != t.Length) return false;
            }
            return true;
        }
        catch { return false; }
    }
}