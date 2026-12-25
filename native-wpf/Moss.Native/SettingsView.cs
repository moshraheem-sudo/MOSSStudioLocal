using System.Diagnostics;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using Button = System.Windows.Controls.Button;
using CheckBox = System.Windows.Controls.CheckBox;
using ComboBox = System.Windows.Controls.ComboBox;
using TextBox = System.Windows.Controls.TextBox;
using MessageBox = System.Windows.MessageBox;
using Orientation = System.Windows.Controls.Orientation;

using UserControl = System.Windows.Controls.UserControl;

namespace Moss.Native;

/// <summary>Internal Settings workspace: theme, interface direction, storage and engine diagnostics.</summary>
public sealed class SettingsView : UserControl, IWorkspaceView
{
    public SettingsView(Action applyDark, Action applyLight, Action<bool> setRtl, bool rtl,
        Func<string> dataDirectory, Action openDataFolder,
        bool improveArabic, Action<bool> setImproveArabic, bool showOriginal, Action<bool> setShowOriginal,
        bool enhanceScan = false, Action<bool>? setEnhanceScan = null,
        MemoryMode memoryMode = MemoryMode.Balanced, Action<MemoryMode>? setMemoryMode = null,
        bool tryAnywayWhenSmall = true, Action<bool>? setTryAnywayWhenSmall = null,
        string? tempCacheFolder = null, Action<string>? setTempCacheFolder = null,
        bool cleanPaddleResult = true, Action<bool>? setCleanPaddleResult = null)
    {
        SetResourceReference(BackgroundProperty, "WindowBackground");
        SetResourceReference(ForegroundProperty, "ForegroundBrush");
        FontSize = 12;
        var panel = new StackPanel { Margin = new Thickness(18), MaxWidth = 900, HorizontalAlignment = System.Windows.HorizontalAlignment.Left };
        panel.Children.Add(new TextBlock { Text = "Settings", FontSize = 20, FontWeight = FontWeights.SemiBold, Margin = new Thickness(0, 0, 0, 12) });

        panel.Children.Add(new TextBlock { Text = "Appearance", FontSize = 14, FontWeight = FontWeights.SemiBold, Margin = new Thickness(0, 6, 0, 6) });
        var themeRow = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 10) };
        var dark = new Button { Content = "Dark theme", Padding = new Thickness(12, 4, 12, 4), Margin = new Thickness(0, 0, 8, 0) };
        dark.Click += (_, _) => applyDark();
        var light = new Button { Content = "Light theme", Padding = new Thickness(12, 4, 12, 4) };
        light.Click += (_, _) => applyLight();
        themeRow.Children.Add(dark);
        themeRow.Children.Add(light);
        panel.Children.Add(themeRow);

        var rtlBox = new CheckBox { Content = "Right-to-left interface navigation (Arabic layout)", IsChecked = rtl, Margin = new Thickness(0, 0, 0, 12) };
        rtlBox.Checked += (_, _) => setRtl(true);
        rtlBox.Unchecked += (_, _) => setRtl(false);
        panel.Children.Add(rtlBox);
        panel.Children.Add(new TextBlock { Text = ModelRegistry.EngineProfileSuggestion(), TextWrapping = TextWrapping.Wrap, Foreground = (System.Windows.Media.Brush)FindResource("MutedBrush"), Margin = new Thickness(0, 0, 0, 12) });

        var improveBox = new CheckBox { Content = "Improve Arabic text", IsChecked = improveArabic, Margin = new Thickness(0, 0, 0, 8) };
        improveBox.Checked += (_, _) => setImproveArabic(true);
        improveBox.Unchecked += (_, _) => setImproveArabic(false);
        panel.Children.Add(improveBox);
        var originalBox = new CheckBox { Content = "Show original OCR text (before Arabic improvements)", IsChecked = showOriginal, Margin = new Thickness(0, 0, 0, 12) };
        originalBox.Checked += (_, _) => setShowOriginal(true);
        originalBox.Unchecked += (_, _) => setShowOriginal(false);
        panel.Children.Add(originalBox);

        var enhanceBox = new CheckBox
        {
            Content = "Enhance scan before OCR (deskew, grayscale, illumination normalization, denoise, upscale small images to ~300 DPI)",
            IsChecked = enhanceScan,
            ToolTip = "Off by default. Classic image processing only; no PyTorch restorers. Applied before leaf OCR engines.",
            Margin = new Thickness(0, 0, 0, 12)
        };
        enhanceBox.Checked += (_, _) => setEnhanceScan?.Invoke(true);
        enhanceBox.Unchecked += (_, _) => setEnhanceScan?.Invoke(false);
        panel.Children.Add(enhanceBox);

        var cleanPaddleBox = new CheckBox
        {
            Content = "Remove image tags and special tokens from results",
            IsChecked = cleanPaddleResult,
            ToolTip = "PaddleOCR-VL output cleanup (default ON): strips </s> and other special tokens, image-placeholder HTML and repeated degenerate text. Raw Markdown remains available in JSON export; Markdown export keeps image blocks.",
            Margin = new Thickness(0, 0, 0, 12)
        };
        cleanPaddleBox.Checked += (_, _) => setCleanPaddleResult?.Invoke(true);
        cleanPaddleBox.Unchecked += (_, _) => setCleanPaddleResult?.Invoke(false);
        panel.Children.Add(cleanPaddleBox);

        panel.Children.Add(new TextBlock { Text = "Memory", FontSize = 14, FontWeight = FontWeights.SemiBold, Margin = new Thickness(0, 6, 0, 6) });
        var memoryChoice = new ComboBox { Width = 180, Height = 28, HorizontalAlignment = System.Windows.HorizontalAlignment.Left,
            ItemsSource = Enum.GetValues<MemoryMode>(), SelectedItem = memoryMode, ToolTip = "Safe / Balanced / Aggressive" };
        memoryChoice.SelectionChanged += (_, _) => { if (memoryChoice.SelectedItem is MemoryMode selected) setMemoryMode?.Invoke(selected); };
        panel.Children.Add(memoryChoice);
        var trySmall = new CheckBox { Content = "Try anyway when short by a small amount", IsChecked = tryAnywayWhenSmall, Margin = new Thickness(0, 8, 0, 12) };
        trySmall.Checked += (_, _) => setTryAnywayWhenSmall?.Invoke(true);
        trySmall.Unchecked += (_, _) => setTryAnywayWhenSmall?.Invoke(false);
        panel.Children.Add(trySmall);

        panel.Children.Add(new TextBlock { Text = "Storage", FontSize = 14, FontWeight = FontWeights.SemiBold, Margin = new Thickness(0, 6, 0, 6) });
        panel.Children.Add(new TextBlock { Text = "Temp/cache folder", Margin = new Thickness(0, 0, 0, 4) });
        var tempInput = new TextBox { Text = tempCacheFolder ?? TempCache.ChooseDefaultFromMachine(), MinWidth = 420, Height = 28 };
        panel.Children.Add(tempInput);
        var tempStatus = new TextBlock { Text = TempCache.CheckDrive(tempInput.Text).Message, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 4, 0, 6) };
        var saveTemp = new Button { Content = "Use temp/cache folder", HorizontalAlignment = System.Windows.HorizontalAlignment.Left };
        saveTemp.Click += (_, _) => { setTempCacheFolder?.Invoke(tempInput.Text); tempStatus.Text = TempCache.CheckDrive(tempInput.Text).Message; };
        panel.Children.Add(saveTemp); panel.Children.Add(tempStatus);
        var pagefileStatus = PagefilePolicy.Check();
        panel.Children.Add(new TextBlock { Text = pagefileStatus.Message, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 6),
            Foreground = pagefileStatus.Ok ? (System.Windows.Media.Brush)FindResource("MutedBrush") : System.Windows.Media.Brushes.DarkOrange });
        var data = dataDirectory();
        panel.Children.Add(new TextBlock { Text = "Model and runtime folder: " + data, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 6) });
        var open = new Button { Content = "Open data folder", Padding = new Thickness(12, 4, 12, 4), HorizontalAlignment = System.Windows.HorizontalAlignment.Left };
        open.Click += (_, _) => openDataFolder();
        panel.Children.Add(open);
        var changeStorage = new Button { Content = "Change model folder…", Padding = new Thickness(12, 4, 12, 4), HorizontalAlignment = System.Windows.HorizontalAlignment.Left, Margin = new Thickness(0, 4, 0, 0) };
        changeStorage.Click += (_, _) =>
        {
            using var dialog = new System.Windows.Forms.FolderBrowserDialog { Description = "Choose a folder for models, runtimes and temp files" };
            if (dialog.ShowDialog() != System.Windows.Forms.DialogResult.OK) return;
            var current = dataDirectory();
            var target = dialog.SelectedPath;
            try
            {
                if (DataMigration.MigrateDataDirectory(current, target))
                {
                    System.IO.File.WriteAllText(DataMigration.StorageConfigPath, target);
                    MessageBox.Show(Window.GetWindow(this)!, "Model folder changed. Restart MOSS OCR Studio to use the new location. Existing files were copied.", "Storage", MessageBoxButton.OK, MessageBoxImage.Information);
                }
                else
                {
                    MessageBox.Show(Window.GetWindow(this)!, "Could not verify the copied files. The model folder was not changed.", "Storage", MessageBoxButton.OK, MessageBoxImage.Warning);
                }
            }
            catch (Exception ex) { MessageBox.Show(Window.GetWindow(this)!, ex.Message, "Storage", MessageBoxButton.OK, MessageBoxImage.Error); }
        };
        panel.Children.Add(changeStorage);
        panel.Children.Add(new TextBlock { Text = "Changing the folder copies existing files and requires a restart.", TextWrapping = TextWrapping.Wrap, Foreground = (System.Windows.Media.Brush)FindResource("MutedBrush"), Margin = new Thickness(0, 4, 0, 8) });

        panel.Children.Add(new TextBlock { Text = "PaddleOCR-VL engine", FontSize = 14, FontWeight = FontWeights.SemiBold, Margin = new Thickness(0, 14, 0, 6) });
        var hw = HardwareBackend.Detect();
        var st = PaddleVlEngine.GetStatus();
        panel.Children.Add(new TextBlock
        {
            Text = hw.Summary + "\n" +
                   $"Resolved backend: {st.ResolvedBackend} · GGUF: {(st.GgufModelPresent ? "ok" : "missing")} · mmproj: {(st.VisionProjectorPresent ? "ok" : "missing")} · " +
                   $"PP-DocLayoutV4: {(st.LayoutModelPresent ? "ok" : "missing")} · llama-server: {(st.LlamaServerPresent ? "ok" : "missing")}\n" +
                   "Backend, ports and service diagnostics are available inside the PaddleOCR-VL workspace under Advanced settings.",
            TextWrapping = TextWrapping.Wrap,
            Foreground = (System.Windows.Media.Brush)FindResource("MutedBrush")
        });

        panel.Children.Add(new TextBlock { Text = "About", FontSize = 14, FontWeight = FontWeights.SemiBold, Margin = new Thickness(0, 14, 0, 6) });
        var version = System.Reflection.Assembly.GetExecutingAssembly().GetName().Version;
        panel.Children.Add(new TextBlock
        {
            Text = $"MOSS OCR Studio · Version {version?.ToString(3) ?? "1.0.0"}\nOffline-capable OCR for Arabic and English documents.\n" +
                   "Existing settings, models and data folders from earlier MDocr v1.0 installations are preserved.",
            TextWrapping = TextWrapping.Wrap
        });

        Content = new ScrollViewer { Content = panel, VerticalScrollBarVisibility = ScrollBarVisibility.Auto };
    }

    public bool CanClose() => true;
    public void OnClosed() { }
}
