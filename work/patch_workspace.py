from pathlib import Path

path = Path(r"D:\App Window\MOSS OCR Studio\native-wpf\Moss.Native\PaddleVlWorkspaceView.cs")
s = path.read_text(encoding="utf-8")

def replace_span(s, start, end, new):
    i = s.index(start)
    j = s.index(end, i)
    return s[:i] + new + s[j:]

clear_and_sync = '''    void ClearDocumentState()
    {
        try { _docCts?.Cancel(); } catch { }
        _documentVersion = -1;
        _sessionDocumentVersion = -1;
        _sessionId = null;
        _hasDocument = false;
        _docKind = "none";
        _docPath = null;
        _docDisplay = "";
        _pageCount = 0;
        _page = 1;
        _imageWidth = _imageHeight = 0;
        _regions = [];
        _lastResultText = "";
        _resultBox.Clear();
        _preview.Source = null;
        _overlay.Children.Clear();
        _emptyState.Visibility = Visibility.Visible;
        _pageLabel.Text = "No document";
        _progressState = "Idle";
        _progress.Visibility = Visibility.Collapsed;
        if (!_closed)
        {
            SetStatus(Localized(
                "Open a PDF or image, paste from the clipboard, or drop a file here. PaddleOCR-VL starts automatically when you click Recognize.",
                "افتح ملف PDF أو صورة أو الصق من الحافظة أو أفلت ملفاً هنا. يبدأ PaddleOCR-VL تلقائياً عند الضغط على Recognize."), false);
            UpdateButtons();
        }
    }

    async Task SyncDocumentAsync()
    {
        if (_closed) return;
        MainWindow.DocumentSnapshot snap;
        try { snap = _owner.GetDocumentSnapshot(); }
        catch (Exception ex) { App.LogError("PaddleVL.GetDocumentSnapshot", ex); ShowError("Could not read the active document: " + ex.Message); return; }
        if (!snap.HasDocument)
        {
            if (_hasDocument || _documentVersion != -1) ClearDocumentState();
            return;
        }
        if (snap.Version == _documentVersion) return;

        try { _docCts?.Cancel(); } catch { }
        var docCts = new CancellationTokenSource();
        _docCts = docCts;
        var token = docCts.Token;
        _sessionId = null;
        _sessionDocumentVersion = -1;

        _documentVersion = snap.Version;
        _hasDocument = true;
        _docKind = snap.Kind;
        _docPath = snap.Path;
        _docDisplay = string.IsNullOrWhiteSpace(snap.DisplayName) ? (snap.Path is not null ? Path.GetFileName(snap.Path) : "Document") : snap.DisplayName;
        _pageCount = Math.Max(1, snap.PageCount);
        _page = Math.Clamp(snap.CurrentPage + 1, 1, _pageCount);
        _regions = [];
        _lastResultText = "";
        _resultBox.Clear();
        _preview.Source = null;
        _overlay.Children.Clear();
        _imageWidth = _imageHeight = 0;
        _emptyState.Visibility = Visibility.Collapsed;
        _pageLabel.Text = $"{_page} / {_pageCount}";
        _progressState = "Loading preview…";
        ApplyStatusBrush(false);
        SetStatus($"Loading {_docDisplay}…", false);
        UpdateButtons();

        var previewOk = await LoadLocalPageAsync(token);
        if (token.IsCancellationRequested || _closed || _documentVersion != snap.Version) return;

        _progressState = previewOk ? "Ready" : "Preview error";
        if (previewOk)
            SetStatus(Localized(
                $"Loaded {_docDisplay} · {_pageCount} page(s). Preview ready. Click Recognize when you are ready.",
                $"تم تحميل {_docDisplay} · {_pageCount} صفحة. المعاينة جاهزة. اضغط Recognize عندما تكون جاهزاً."), false);
        UpdateButtons();
        SyncOwnerStatus(false);
    }

'''

s = replace_span(s, "    void ClearDocumentState()", "    async Task<bool> LoadLocalPageAsync", clear_and_sync)

navigate_and_session = '''    async Task NavigateAsync(int targetPage)
    {
        if (_closed || _busy || !_hasDocument) return;
        targetPage = Math.Clamp(targetPage, 1, Math.Max(1, _pageCount));
        if (targetPage == _page) return;
        _page = targetPage;
        _regions = [];
        _lastResultText = "";
        _resultBox.Clear();
        _overlay.Children.Clear();
        _pageLabel.Text = $"{_page} / {_pageCount}";
        _progressState = $"Loading page {_page}…";
        SetStatus($"Loading page {_page} of {_pageCount}…", false);
        UpdateButtons();
        try { _docCts?.Cancel(); } catch { }
        var cts = new CancellationTokenSource();
        _docCts = cts;
        var ok = await LoadLocalPageAsync(cts.Token);
        if (cts.Token.IsCancellationRequested || _closed || !ok) return;
        _progressState = "Ready";
        SetStatus(Localized(
            $"Page {_page} of {_pageCount} · {_docDisplay}. Preview ready. Click Recognize.",
            $"الصفحة {_page} من {_pageCount} · {_docDisplay}. المعاينة جاهزة. اضغط Recognize."), false);
        UpdateButtons();
        SyncOwnerStatus(false);
    }

'''
s = replace_span(s, "    async Task NavigateAsync(int targetPage)", "    static string MimeFor", navigate_and_session)

