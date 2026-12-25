using System.Net;
using System.Text;
using Moss.Native;

static void Require(bool value, string label)
{
    if (!value) throw new Exception("FAIL: " + label);
    Console.WriteLine("PASS: " + label);
}

var data = Encoding.ASCII.GetBytes(new string('A', 100000));
var urlPrefix = "http://127.0.0.1:8123/";
using var listener = new HttpListener();
listener.Prefixes.Add(urlPrefix);
listener.Start();
var serverTask = Task.Run(async () =>
{
    while (true)
    {
        HttpListenerContext ctx;
        try { ctx = await listener.GetContextAsync(); }
        catch { break; }
        var req = ctx.Request;
        long start = 0;
        if (req.Headers["Range"] is string range && range.StartsWith("bytes="))
        {
            var part = range["bytes=".Length..].Split('-')[0];
            long.TryParse(part, out start);
        }
        ctx.Response.StatusCode = start > 0 ? 206 : 200;
        ctx.Response.ContentLength64 = data.Length - start;
        if (start > 0) ctx.Response.Headers["Content-Range"] = $"bytes {start}-{data.Length - 1}/{data.Length}";
        await using var outStream = ctx.Response.OutputStream;
        await outStream.WriteAsync(data.AsMemory((int)start));
    }
});

var client = new HttpClient();
var temp = Path.Combine(Path.GetTempPath(), "resume-test.part");

// resume: pre-write half file
var half = data.Length / 2;
await File.WriteAllBytesAsync(temp, data[..half]);
await DownloadHelper.DownloadAsync(client, urlPrefix, temp, data.Length, CancellationToken.None, m => { });
Require(new FileInfo(temp).Length == data.Length, "resume completes file");
Require(File.ReadAllBytes(temp).SequenceEqual(data), "resume content matches");

// cancel leaves no partial file
var temp2 = Path.Combine(Path.GetTempPath(), "cancel-test.part");
await File.WriteAllBytesAsync(temp2, data[..1000]);
var cts = new CancellationTokenSource();
cts.Cancel();
try { await DownloadHelper.DownloadAsync(client, urlPrefix, temp2, data.Length, cts.Token, m => { }); }
catch (OperationCanceledException) { }
Require(!File.Exists(temp2), "cancel deletes partial file");

listener.Stop();
Console.WriteLine("ALL PASS");