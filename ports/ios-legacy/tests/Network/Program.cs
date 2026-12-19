using WindEngine.Platforms.iOS.Legacy;
using System.Net;
using System.Net.Sockets;
using System.Text;

using var server = new TcpListener(IPAddress.Loopback, 0);
server.Start();
var uri = new Uri($"http://127.0.0.1:{((IPEndPoint)server.LocalEndpoint).Port}/");
using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(20));
var token = timeout.Token;
async Task Serve(string reply, Task? rejected = null)
{
    Console.WriteLine("Serving " + reply.Split('\r')[0]);
    using var connection = await server.AcceptTcpClientAsync(token);
    using var stream = connection.GetStream();
    using var reader = new StreamReader(stream, Encoding.ASCII, leaveOpen: true);
    while (!string.IsNullOrEmpty(await reader.ReadLineAsync(token))) { }
    await stream.WriteAsync(Encoding.UTF8.GetBytes($"HTTP/1.1 {reply}"), token);
    // Supply enough body bytes for CFNetwork's MIME sniffing. Keep the
    // connection open until rejection so a truncated response cannot race it.
    if (rejected != null)
    {
        await stream.WriteAsync(new byte[16384], token);
        await Task.WhenAny(rejected, Task.Delay(5000, token));
    }
}
using var client = LegacyIOSHttp.CreateClient();
client.BaseAddress = uri;
const string ok = "200 OK\r\nX-Probe: yes\r\nContent-Length: 5\r\nConnection: close\r\n\r\nhello";
const string redirect = "302 Found\r\nLocation: /next\r\nContent-Length: 0\r\nConnection: close\r\n\r\n";
var request = client.GetAsync("start", token);
await Serve(redirect);
GC.Collect();
await Serve(ok);
using var response = await request;
if (await response.Content.ReadAsStringAsync(token) != "hello" || response.Headers.GetValues("X-Probe").Single() != "yes")
    throw new Exception("Delegate lost header or body.");
using var manual = LegacyIOSHttp.CreateClient(false);
request = manual.GetAsync(uri, token);
await Serve(redirect);
if ((await request).StatusCode != HttpStatusCode.Found) throw new Exception("Redirect disabled.");
request = client.GetAsync("large", token);
await Serve("200 OK\r\nContent-Type: application/octet-stream\r\nContent-Length: 16777217\r\nConnection: close\r\n\r\n", request);
try { await request; throw new Exception("Oversized response accepted."); }
catch (HttpRequestException e) when (e.Message.Contains("-1103")) { }
using var cancel = CancellationTokenSource.CreateLinkedTokenSource(token);
request = client.GetAsync("cancel", cancel.Token);
using var socket = await server.AcceptTcpClientAsync(token);
cancel.Cancel();
try { await request; throw new Exception("Cancellation ignored."); }
catch (OperationCanceledException) when (!token.IsCancellationRequested) { }
Console.WriteLine("PASS NSURLSession loopback, bundled anchors, headers, data, redirects, size limit and cancellation");

namespace WindEngine.Platforms.iOS.Legacy
{
    static class ManagedHost
    {
        public static string Bundle => AppContext.BaseDirectory;
    }
}
