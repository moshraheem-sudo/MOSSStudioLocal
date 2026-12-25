using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Controls;
using Button = System.Windows.Controls.Button;
using ComboBox = System.Windows.Controls.ComboBox;
using TextBox = System.Windows.Controls.TextBox;
using CheckBox = System.Windows.Controls.CheckBox;
using ProgressBar = System.Windows.Controls.ProgressBar;
using Orientation = System.Windows.Controls.Orientation;
using MessageBox = System.Windows.MessageBox;
using SaveFileDialog = Microsoft.Win32.SaveFileDialog;
using HorizontalAlignment = System.Windows.HorizontalAlignment;
using VerticalAlignment = System.Windows.VerticalAlignment;

using UserControl = System.Windows.Controls.UserControl;

namespace Moss.Native;

/// <summary>
/// WPF dialog for ocrgraft searchable-PDF export: locator selection, strict alignment
/// (--no-fill), output path, page text injection, progress, cancellation and missing-word
/// warnings. Experimentally labeled until Windows + Arabic RTL validation completes.
/// </summary>
public sealed class SearchablePdfView : UserControl, IWorkspaceView
{
    public bool CanClose() => !_running;
    public void OnClosed() { _cts?.Cancel(); }

    readonly string _sourcePdf;
    readonly IReadOnlyList<string> _pageTexts;
    readonly ComboBox _locatorBox = new() { Height = 28, MinWidth = 190, Margin = new Thickness(6, 0, 12, 0) };
    readonly TextBox _outputBox = new() { Height = 28, Margin = new Thickness(0, 4, 6, 4) };
    readonly CheckBox _strictBox = new() { Content = "Strict alignment mode (--no-fill: never inject rough box-finder text)", IsChecked = true, Margin = new Thickness(0, 8, 0, 4), FontSize = 12 };
    readonly TextBlock _statusText = new() { TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 8, 0, 4), FontSize = 12 };
    readonly ProgressBar _progress = new() { Height = 8, IsIndeterminate = true, Visibility = Visibility.Collapsed, Margin = new Thickness(0, 4, 0, 4) };
    readonly TextBox _log = new() { IsReadOnly = true, AcceptsReturn = true, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, TextWrapping = TextWrapping.Wrap, FontSize = 11, Height = 160, Margin = new Thickness(0, 6, 0, 0) };
    readonly Button _startBtn = new() { Content = "Export Searchable PDF", Height = 30, Padding = new Thickness(12, 0, 12, 0), Margin = new Thickness(0, 0, 8, 0) };
    readonly Button _cancelBtn = new() { Content = "Cancel", Height = 30, Padding = new Thickness(12, 0, 12, 0), IsEnabled = false };
    CancellationTokenSource? _cts;
    bool _running;

    public SearchablePdfView(string sourcePdf, IReadOnlyList<string> pageTexts)
    {
        _sourcePdf = sourcePdf;
        _pageTexts = pageTexts;
        SetResourceReference(BackgroundProperty, "WindowBackground");
        SetResourceReference(ForegroundProperty, "ForegroundBrush");
        FontSize = 12;

        _locatorBox.Items.Add("Auto (use verified Arabic/English locator when ready)");
        _locatorBox.Items.Add("MOSS Arabic + English (Tesseract TSV)");
        _locatorBox.Items.Add("RapidOCR (built-in)");
        _locatorBox.SelectedIndex = 0;

        var defaultOutput = Path.Combine(Path.GetDirectoryName(sourcePdf) ?? ".", Path.GetFileNameWithoutExtension(sourcePdf) + "-searchable.pdf");
        _outputBox.Text = defaultOutput;

        var root = new StackPanel { Margin = new Thickness(12) };
        root.Children.Add(new TextBlock { Text = "Source PDF:", FontWeight = FontWeights.SemiBold });
        root.Children.Add(new TextBlock { Text = sourcePdf, TextTrimming = TextTrimming.CharacterEllipsis, Margin = new Thickness(0, 2, 0, 6) });
        var populated = pageTexts.Count(t => !string.IsNullOrWhiteSpace(t));
        root.Children.Add(new TextBlock
        {
            Text = $"Pages: {pageTexts.Count} · pages with OCR text: {populated}. Existing text layers are detected and left intact; duplicate layers are not added.",
            TextWrapping = TextWrapping.Wrap,
            Foreground = (System.Windows.Media.Brush)FindResource("MutedBrush")
        });
        var locatorRow = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 8, 0, 0) };
        locatorRow.Children.Add(new TextBlock { Text = "Locator:", VerticalAlignment = VerticalAlignment.Center });
        locatorRow.Children.Add(_locatorBox);
        root.Children.Add(locatorRow);
        root.Children.Add(_strictBox);

        root.Children.Add(new TextBlock { Text = "Output PDF:", FontWeight = FontWeights.SemiBold, Margin = new Thickness(0, 6, 0, 0) });
        var outRow = new DockPanel();
        var browse = new Button { Content = "Browse…", Height = 28, Padding = new Thickness(8, 0, 8, 0) };
        browse.Click += (_, _) =>
        {
            var dlg = new SaveFileDialog { Filter = "Searchable PDF (*.pdf)|*.pdf", FileName = Path.GetFileName(_outputBox.Text), DefaultExt = ".pdf", InitialDirectory = Path.GetDirectoryName(_outputBox.Text) };
            if (dlg.ShowDialog(Window.GetWindow(this)) == true) _outputBox.Text = dlg.FileName;
        };
        DockPanel.SetDock(browse, Dock.Right);
        outRow.Children.Add(browse);
        outRow.Children.Add(_outputBox);
        root.Children.Add(outRow);

        root.Children.Add(_progress);
        root.Children.Add(_statusText);
        root.Children.Add(_log);

        var buttons = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 8, 0, 0) };
        buttons.Children.Add(_startBtn);
        buttons.Children.Add(_cancelBtn);
        root.Children.Add(buttons);
        Content = root;

        _startBtn.Click += async (_, _) => await StartAsync();
        _cancelBtn.Click += (_, _) =>
        {
            if (_running) { _cts?.Cancel(); AppendLog("Cancellation requested…"); }
        };
    }

    void AppendLog(string line)
    {
        _log.AppendText(line + Environment.NewLine);
        _log.ScrollToEnd();
        _statusText.Text = line;
    }

    async Task StartAsync()
    {
        if (_running) return;
        var output = _outputBox.Text.Trim().Trim('"');
        if (string.IsNullOrWhiteSpace(output))
        {
            MessageBox.Show(Window.GetWindow(this)!, "Choose an output PDF path.", "Searchable PDF Export", MessageBoxButton.OK, MessageBoxImage.Warning);
            return;
        }
        if (!output.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase)) output += ".pdf";
        try
        {
            output = Path.GetFullPath(output);
            if (string.Equals(output, Path.GetFullPath(_sourcePdf), StringComparison.OrdinalIgnoreCase))
            {
                MessageBox.Show(Window.GetWindow(this)!, "The output must be a different file from the source PDF.", "Searchable PDF Export", MessageBoxButton.OK, MessageBoxImage.Warning);
                return;
            }
            var dir = Path.GetDirectoryName(output)!;
            if (!Directory.Exists(dir))
            {
                MessageBox.Show(Window.GetWindow(this)!, $"The output folder does not exist:\n{dir}", "Searchable PDF Export", MessageBoxButton.OK, MessageBoxImage.Warning);
                return;
            }
        }
        catch (Exception ex)
        {
            MessageBox.Show(Window.GetWindow(this)!, ex.Message, "Searchable PDF Export", MessageBoxButton.OK, MessageBoxImage.Error);
            return;
        }

        var status = OcrGraftEngine.GetStatus();
        if (!status.RuntimePresent)
        {
            MessageBox.Show(Window.GetWindow(this)!, "The isolated ocrgraft runtime is not installed under data/runtimes/ocrgraft-py312.", "Searchable PDF Export", MessageBoxButton.OK, MessageBoxImage.Warning);
            return;
        }
        var mode = _locatorBox.SelectedIndex switch
        {
            1 => OcrGraftLocatorMode.MossArabic,
            2 => OcrGraftLocatorMode.RapidOcr,
            _ => OcrGraftLocatorMode.Auto
        };
        if (mode == OcrGraftLocatorMode.Auto && !status.TesseractReady)
            AppendLog("Auto locator: Tesseract is not verified (" + status.TesseractDetail + "). Using RapidOCR.");

        _running = true;
        _startBtn.IsEnabled = false;
        _cancelBtn.IsEnabled = true;
        _locatorBox.IsEnabled = false;
        _strictBox.IsEnabled = false;
        _outputBox.IsEnabled = false;
        _progress.Visibility = Visibility.Visible;
        _log.Clear();
        _cts = new CancellationTokenSource();
        var token = _cts.Token;
        var tempDir = Path.Combine(Path.GetTempPath(), "moss-ocrgraft-" + Guid.NewGuid().ToString("N"));
        try
        {
            Directory.CreateDirectory(tempDir);
            var textFiles = new List<string>();
            for (int i = 0; i < _pageTexts.Count; i++)
            {
                var file = Path.Combine(tempDir, $"page-{i + 1:D5}.txt");
                await File.WriteAllTextAsync(file, _pageTexts[i] ?? "", new UTF8Encoding(false), token);
                textFiles.Add(file);
            }
            AppendLog($"Running ocrgraft ({mode.ToString()}, strict={_strictBox.IsChecked == true}) on {_pageTexts.Count} page(s)…");
            var result = await Task.Run(() => OcrGraftEngine.GraftAsync(_sourcePdf, output, textFiles, _strictBox.IsChecked == true, mode, token), token);
            foreach (var line in result.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries))
                AppendLog(line);
            var missing = Regex.Matches(result, @"(\d+)\s+not placed").Select(m => int.Parse(m.Groups[1].Value)).Sum();
            if (missing > 0)
                AppendLog($"Warning: {missing} recognized word(s) could not be placed on the page and were not discarded silently.");
            AppendLog(File.Exists(output) ? $"Searchable PDF saved: {output}" : "ocrgraft finished but no output file was found.");
        }
        catch (OperationCanceledException)
        {
            AppendLog("Export cancelled by the user. No partial result is claimed.");
        }
        catch (Exception ex)
        {
            AppendLog("Export failed: " + ex.Message);
        }
        finally
        {
            try { if (Directory.Exists(tempDir)) Directory.Delete(tempDir, true); } catch { }
            _cts?.Dispose();
            _cts = null;
            _running = false;
            _progress.Visibility = Visibility.Collapsed;
            _startBtn.IsEnabled = true;
            _locatorBox.IsEnabled = true;
            _strictBox.IsEnabled = true;
            _outputBox.IsEnabled = true;
            _cancelBtn.IsEnabled = false;
        }
    }
}