# Replace stale ellipsis helper if still present, keep signature ASCII-safe.
old_trim_start = "    static string TrimForMessage(string? text, int max = 300)"
old_trim_end = "    async Task PrepareSessionCoreAsync(long version)"
trim = '''    static string TrimForMessage(string? text, int max = 300)
    {
        if (string.IsNullOrWhiteSpace(text)) return "(no details)";
        var normalized = string.Join(" ", text.Split(['\\r', '\\n'], StringSplitOptions.RemoveEmptyEntries)).Trim();
        return normalized.Length <= max ? normalized : normalized[..max] + "…";
    }

'''
s = replace_span(s, old_trim_start, old_trim_end, trim)

prepare_and_recognize = '''    sealed class BackendRequestException : Exception
    {
        public bool Recoverable { get; }
        public BackendRequestException(string message, bool recoverable) : base(message) => Recoverable = recoverable;
    }

    static bool IsRecoverableEngineFailure(Exception ex) => ex switch
    {
        PaddleVlMemoryException => false,
        PaddleVlProcessExitException => true,
        HttpRequestException => true,
        IOException => true,
        TaskCanceledException => true,
        BackendRequestException backend => backend.Recoverable,
        _ => false
    };

    void ResetEngineStateForRecovery()
    {
        _engineGeneration++;
        _idleTimer.Stop();
        try { _host.Stop(); } catch (Exception ex) { App.LogError("PaddleVL.RecoveryStop", ex); }
        _baseUri = null;
        _engineReady = false;
        _engineState = "Stopped";
        _pipelineWarm = false;
        _sessionId = null;
        _sessionDocumentVersion = -1;
    }

    async Task EnsureSessionAsync(long version, CancellationToken token)
    {
        if (_closed) throw new OperationCanceledException(token);
        if (_baseUri is null || !_host.IsRunning)
            throw new HttpRequestException("PaddleOCR-VL engine is not running.");
        if (_sessionId is not null && _sessionDocumentVersion == version) return;
        var baseUri = _baseUri;
        _progressState = "Uploading document…";
        SetStatus(Localized(
            $"Preparing {_docDisplay} for PaddleOCR-VL recognition…",
            $"جارٍ تجهيز {_docDisplay} للتعرف باستخدام PaddleOCR-VL…"), false);
        UpdateButtons();

        byte[] bytes;
        string fileName;
        string mime;
        if (_docPath is not null && File.Exists(_docPath))
        {
            bytes = await File.ReadAllBytesAsync(_docPath, token);
            fileName = Path.GetFileName(_docPath);
            mime = _docKind == "pdf" ? "application/pdf" : MimeFor(_docPath);
        }
        else
        {
            var image = _owner.GetCurrentDocumentImage()
                ?? throw new InvalidOperationException("No image is loaded in the document workspace.");
            bytes = await Task.Run(() => EncodePng(image), token);
            fileName = "clipboard-image.png";
            mime = "image/png";
        }
        if (_closed || token.IsCancellationRequested || version != _documentVersion) throw new OperationCanceledException(token);

        using var form = new MultipartFormDataContent();
        var content = new ByteArrayContent(bytes);
        content.Headers.ContentType = new MediaTypeHeaderValue(mime);
        form.Add(content, "file", fileName);
        using var response = await _http.PostAsync(new Uri(baseUri, "api/sessions"), form, token);
        var responseText = await response.Content.ReadAsStringAsync(token);
        if (_closed || token.IsCancellationRequested || version != _documentVersion) throw new OperationCanceledException(token);
        if (!response.IsSuccessStatusCode)
        {
            var code = (int)response.StatusCode;
            throw new BackendRequestException(
                $"Backend returned {code} {response.ReasonPhrase}: {TrimForMessage(responseText)}",
                code >= 500 || code == 408 || code == 429);
        }
        using var doc = JsonDocument.Parse(responseText);
        var sessionId = doc.RootElement.GetProperty("id").GetString();
        if (string.IsNullOrWhiteSpace(sessionId)) throw new InvalidDataException("Backend did not return a session id.");
        var serverPages = doc.RootElement.TryGetProperty("page_count", out var pc) && pc.TryGetInt32(out var count) && count > 0 ? count : _pageCount;
        if (_closed || token.IsCancellationRequested || version != _documentVersion) throw new OperationCanceledException(token);

        _sessionId = sessionId;
        _sessionDocumentVersion = version;
        if (serverPages > _pageCount)
        {
            _pageCount = serverPages;
            _page = Math.Clamp(_page, 1, _pageCount);
            _pageLabel.Text = $"{_page} / {_pageCount}";
        }
    }

    async Task RecognizeAsync()
    {
        if (_closed || _busy || !_hasDocument) return;
        var (task, label) = Modes[Math.Max(0, _modeBox.SelectedIndex)];
        _lastMode = task;
        _busy = true;
        _recognizing = true;
        _workCts = new CancellationTokenSource();
        var token = _workCts.Token;
        var version = _documentVersion;
        var page = _page;
        _idleTimer.Stop();
        _progressState = $"Recognizing page {page}…";
        UpdateButtons();
        SetStatus(Localized($"Running {label} on page {page}…", $"جارٍ تشغيل {label} على الصفحة {page}…"), false);
        var watch = Stopwatch.StartNew();
        try
        {
            JsonElement root = default;
            var completed = false;
            Exception? firstFailure = null;
            for (var attempt = 0; attempt < 2 && !completed; attempt++)
            {
                token.ThrowIfCancellationRequested();
                if (_closed || version != _documentVersion) throw new OperationCanceledException(token);
                try
                {
                    // Always recheck memory and start/recover the engine automatically on Recognize.
                    await EnsureStartedAsync(token);
                    _host.RequireRecognitionMemory(_pipelineWarm);
                    await EnsureSessionAsync(version, token);
                    token.ThrowIfCancellationRequested();
                    if (_closed || version != _documentVersion) throw new OperationCanceledException(token);
                    _progressState = $"Recognizing page {page}…";
                    SetStatus(Localized(
                        $"Running {label} on page {page}…",
                        $"جارٍ تشغيل {label} على الصفحة {page}…"), false);
                    _host.RecordEvent("recognition_started", _host.SampleProcesses(), note:
                        $"{label} page {page} · pipeline {(_pipelineWarm ? "warm" : "cold")} · {_host.ActivePlan?.ShortSettings}");

                    var payload = JsonSerializer.Serialize(new { page, task, max_tokens = 2048, force = true });
                    using var content = new StringContent(payload, Encoding.UTF8, "application/json");
                    using var response = await _http.PostAsync(new Uri(_baseUri!, $"api/sessions/{_sessionId}/ocr"), content, token);
                    var responseText = await response.Content.ReadAsStringAsync(token);
                    token.ThrowIfCancellationRequested();
                    if (!response.IsSuccessStatusCode)
                    {
                        var code = (int)response.StatusCode;
                        throw new BackendRequestException(
                            $"Backend returned {code} {response.ReasonPhrase}: {TrimForMessage(responseText)}",
                            code >= 500 || code == 408 || code == 429);
                    }
                    using var doc = JsonDocument.Parse(responseText);
                    root = doc.RootElement.Clone();
                    completed = true;
                    _pipelineWarm = true;
                }
                catch (Exception ex) when (attempt == 0 && !token.IsCancellationRequested && !_closed && IsRecoverableEngineFailure(ex))
                {
                    firstFailure = ex;
                    App.LogError("PaddleVL.RecognizeRetry", ex);
                    _host.RecordEvent("recognition_retry", _host.SampleProcesses(), elapsedSeconds: watch.Elapsed.TotalSeconds,
                        outcome: ex.GetType().Name,
                        note: "Engine/session connection failed once; restarting PaddleOCR-VL automatically and retrying once.");
                    ResetEngineStateForRecovery();
                    SetStatus(Localized(
                        "Engine connection was interrupted. Restarting PaddleOCR-VL and retrying automatically…",
                        "انقطع الاتصال بالمحرك. جارٍ إعادة تشغيل PaddleOCR-VL وإعادة المحاولة تلقائياً…"), false);
                    UpdateButtons();
                }
            }
            if (!completed) throw firstFailure ?? new InvalidOperationException("Recognition did not complete.");
            token.ThrowIfCancellationRequested();
            if (_closed || version != _documentVersion) return;
            ProcessRecognitionResponse(root, label, page, watch.Elapsed);
        }
        catch (OperationCanceledException)
        {
            if (!_closed)
            {
                _progressState = "Cancelled";
                SetStatus(Localized(
                    "Recognition cancelled. The page preview and any previous result remain available.",
                    "تم إلغاء التعرف. تبقى معاينة الصفحة وأي نتيجة سابقة متاحة."), false);
            }
        }
        catch (Exception ex)
        {
            if (!_closed)
            {
                App.LogError("PaddleVL.Recognize", ex);
                _progressState = "Recognition failed";
                _host.RecordEvent("recognition_failed", _host.SampleProcesses(), elapsedSeconds: watch.Elapsed.TotalSeconds,
                    outcome: ex.GetType().Name, note: ex.Message);
                SetStatus(DescribeFailure(ex), true);
                UpdateAdvanced();
            }
        }
        finally
        {
            _busy = false;
            _recognizing = false;
            _workCts?.Dispose();
            _workCts = null;
            if (!_closed)
            {
                UpdateButtons();
                SyncOwnerStatus(_progressState.Contains("failed", StringComparison.OrdinalIgnoreCase));
            }
        }
    }

    void ProcessRecognitionResponse(JsonElement root, string label, int page, TimeSpan wall)
    {
        var text = root.TryGetProperty("text", out var t) ? t.GetString() ?? "" : "";
        var markdown = root.TryGetProperty("markdown", out var m) ? m.GetString() ?? "" : "";
        _lastResultText = string.IsNullOrWhiteSpace(markdown) ? text : markdown;
        _resultBox.Text = _lastResultText;
        _regions = [];
        if (root.TryGetProperty("regions", out var regions) && regions.ValueKind == JsonValueKind.Array)
            foreach (var region in regions.EnumerateArray()) _regions.Add(region.Clone());
        if (root.TryGetProperty("image_width", out var iw) && iw.TryGetInt32(out var width) && width > 0) _imageWidth = width;
        if (root.TryGetProperty("image_height", out var ih) && ih.TryGetInt32(out var height) && height > 0) _imageHeight = height;
        var elapsed = root.TryGetProperty("elapsed_seconds", out var el) && el.TryGetDouble(out var seconds) && seconds > 0
            ? seconds : wall.TotalSeconds;
        RedrawOverlay();
        _progressState = $"Finished · {elapsed:F1} s";
        SetStatus(Localized(
            $"{label} finished on page {page} in {elapsed:F1} s · {_regions.Count} region(s). Copy or export the result, or choose another mode.",
            $"اكتمل {label} على الصفحة {page} خلال {elapsed:F1} ثانية · {_regions.Count} منطقة. انسخ النتيجة أو صدّرها أو اختر نمطاً آخر."), false);
        _host.RecordEvent("recognition_completed", _host.SampleProcesses(), elapsedSeconds: elapsed,
            outcome: $"{label} page {page} · {_regions.Count} region(s)",
            note: _host.ActivePlan?.ShortSettings);
        _idleTimer.Stop();
        _idleTimer.Start();
        UpdateAdvanced();
    }

'''
s = replace_span(s, "    async Task PrepareSessionCoreAsync(long version)", "    void RedrawOverlay()", prepare_and_recognize)

