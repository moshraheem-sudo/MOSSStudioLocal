from pathlib import Path

root = Path('native-wpf/Moss.Native')

# ---- MainWindow.xaml ----
p = root / 'MainWindow.xaml'
s = p.read_text(encoding='utf-8')
s = s.replace('Title="MDocr v1.0"', 'Title="MOSS OCR Studio"')
s = s.replace('<MenuItem Header="_Help"><MenuItem Header="_About MDocr…" Click="About_Click"/></MenuItem>',
              '<MenuItem Header="_Settings" Click="Settings_Click"/>\n            <MenuItem Header="_Help"><MenuItem Header="_About MOSS OCR Studio…" Click="About_Click"/></MenuItem>')
s = s.replace('<Button Height="34" Margin="3,0" Padding="8,4" FontSize="12" Click="ModelManager_Click" ToolTip="Model integrity, installation, and storage">',
              '<Button Height="34" Margin="3,0" Padding="8,4" FontSize="12" Click="ModelManager_Click" ToolTip="Model integrity, installation, and storage" AutomationProperties.Name="Open Model Manager">')
s = s.replace('<Button Height="34" Margin="3,0" Padding="8,4" FontSize="12" Click="OpenPaddleVlWorkbench_Click" ToolTip="Open PaddleOCR-VL-1.8 interactive workbench (6 modes + PP-DocLayoutV4)">',
              '<Button Height="34" Margin="3,0" Padding="8,4" FontSize="12" Click="OpenPaddleVlWorkbench_Click" ToolTip="Open PaddleOCR-VL-1.8 workspace (6 modes + PP-DocLayoutV4)" AutomationProperties.Name="Open PaddleOCR-VL Workspace">')
s = s.replace('<TextBlock Text="PaddleOCR-VL Workbench"/>', '<TextBlock Text="PaddleOCR-VL"/>')
old_start = '        <Grid>\n            <Grid.ColumnDefinitions><ColumnDefinition x:Name="PagesColumn"'
new_start = '        <Grid>\n            <Grid x:Name="MainWorkspace">\n            <Grid.ColumnDefinitions><ColumnDefinition x:Name="PagesColumn"'
assert old_start in s, 'main grid start not found'
s = s.replace(old_start, new_start, 1)
old_end = '            </Border>\n        </Grid>\n    </DockPanel>\n</Window>'
new_end = '''            </Border>
            </Grid>
            <Border x:Name="WorkspaceOverlay" Visibility="Collapsed" Background="{DynamicResource WindowBackground}">
                <DockPanel>
                    <Border x:Name="WorkspaceHeader" DockPanel.Dock="Top" Background="{DynamicResource PanelBackground}" BorderBrush="{DynamicResource BorderBrush}" BorderThickness="0,0,0,1" Padding="8,6">
                        <DockPanel>
                            <Button x:Name="WorkspaceBackButton" DockPanel.Dock="Left" Style="{StaticResource SecondaryButton}" Height="32" Padding="12,0" Click="WorkspaceBack_Click" AutomationProperties.Name="Back" ToolTip="Return to the main workspace">
                                <StackPanel Orientation="Horizontal"><TextBlock Text="←" Margin="0,0,6,0" FontSize="14"/><TextBlock Text="Back" FontWeight="SemiBold"/></StackPanel>
                            </Button>
                            <TextBlock x:Name="WorkspaceTitle" FontSize="15" FontWeight="SemiBold" VerticalAlignment="Center" Margin="12,0,0,0" TextTrimming="CharacterEllipsis"/>
                        </DockPanel>
                    </Border>
                    <ContentControl x:Name="WorkspaceContent" Focusable="False"/>
                </DockPanel>
            </Border>
        </Grid>
    </DockPanel>
</Window>'''
assert old_end in s, 'main grid end not found'
s = s.replace(old_end, new_end, 1)
p.write_text(s, encoding='utf-8')

# ---- MainWindow.xaml.cs ----
p = root / 'MainWindow.xaml.cs'
s = p.read_text(encoding='utf-8')
old_about = '''        MessageBox.Show(this, $"MDocr v1.0\\nVersion {version?.ToString(3) ?? "1.0.0"}\\nDocument OCR for Arabic and English.",
            "About MDocr", MessageBoxButton.OK, MessageBoxImage.Information);'''
new_about = '''        MessageBox.Show(this, $"MOSS OCR Studio\\nVersion {version?.ToString(3) ?? "1.0.0"}\\nOffline-capable OCR for Arabic and English documents.\\nExisting MDocr v1.0 settings, models and data folders are preserved.",
            "About MOSS OCR Studio", MessageBoxButton.OK, MessageBoxImage.Information);'''
