from pathlib import Path
p=Path(r"D:\App Window\MOSS OCR Studio\native-wpf\Moss.Native\PaddleVlWorkbenchHost.cs")
s=p.read_text(encoding="utf-8")
s=s.replace("    PaddleVlMemoryReport? _lastMemoryReport;\n", "    PaddleVlMemoryReport? _lastMemoryReport;\n    int _sessionSerial;\n")
s=s.replace("""                lock (_stateLock)
                {
                    _activeBackend = backend;
                    _activePlan = plan;
                    _webUrl = url;
                }""","""                lock (_stateLock)
                {
                    _activeBackend = backend;
                    _activePlan = plan;
                    _webUrl = url;
                    _sessionSerial++;
                }""")
s=s.replace("""            catch
            {
                StopCore(recordStop: true);
                throw;
            }""","""            catch (Exception ex)
            {
                try
                {
                    Record("startup_failed", HardwareBackend.Detect(), plan, SampleProcesses(),
                        outcome: ex.GetType().Name, note: ex.Message);
                }
                catch { }
                StopCore(recordStop: false);
                throw;
            }""")
s=s.replace("""    void Monitor()
    {
        PaddleVlRuntimePlan? plan;
        Process? web, server;
        ComputeBackend? backend;
        lock (_stateLock)
        {
            plan = _activePlan;
            web = _web;
            server = _server;
            backend = _activeBackend;
        }
        if (plan is null) return;""","""    void Monitor()
    {
        PaddleVlRuntimePlan? plan;
        Process? web, server;
        ComputeBackend? backend;
        int serial;
        lock (_stateLock)
        {
            plan = _activePlan;
            web = _web;
            server = _server;
            backend = _activeBackend;
            serial = _sessionSerial;
        }
        if (plan is null) return;""")
s=s.replace("""                Record("engine_exited_unexpectedly", hw, plan, samples,
                    outcome: $"{exitedRole} exited ({exitCode})", note: PaddleVlMemoryPolicy.DescribePlan(plan, hw));
                StopCore(recordStop: false);
                Stopped?.Invoke(PaddleVlHostStopReason.ProcessExited, exitedRole);
                return;""","""                lock (_stateLock) { if (serial != _sessionSerial) return; }
                Record("engine_exited_unexpectedly", hw, plan, samples,
                    outcome: $"{exitedRole} exited ({exitCode})", note: PaddleVlMemoryPolicy.DescribePlan(plan, hw));
                StopCore(recordStop: false);
                Stopped?.Invoke(PaddleVlHostStopReason.ProcessExited, exitedRole);
                return;""")
s=s.replace("""                var samples = SampleProcesses();
                Record("engine_stopped_memory_reserve", live, plan, samples,
                    outcome: "adaptive memory reserve crossed", note: PaddleVlMemoryPolicy.DescribePlan(plan, live));
                StopCore(recordStop: false);
                Stopped?.Invoke(PaddleVlHostStopReason.MemoryReserve, "reserve");""","""                var samples = SampleProcesses();
                lock (_stateLock) { if (serial != _sessionSerial) return; }
                Record("engine_stopped_memory_reserve", live, plan, samples,
                    outcome: "adaptive memory reserve crossed", note: PaddleVlMemoryPolicy.DescribePlan(plan, live));
                StopCore(recordStop: false);
                Stopped?.Invoke(PaddleVlHostStopReason.MemoryReserve, "reserve");""")
s=s.replace("""            lock (_stateLock)
            {
                timer = _memoryTimer; _memoryTimer = null;
                web = _web; _web = null;
                server = _server; _server = null;
                _webUrl = null;
                _activeBackend = null;
                plan = _activePlan; _activePlan = null;
            }""","""            lock (_stateLock)
            {
                timer = _memoryTimer; _memoryTimer = null;
                web = _web; _web = null;
                server = _server; _server = null;
                _webUrl = null;
                _activeBackend = null;
                plan = _activePlan; _activePlan = null;
                _sessionSerial++;
            }""")
p.write_text(s,encoding="utf-8")

t=Path(r"D:\App Window\MOSS OCR Studio\native-wpf\Moss.Native\PaddleVlMemoryTelemetry.cs")
ts=t.read_text(encoding="utf-8")
ts=ts.replace("""        var text = $"{report.EventName}: combined {Mb(report.CombinedWorkingSetBytes)} WS/{Mb(report.CombinedPrivateBytes)} priv ({parts}); " +
                   $"system free {Gb(report.AvailablePhysicalBytes)} RAM/{Gb(report.AvailableCommitBytes)} commit; " +
                   $"reserves {Gb(report.ReservePhysicalBytes)}/{Gb(report.ReserveCommitBytes)}";""","""        var text = $"{report.EventName}: combined {Mb(report.CombinedWorkingSetBytes)} WS/{Mb(report.CombinedPrivateBytes)} priv/peak {Mb(report.CombinedPeakWorkingSetBytes)} WS ({parts}); " +
                   $"system free {Gb(report.AvailablePhysicalBytes)} RAM/{Gb(report.AvailableCommitBytes)} commit; " +
                   $"reserves {Gb(report.ReservePhysicalBytes)}/{Gb(report.ReserveCommitBytes)}";""")
t.write_text(ts,encoding="utf-8")
print("host/telemetry patched")