# Localize host status helper
old_status_start = "    static string TranslateHostStatus(string status)"
old_status_end = "    /// <summary>One concise, localized message"
new_status = '''    string TranslateHostStatus(string status)
    {
        if (status.StartsWith("Loading PaddleOCR-VL model", StringComparison.OrdinalIgnoreCase))
            return Localized("Loading PaddleOCR-VL model in llama.cpp…", "جارٍ تحميل نموذج PaddleOCR-VL في llama.cpp…");
        if (status.StartsWith("Starting the PaddleOCR-VL workbench", StringComparison.OrdinalIgnoreCase))
            return Localized("Starting the PaddleOCR-VL workbench…", "جارٍ تشغيل بيئة عمل PaddleOCR-VL…");
        if (status.Contains("engine is ready", StringComparison.OrdinalIgnoreCase))
            return Localized("PaddleOCR-VL engine is ready.", "محرك PaddleOCR-VL جاهز.");
        return status;
    }

'''
s = replace_span(s, old_status_start, old_status_end, new_status)

old_close_start = "    public bool CanClose() => !_closed && !_busy;"
old_close = s.index(old_close_start)
new_close = '''    public bool CanClose() => !_closed && !_busy;

    public void OnClosed()
    {
        _closed = true;
        try { _idleTimer.Stop(); } catch { }
        try { _engineCts?.Cancel(); } catch { }
        try { _workCts?.Cancel(); } catch { }
        try { _docCts?.Cancel(); } catch { }
        _engineGeneration++;
        try { _host.Dispose(); } catch { }
        try { _http.Dispose(); } catch { }
    }
}
'''
s = s[:old_close] + new_close

if "_startCts" in s or "_sessionCts" in s or "_sessionTask" in s or "_sessionPrepVersion" in s or "PrepareSessionCoreAsync" in s or "EnsureBackendSessionAsync" in s:
    raise SystemExit("stale workspace references remain")

path.write_text(s, encoding="utf-8")
print("workspace patched", len(s))
