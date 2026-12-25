using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;
using TextBox = System.Windows.Controls.TextBox;
using UserControl = System.Windows.Controls.UserControl;
using Button = System.Windows.Controls.Button;
using Orientation = System.Windows.Controls.Orientation;
using FontFamily = System.Windows.Media.FontFamily;
using Clipboard = System.Windows.Clipboard;
using Moss.Native;

namespace Moss.Native;

internal sealed class DiagnosticsView : UserControl, IWorkspaceView
{
    public bool CanClose() => true;
    public void OnClosed() { }
    readonly TextBox _report = new() { IsReadOnly = true, TextWrapping = TextWrapping.Wrap, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, FontFamily = new FontFamily("Consolas"), FontSize = 11 };
    readonly Func<int, CancellationToken, Task<string>>? _runTest;
    public DiagnosticsView(Func<int, CancellationToken, Task<string>>? runTest = null)
    {
        _runTest = runTest;
        var root = new DockPanel { Margin = new Thickness(8) };
        Content = root;
        var buttons = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 8) };
        DockPanel.SetDock(buttons, Dock.Top);
        root.Children.Add(buttons);
        var copy = new Button { Content = "Copy diagnostics report", Margin = new Thickness(4) };
        copy.Click += (_, _) => { try { Clipboard.SetText(_report.Text); } catch { } };
        buttons.Children.Add(copy);
        var refresh = new Button { Content = "Refresh", Margin = new Thickness(4) };
        refresh.Click += (_, _) => BuildReport();
        buttons.Children.Add(refresh);
        var testAll = new Button { Content = "Test all installed", Margin = new Thickness(4) };
        testAll.Click += async (_, _) => await RunAllAsync();
        buttons.Children.Add(testAll);
        var scroll = new ScrollViewer { Content = _report, VerticalScrollBarVisibility = ScrollBarVisibility.Auto };
        root.Children.Add(scroll);
        BuildReport();
    }

    void BuildReport()
    {
        var sb = new System.Text.StringBuilder();
        sb.AppendLine("MOSS OCR Studio diagnostics");
        sb.AppendLine($"Date (UTC): {DateTime.UtcNow:O}");
        sb.AppendLine($".NET: {Environment.Version}");
        sb.AppendLine($"OS: {Environment.OSVersion}");
        var data = ModelRegistry.DataDirectory;
        sb.AppendLine($"Data dir: {data}");
        try
        {
            var root = Path.GetPathRoot(Path.GetFullPath(data)) ?? data;
            var drive = new DriveInfo(root);
            sb.AppendLine($"Disk free: {drive.AvailableFreeSpace / 1048576d:F0} MiB / {drive.TotalSize / 1048576d:F0} MiB on {root}");
        }
        catch (Exception ex) { sb.AppendLine($"Disk check failed: {ex.Message}"); }
        var hw = HardwareBackend.Detect();
        sb.AppendLine($"RAM: {hw.TotalPhysicalRamBytes / 1048576d:F0} MiB total, {hw.AvailablePhysicalRamBytes / 1048576d:F0} MiB free");
        sb.AppendLine($"VC++ runtime: {(File.Exists(Path.Combine(Environment.SystemDirectory, "vcruntime140.dll")) ? "present" : "MISSING")}");
        sb.AppendLine("Embedded Python runtimes:");
        foreach (var name in new[] { "ocrgraft-py312", "waraqa-py312", "rapidocr-ar-py312", "paddle-vl-py312", "easyocr" })
        {
            var p = Path.Combine(data, "runtimes", name, "python.exe");
            sb.AppendLine($"  {name}: {(File.Exists(p) ? "present" : "missing")}");
        }
        try
        {
            var langs = WindowsOcr.InstalledLanguagesAsync().GetAwaiter().GetResult();
            sb.AppendLine($"Windows OCR languages: {(langs.Count == 0 ? "none" : string.Join(", ", langs))}");
        }
        catch (Exception ex) { sb.AppendLine($"Windows OCR check failed: {ex.Message}"); }
        sb.AppendLine();
        sb.AppendLine("Engines (file-level state):");
        try
        {
            foreach (var m in ModelRegistry.Build(false, "unknown", Array.Empty<string>()).Where(x => x.Id is not ("auto" or "compare")))
                sb.AppendLine($"  {m.Name}: {m.StateLabel} ({m.SizeBytes / 1048576d:F1} MiB)");
        }
        catch (Exception ex) { sb.AppendLine($"Engine scan failed: {ex.Message}"); }
        _report.Text = sb.ToString();
    }

    async Task RunAllAsync()
    {
        if (_runTest is null) { _report.Text += "\n(no test delegate wired)"; return; }
        var sb = new System.Text.StringBuilder(_report.Text);
        sb.AppendLine();
        sb.AppendLine("=== Quick inference test (sample image) ===");
        var entries = ModelRegistry.Build(false, "unknown", Array.Empty<string>())
            .Where(x => x.Id is not ("auto" or "compare")).ToList();
        foreach (var m in entries)
        {
            int idx = m.EngineIndex;
            if (idx < 0) continue;
            // only test installed-looking engines (skip obvious not-installed)
            var cts = new CancellationTokenSource(TimeSpan.FromSeconds(30));
            var sw = System.Diagnostics.Stopwatch.StartNew();
            try
            {
                var text = await _runTest(idx, cts.Token);
                sw.Stop();
                var snippet = text.Length > 80 ? text[..80] + "…" : text;
                sb.AppendLine($"  {m.Name}: Ready · {sw.ElapsedMilliseconds} ms · \"{snippet}\"");
            }
            catch (OperationCanceledException)
            {
                sb.AppendLine($"  {m.Name}: Broken (timeout 30s)");
            }
            catch (Exception ex)
            {
                sb.AppendLine($"  {m.Name}: Broken ({ex.Message})");
            }
            _report.Text = sb.ToString();
        }
        sb.AppendLine("Done.");
        _report.Text = sb.ToString();
    }
}