assert old_about in s, 'about not found'
s = s.replace(old_about, new_about)
s = s.replace('menu.Items.Add("Show MDocr v1.0"', 'menu.Items.Add("Show MOSS OCR Studio"')
s = s.replace('menu.Items.Add("Exit MDocr v1.0"', 'menu.Items.Add("Exit MOSS OCR Studio"')
s = s.replace('Text = "MDocr v1.0 · Smart Snip"', 'Text = "MOSS OCR Studio · Smart Snip"')
s = s.replace('Title = "MDocr Smart Snip"', 'Title = "MOSS OCR Studio Smart Snip"')
s = s.replace('    double _pagesWidth = 125, _resultsWidth = 390;',
              '    double _pagesWidth = 125, _resultsWidth = 390;\n    bool _uiRtl;\n    UIElement? _workspaceView;\n    Action? _workspaceClosed;')
old_restore = '''                if (root.TryGetProperty("default_engine", out var engine) && engine.TryGetInt32(out var index) && index is >= 0 and <= 16)
                    OcrEngineChoice.SelectedIndex = index;
            }
        }
        catch (Exception ex) { Debug.WriteLine($"Ignoring invalid UI preferences: {ex.Message}"); }
        _editorFontLoaded = true;'''
new_restore = '''                if (root.TryGetProperty("default_engine", out var engine) && engine.TryGetInt32(out var index) && index is >= 0 and <= 16)
                    OcrEngineChoice.SelectedIndex = index;
                if (root.TryGetProperty("ui_direction", out var dir) && dir.ValueKind == JsonValueKind.String)
                    _uiRtl = string.Equals(dir.GetString(), "rtl", StringComparison.OrdinalIgnoreCase);
            }
        }
        catch (Exception ex) { Debug.WriteLine($"Ignoring invalid UI preferences: {ex.Message}"); }
        ApplyUiDirection();
        _editorFontLoaded = true;'''
assert old_restore in s, 'restore not found'
s = s.replace(old_restore, new_restore)
old_pvl = '''    void OpenPaddleVlWorkbench_Click(object sender, RoutedEventArgs e)
    {
        var win = new PaddleVlWorkbenchWindow { Owner = this };
        win.Show();
    }'''
new_pvl = '''    void OpenPaddleVlWorkbench_Click(object sender, RoutedEventArgs e)
    {
        ShowWorkspace("PaddleOCR-VL Workspace", new PaddleVlWorkspaceView());
    }'''
assert old_pvl in s, 'pvl handler not found'
s = s.replace(old_pvl, new_pvl)
old_search = '''        var dialog = new SearchablePdfExportWindow(_pdf, texts) { Owner = this };
        dialog.ShowDialog();
    }'''
new_search = '''        ShowWorkspace("Searchable PDF Export", new SearchablePdfView(_pdf, texts));
    }'''
assert old_search in s, 'searchable handler not found'
s = s.replace(old_search, new_search)
start = s.find('    async void ModelManager_Click(object sender, RoutedEventArgs e)')
end = s.find('    async Task StartModelDownload()')
assert start >= 0 and end > start, 'ModelManager_Click not found'
new_mm = '''    void ModelManager_Click(object sender, RoutedEventArgs e)
    {
        if (_extractRunning || _downloadRunning) { StatusText.Content = "Finish extraction or download first."; return; }
        var manager = new ModelManagerView(
            async () => { await CheckModel(); UpdateSelectedModelLabels(SelectedEngine()); return _modelReady; },
            async () => { await StartModelDownload(); return _modelReady; },
            () => _modelReady,
            () => { _modelReady = false; try { _worker?.Kill(true); _worker?.Dispose(); } catch { } _worker = null; StopEasyOcr(); try { _nuqtaWorker?.StopAsync().GetAwaiter().GetResult(); } catch { } },
            request => Call(request),
            async index =>
            {
                await CheckPaddle();
                await CheckPaddleProfiles();
                await CheckTesseract();
                CheckEasy();
                CheckNuqtaProfiles();
                if (!EngineSelectable((EngineKind)index)) throw new InvalidOperationException("Verify this engine first.");
                OcrEngineChoice.SelectedIndex = index;
                SaveUiSetting("default_engine", index);
            },
            OcrEngineChoice.SelectedIndex,
            OcrEasyVerifyAsync,
            RunNuqtaBenchmarkAsync,
            () => _nuqtaWorker?.StopAsync() ?? Task.CompletedTask);
        manager.ProgressSource = () => ProgressLabel.Text;
        ShowWorkspace("Model Manager", manager, () => _ = RefreshAfterModelManagerAsync());
    }

    async Task RefreshAfterModelManagerAsync()
    {
        if (!_modelReady) await CheckModel();
        await CheckPaddle();
        await CheckPaddleProfiles();
        await CheckTesseract();
        CheckEasy();
        CheckNuqtaProfiles();
        _lastEngineIndex = OcrEngineChoice.SelectedIndex;
        UpdateSelectedModelLabels(SelectedEngine());
    }

    internal void ShowWorkspace(string title, UIElement view, Action? onClosed = null)
    {
        if (_workspaceView is IWorkspaceView current && !current.CanClose())
        {
            StatusText.Content = "Finish or cancel the current operation before leaving.";
            return;
        }
        if (_workspaceView is IWorkspaceView previous) previous.OnClosed();
        _workspaceView = view;
        _workspaceClosed = onClosed;
        WorkspaceTitle.Text = title;
        WorkspaceContent.Content = view;
        WorkspaceOverlay.Visibility = Visibility.Visible;
        ApplyUiDirection();
        if (view is ModelManagerView manager)
            manager.Navigate = (t, v) =>
            {
                if (!manager.CanClose()) { StatusText.Content = "Finish or cancel the current operation before leaving."; return; }
                manager.OnClosed();
                ShowWorkspace(t, v);
            };
        WorkspaceBackButton.Focus();
    }

    void WorkspaceBack_Click(object sender, RoutedEventArgs e)
    {
        if (_workspaceView is IWorkspaceView view && !view.CanClose())
        {
            StatusText.Content = "Finish or cancel the current operation before going back.";
            return;
        }
        if (_workspaceView is IWorkspaceView closing) closing.OnClosed();
        _workspaceView = null;
        WorkspaceContent.Content = null;
        WorkspaceOverlay.Visibility = Visibility.Collapsed;
        var callback = _workspaceClosed;
        _workspaceClosed = null;
        callback?.Invoke();
    }

    void Settings_Click(object sender, RoutedEventArgs e)
    {
        var view = new SettingsView(
            () => SetTheme("Dark"),
            () => SetTheme("Light"),
            rtl => { _uiRtl = rtl; SaveUiSetting("ui_direction", rtl ? "rtl" : "ltr"); ApplyUiDirection(); },
            _uiRtl,
            () => ResolveDataDirectory(),
            () => { var dir = ResolveDataDirectory(); Directory.CreateDirectory(dir); Process.Start(new ProcessStartInfo(dir) { UseShellExecute = true }); });
        ShowWorkspace("Settings", view);
    }

    void ApplyUiDirection()
    {
        if (WorkspaceOverlay is null) return;
        WorkspaceOverlay.FlowDirection = _uiRtl ? FlowDirection.RightToLeft : FlowDirection.LeftToRight;
    }

'''
s = s[:start] + new_mm + s[end:]
p.write_text(s, encoding='utf-8')

