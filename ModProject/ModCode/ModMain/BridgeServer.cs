using System;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using UnityEngine;

namespace MOD_GGBH01
{
    /// <summary>
    /// 极简本地 HTTP 服务（仅 127.0.0.1）：接受连接/解析 HTTP 在后台线程，
    /// 实际处理（访问游戏 API）通过队列切回游戏主线程 Pump()。
    /// </summary>
    public static class BridgeServer
    {
        public const int DefaultPort = 18765;
        private const int MaxBodyBytes = 64 * 1024;
        private const int MaxHeaderBytes = 16 * 1024;

        private sealed class Job
        {
            public string Method;
            public string Path;
            public string Query;
            public string Body;
            public string Response;
            public readonly ManualResetEventSlim Done = new ManualResetEventSlim(false);
            public volatile bool Cancelled;
        }

        private static readonly object queueLock = new object();
        private static readonly Queue<Job> jobs = new Queue<Job>();
        private static TcpListener listener;
        private static Thread thread;
        private static volatile bool running;
        private static int port = DefaultPort;

        public static bool IsRunning { get { return running; } }
        public static int Port { get { return port; } }

        public static void Start()
        {
            if (running) return;
            port = LoadPort();
            try
            {
                listener = new TcpListener(IPAddress.Loopback, port);
                listener.Start();
                running = true;
                thread = new Thread(Loop);
                thread.IsBackground = true;
                thread.Name = "GGBH01-Bridge";
                thread.Start();
                Debug.Log("[GGBH01] bridge listening on 127.0.0.1:" + port);
            }
            catch (Exception ex)
            {
                running = false;
                try { if (listener != null) listener.Stop(); } catch { }
                listener = null;
                Debug.LogError("[GGBH01] bridge start failed on port " + port + ": " + ex.Message);
            }
        }

        public static void Stop()
        {
            running = false;
            try { if (listener != null) listener.Stop(); } catch { }
            listener = null;
            lock (queueLock)
            {
                while (jobs.Count > 0)
                {
                    Job j = jobs.Dequeue();
                    j.Cancelled = true;
                    j.Done.Set();
                }
            }
            try { if (thread != null && thread.IsAlive) thread.Join(500); } catch { }
            thread = null;
        }

        private static int LoadPort()
        {
            try
            {
                string env = Environment.GetEnvironmentVariable("GGBH01_BRIDGE_PORT");
                int p;
                if (!string.IsNullOrEmpty(env) && int.TryParse(env, out p) && p > 1024 && p < 65536) return p;
            }
            catch { }
            try
            {
                string dir = null;
                try { dir = Path.GetDirectoryName(typeof(BridgeServer).Assembly.Location); } catch { }
                if (!string.IsNullOrEmpty(dir))
                {
                    string file = Path.Combine(dir, "bridge.json");
                    if (File.Exists(file))
                    {
                        Dictionary<string, object> o = MiniJson.Obj(MiniJson.Parse(File.ReadAllText(file)));
                        int? p = MiniJson.Int(o, "port");
                        if (p.HasValue && p.Value > 1024 && p.Value < 65536) return p.Value;
                    }
                }
            }
            catch (Exception ex)
            {
                Debug.Log("[GGBH01] bridge.json read failed: " + ex.Message);
            }
            return DefaultPort;
        }

        private static void Loop()
        {
            while (running)
            {
                TcpClient client = null;
                try
                {
                    client = listener.AcceptTcpClient();
                    HandleClient(client);
                }
                catch (SocketException)
                {
                    if (!running) break;
                    Thread.Sleep(50);
                }
                catch (ObjectDisposedException)
                {
                    break;
                }
                catch (Exception ex)
                {
                    if (running) Debug.Log("[GGBH01] bridge accept error: " + ex.Message);
                    Thread.Sleep(100);
                }
                finally
                {
                    try { if (client != null) client.Close(); } catch { }
                }
            }
        }

        private static void HandleClient(TcpClient client)
        {
            client.ReceiveTimeout = 2000;
            client.SendTimeout = 2000;
            NetworkStream stream = client.GetStream();
            string response;
            try
            {
                byte[] headerBytes;
                byte[] bodyBytes;
                int status;
                string headerError;
                if (!ReadRequest(stream, out headerBytes, out bodyBytes, out status, out headerError))
                {
                    response = BuildHttp(status, JsonError(headerError));
                }
                else
                {
                    string head = Encoding.ASCII.GetString(headerBytes);
                    string[] lines = head.Split(new string[] { "\r\n" }, StringSplitOptions.None);
                    string[] rl = lines[0].Split(' ');
                    if (rl.Length < 2)
                    {
                        response = BuildHttp(400, JsonError("bad_request_line"));
                    }
                    else
                    {
                        string method = rl[0];
                        string url = rl[1];
                        string path = url;
                        string query = "";
                        int q = url.IndexOf('?');
                        if (q >= 0)
                        {
                            path = url.Substring(0, q);
                            query = url.Substring(q + 1);
                        }
                        Job job = new Job();
                        job.Method = method;
                        job.Path = path;
                        job.Query = query;
                        job.Body = Encoding.UTF8.GetString(bodyBytes);
                        lock (queueLock) jobs.Enqueue(job);
                        if (!job.Done.Wait(3000))
                        {
                            job.Cancelled = true;
                            response = BuildHttp(504, JsonError("main_thread_timeout"));
                        }
                        else
                        {
                            response = job.Response ?? BuildHttp(500, JsonError("no_response"));
                        }
                    }
                }
            }
            catch (Exception ex)
            {
                response = BuildHttp(400, JsonError("bad_request: " + ex.Message));
            }
            try
            {
                byte[] outBytes = Encoding.UTF8.GetBytes(response);
                stream.Write(outBytes, 0, outBytes.Length);
                stream.Flush();
            }
            catch { }
        }

