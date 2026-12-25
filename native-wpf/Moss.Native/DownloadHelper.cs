using System.IO;
using System.Net;
using System.Net.Http.Headers;
using System.Net.Http;

namespace Moss.Native;

public static class DownloadHelper
{
    public static async Task DownloadAsync(HttpClient client, string url, string tempPath, long expectedSize, CancellationToken token, Action<string>? progress = null)
    {
        const int maxAttempts = 3;
        for (int attempt = 0; attempt < maxAttempts; attempt++)
        {
            try
            {
                long existing = File.Exists(tempPath) ? new FileInfo(tempPath).Length : 0;
                using var request = new HttpRequestMessage(HttpMethod.Get, url);
                if (existing > 0) request.Headers.Range = new RangeHeaderValue(existing, null);
                using var response = await client.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, token);
                if (existing > 0 && response.StatusCode == HttpStatusCode.OK)
                {
                    existing = 0;
                    try { File.Delete(tempPath); } catch { }
                }
                if (response.StatusCode != HttpStatusCode.OK && response.StatusCode != HttpStatusCode.PartialContent)
                    response.EnsureSuccessStatusCode();
                bool append = response.StatusCode == HttpStatusCode.PartialContent;
                if (!append) existing = 0;
                long total = expectedSize > 0 ? expectedSize : (response.Content.Headers.ContentLength ?? 0) + existing;
                if (total <= 0) total = existing + (response.Content.Headers.ContentLength ?? 0);
                var started = DateTime.UtcNow;
                long downloaded = existing;
                await using var input = await response.Content.ReadAsStreamAsync(token);
                await using var output = new FileStream(tempPath, append ? FileMode.Append : FileMode.Create, FileAccess.Write, FileShare.None, 65536, true);
                byte[] buffer = new byte[65536];
                int read;
                long lastReport = 0;
                while ((read = await input.ReadAsync(buffer, token)) > 0)
                {
                    await output.WriteAsync(buffer.AsMemory(0, read), token);
                    downloaded += read;
                    if (downloaded > total && total > 0) throw new InvalidDataException("Download exceeded the server-declared size");
                    var now = DateTime.UtcNow;
                    if ((now - started).TotalMilliseconds - lastReport < 150 && downloaded != total) continue;
                    lastReport = (long)(now - started).TotalMilliseconds;
                    var speed = downloaded / 1048576d / Math.Max(0.01, (now - started).TotalSeconds);
                    var eta = speed > 0 && total > downloaded ? TimeSpan.FromSeconds((total - downloaded) / 1048576d / speed) : TimeSpan.Zero;
                    progress?.Invoke($"{100d * downloaded / Math.Max(1, total):F1}% · {downloaded / 1048576d:F1}/{total / 1048576d:F1} MiB · {speed:F2} MiB/s · ETA {eta:mm\\:ss}");
                }
                if (total > 0 && downloaded < total) throw new InvalidDataException("Incomplete download");
                return;
            }
            catch (OperationCanceledException)
            {
                try { File.Delete(tempPath); } catch { }
                throw;
            }
            catch (Exception ex) when (attempt < maxAttempts - 1)
            {
                await Task.Delay(TimeSpan.FromSeconds(Math.Pow(2, attempt)), token);
            }
            catch (Exception ex)
            {
                try { File.Delete(tempPath); } catch { }
                throw new InvalidOperationException(Friendly(ex), ex);
            }
        }
    }

    static string Friendly(Exception ex) =>
        ex is HttpRequestException hre ? "Download failed (network/proxy/firewall): " + hre.Message :
        ex is UnauthorizedAccessException ? "Cannot write model file (permission denied): " + ex.Message :
        ex is IOException io && (io.HResult == unchecked((int)0x80070070) || io.HResult == unchecked((int)0x80070008)) ? "Disk full or write error: " + io.Message :
        ex is IOException io2 ? "Disk or file error: " + io2.Message :
        "Download failed: " + ex.Message;
}