# ---- App.xaml.cs branding ----
p = root / 'App.xaml.cs'
s = p.read_text(encoding='utf-8').replace('MDocr v1.0', 'MOSS OCR Studio')
p.write_text(s, encoding='utf-8')

# ---- csproj branding ----
p = root / 'Moss.Native.csproj'
s = p.read_text(encoding='utf-8')
s = s.replace('<Product>MDocr</Product><Title>MDocr v1.0</Title><Description>MDocr document OCR application</Description>',
              '<Product>MOSS OCR Studio</Product><Title>MOSS OCR Studio</Title><Description>MOSS OCR Studio document OCR application</Description>')
p.write_text(s, encoding='utf-8')

# ---- installer branding ----
for name in ['installer/MDocr-v1.0-RC1.iss', 'installer/MOSS_OCR_Studio.iss']:
    p = Path(name)
    s = p.read_text(encoding='utf-8')
    s = s.replace('#define AppName "MDocr"', '#define AppName "MOSS OCR Studio"')
    s = s.replace('#define MyAppName "MDocr"', '#define MyAppName "MOSS OCR Studio"')
    s = s.replace('AppPublisher=MDocr', 'AppPublisher=MOSS OCR Studio')
    s = s.replace('AppPublisher={#MyAppPublisher}', 'AppPublisher=MOSS OCR Studio')
    s = s.replace('#define MyAppPublisher "MDocr"', '#define MyAppPublisher "MOSS OCR Studio"')
    s = s.replace('DefaultDirName={autopf}\\MDocr', 'DefaultDirName={autopf}\\MOSS OCR Studio')
    s = s.replace('DefaultDirName={autopf}\\{#MyAppName}', 'DefaultDirName={autopf}\\MOSS OCR Studio')
    s = s.replace('DefaultGroupName=MDocr', 'DefaultGroupName=MOSS OCR Studio')
    s = s.replace('OutputBaseFilename=MDocr-v1.0-Setup', 'OutputBaseFilename=MOSS-OCR-Studio-1.0.0-Setup')
    s = s.replace('OutputBaseFilename=MDocr-v{#MyAppVersion}-Setup', 'OutputBaseFilename=MOSS-OCR-Studio-v{#MyAppVersion}-Setup')
    s = s.replace('Name: "{group}\\MDocr"', 'Name: "{group}\\MOSS OCR Studio"')
    s = s.replace('Name: "{autodesktop}\\MDocr"', 'Name: "{autodesktop}\\MOSS OCR Studio"')
    s = s.replace('Description: "Launch MDocr"', 'Description: "Launch MOSS OCR Studio"')
    p.write_text(s, encoding='utf-8')
print('main window and branding patched')
