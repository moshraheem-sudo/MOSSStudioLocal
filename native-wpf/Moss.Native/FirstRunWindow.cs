using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using Button = System.Windows.Controls.Button;
using TextBox = System.Windows.Controls.TextBox;
using ProgressBar = System.Windows.Controls.ProgressBar;
using Orientation = System.Windows.Controls.Orientation;
using Moss.Native;

namespace Moss.Native;

internal sealed class FirstRunWindow : Window
{
    public bool Finished { get; private set; }
    public FirstRunWindow(Action? openModelManager = null, Action? openDiagnostics = null)
    {
        Title = "First run – MOSS OCR Studio";
        Width = 520; Height = 400;
        WindowStartupLocation = WindowStartupLocation.CenterScreen;
        SetResourceReference(BackgroundProperty, "PanelBackground");
        SetResourceReference(ForegroundProperty, "ForegroundBrush");
        var panel = new StackPanel { Margin = new Thickness(16) };
        Content = panel;
        var hw = HardwareBackend.Detect();
        var rec = DiagnosticsHelper.RecommendEngine(hw.TotalPhysicalRamBytes);
        var titleBlock = new TextBlock { Text = "Welcome to MOSS OCR Studio", FontSize = 16, FontWeight = FontWeights.Bold, Margin = new Thickness(0, 0, 0, 8) };
        titleBlock.SetResourceReference(TextBlock.ForegroundProperty, "ForegroundBrush");
        panel.Children.Add(titleBlock);
        var recBlock = new TextBlock { Text = $"Recommended engine for this PC ({hw.TotalPhysicalRamBytes / 1073741824d:F1} GB RAM): {rec}", TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 8) };
        recBlock.SetResourceReference(TextBlock.ForegroundProperty, "ForegroundBrush");
        panel.Children.Add(recBlock);
        var step1Block = new TextBlock { Text = "Step 1: Download the recommended engine (size shown before download).", TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 4) };
        step1Block.SetResourceReference(TextBlock.ForegroundProperty, "MutedBrush");
        panel.Children.Add(step1Block);
        var progress = new ProgressBar { Height = 16, Margin = new Thickness(0, 0, 0, 8) };
        panel.Children.Add(progress);
        var dl = new Button { Content = "Open Model Manager (Download)", Margin = new Thickness(4), Padding = new Thickness(10, 6, 10, 6) };
        dl.Click += (_, _) => { openModelManager?.Invoke(); };
        panel.Children.Add(dl);
        var step2Block = new TextBlock { Text = "Step 2: Run the sample test to verify the engine.", TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 8, 0, 4) };
        step2Block.SetResourceReference(TextBlock.ForegroundProperty, "MutedBrush");
        panel.Children.Add(step2Block);
        var test = new Button { Content = "Run Diagnostics (sample test)", Margin = new Thickness(4), Padding = new Thickness(10, 6, 10, 6) };
        test.Click += (_, _) => { openDiagnostics?.Invoke(); };
        panel.Children.Add(test);
        var status = new TextBlock { Text = "Skippable. Click Done when finished.", TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 8, 0, 8) };
        status.SetResourceReference(TextBlock.ForegroundProperty, "MutedBrush");
        panel.Children.Add(status);
        var buttons = new StackPanel { Orientation = Orientation.Horizontal };
        var skip = new Button { Content = "Skip", Margin = new Thickness(4) };
        skip.Click += (_, _) => { Finished = false; Close(); };
        buttons.Children.Add(skip);
        var done = new Button { Content = "Done", Margin = new Thickness(4) };
        done.Click += (_, _) => { Finished = true; Close(); };
        buttons.Children.Add(done);
        panel.Children.Add(buttons);
    }
}