        private static bool ReadRequest(NetworkStream stream, out byte[] headerBytes, out byte[] bodyBytes, out int status, out string error)
        {
            headerBytes = null;
            bodyBytes = new byte[0];
            status = 200;
            error = null;
            MemoryStream head = new MemoryStream();
            byte[] one = new byte[1];
            int matched = 0;
            while (head.Length < MaxHeaderBytes)
            {
                int n = stream.Read(one, 0, 1);
                if (n <= 0) { status = 400; error = "empty_request"; return false; }
                head.WriteByte(one[0]);
                if ((matched == 0 && one[0] == '\r') || (matched == 1 && one[0] == '\n') ||
                    (matched == 2 && one[0] == '\r') || (matched == 3 && one[0] == '\n'))
                {
                    matched++;
                    if (matched == 4) break;
                }
                else
                {
                    matched = (one[0] == '\r') ? 1 : 0;
                }
            }
            if (head.Length >= MaxHeaderBytes) { status = 431; error = "headers_too_large"; return false; }
            headerBytes = head.ToArray();
            string headText = Encoding.ASCII.GetString(headerBytes);
            int contentLength = 0;
            string[] lines = headText.Split(new string[] { "\r\n" }, StringSplitOptions.None);
            for (int i = 1; i < lines.Length; i++)
            {
                int c = lines[i].IndexOf(':');
                if (c <= 0) continue;
                string name = lines[i].Substring(0, c).Trim();
                string val = lines[i].Substring(c + 1).Trim();
                if (string.Equals(name, "Content-Length", StringComparison.OrdinalIgnoreCase))
                {
                    int parsed;
                    if (!int.TryParse(val, out parsed) || parsed < 0) { status = 400; error = "bad_content_length"; return false; }
                    contentLength = parsed;
                }
            }
            if (contentLength > MaxBodyBytes) { status = 413; error = "body_too_large"; return false; }
            if (contentLength > 0)
            {
                bodyBytes = new byte[contentLength];
                int read = 0;
                while (read < contentLength)
                {
                    int n = stream.Read(bodyBytes, read, contentLength - read);
                    if (n <= 0) break;
                    read += n;
                }
                if (read < contentLength)
                {
                    status = 400;
                    error = "incomplete_body";
                    return false;
                }
            }
            return true;
        }

        /// <summary>主线程调用：处理后台线程排队的请求。</summary>
        public static void Pump()
        {
            while (true)
            {
                Job job = null;
                lock (queueLock)
                {
                    if (jobs.Count > 0) job = jobs.Dequeue();
                }
                if (job == null) return;
                if (job.Cancelled) continue;
                try
                {
                    job.Response = Route(job);
                }
                catch (Exception ex)
                {
                    Debug.LogError("[GGBH01] bridge route error: " + ex);
                    job.Response = BuildHttp(500, JsonError("internal_error"));
                }
                finally
                {
                    job.Done.Set();
                }
            }
        }

        private static string Route(Job job)
        {
            if (job.Method == "GET" && job.Path == "/state")
            {
                int since = 0;
                try
                {
                    string[] parts = job.Query.Split('&');
                    for (int i = 0; i < parts.Length; i++)
                    {
                        string[] kv = parts[i].Split('=');
                        if (kv.Length == 2 && kv[0] == "since") int.TryParse(kv[1], out since);
                    }
                }
                catch { }
                return BuildHttp(200, CompanionBridge.HandleState(since));
            }
            if (job.Method == "POST" && job.Path == "/command")
            {
                return BuildHttp(200, CompanionBridge.HandleCommand(job.Body));
            }
            if (job.Method == "GET" && job.Path == "/health")
            {
                return BuildHttp(200, "{\"ok\":true,\"seq\":" + CompanionBridge.Seq + "}");
            }
            if (job.Path == "/state" || job.Path == "/command" || job.Path == "/health")
            {
                return BuildHttp(405, JsonError("method_not_allowed"));
            }
            return BuildHttp(404, JsonError("not_found"));
        }

        private static string JsonError(string message)
        {
            return "{\"ok\":false,\"error\":" + MiniJson.Quote(message) + "}";
        }

        private static string BuildHttp(int status, string json)
        {
            string reason = status == 200 ? "OK" : status == 400 ? "Bad Request" : status == 404 ? "Not Found"
                : status == 405 ? "Method Not Allowed" : status == 413 ? "Payload Too Large"
                : status == 431 ? "Request Header Fields Too Large" : status == 504 ? "Gateway Timeout" : "Internal Server Error";
            int len = Encoding.UTF8.GetByteCount(json);
            return "HTTP/1.1 " + status + " " + reason + "\r\n"
                + "Content-Type: application/json; charset=utf-8\r\n"
                + "Content-Length: " + len + "\r\n"
                + "Cache-Control: no-store\r\n"
                + "Connection: close\r\n"
                + "\r\n"
                + json;
        }
    }
}
