using Moss.Native;

const long gib = MemoryAdmission.GiB;
var workload = 2 * gib;
var required = workload + MemoryAdmission.AdaptiveReserveBytes(16 * gib);
MemoryReadings Reading(double ramFraction, long commit = 12 * gib) =>
    new(16 * gib, (long)(required * ramFraction), 20 * gib, commit);
Eq(MemoryTier.Green, MemoryAdmission.Decide(Reading(1.00), workload).Tier, "0% short");
Eq(MemoryTier.Yellow, MemoryAdmission.Decide(Reading(0.97), workload).Tier, "3% short");
Eq(MemoryTier.Yellow, MemoryAdmission.Decide(Reading(0.80), workload).Tier, "20% short");
Eq(MemoryTier.Orange, MemoryAdmission.Decide(Reading(0.60), workload).Tier, "40% short");
Eq(MemoryTier.Red, MemoryAdmission.Decide(Reading(1.00, 200 * MemoryAdmission.MiB), workload).Tier, "low commit");
var guard = new MidRunMemoryGuard();
var critical = new MemoryReadings(16 * gib, 400 * MemoryAdmission.MiB, 20 * gib, 8 * gib);
Eq(MidRunAction.ReduceAndResume, guard.Tick(critical), "mid-run first drop");
Eq(MidRunAction.SavePartialAndStop, guard.Tick(critical), "mid-run second drop");
var folder = Path.Combine(Path.GetTempPath(), "moss-memory-test-" + Guid.NewGuid().ToString("N"));
try { var path = PartialResultStore.Save(folder, "test", "مرحبا", "low memory"); Require(File.ReadAllText(path).Contains("مرحبا"), "partial result saved"); }
finally { if (Directory.Exists(folder)) Directory.Delete(folder, true); }
var trims = 0;
var recovery = new MemoryRecovery();
MemoryDecision Decide(MemoryReadings r) => MemoryAdmission.Decide(r, workload);
recovery.RetryOnce("one", () => Reading(.97), Decide, () => trims++);
recovery.RetryOnce("one", () => Reading(.97), Decide, () => trims++);
Require(trims == 1, "idempotent retry");
Console.WriteLine("PASS: 9 memory admission cases");

static void Eq<T>(T expected, T actual, string label) where T : notnull =>
    Require(EqualityComparer<T>.Default.Equals(expected, actual), label + " expected " + expected + " got " + actual);
static void Require(bool value, string label) { if (!value) throw new Exception("FAIL: " + label); }

namespace Moss.Native
{
    public sealed record HardwareProfile(long TotalPhysicalRamBytes, long AvailablePhysicalRamBytes,
        long TotalCommitBytes, long AvailableCommitBytes, bool IsSimulated = false);
    public static class HardwareBackend { public static HardwareProfile Detect() => new(16 * MemoryAdmission.GiB,
        8 * MemoryAdmission.GiB, 20 * MemoryAdmission.GiB, 12 * MemoryAdmission.GiB); }
}
