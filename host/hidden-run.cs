using System;
using System.Diagnostics;
using System.IO;
using System.Threading;

internal static class Program
{
    private static int Main(string[] args)
    {
        var self = Process.GetCurrentProcess().MainModule.FileName;
        var folder = Path.GetDirectoryName(self);
        var name = Path.GetFileName(self);
        var real = FindOnPath(name, folder);
        if (real == null)
        {
            return 1;
        }
        var start = new ProcessStartInfo
        {
            FileName = real,
            Arguments = Quote(args),
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
        };
        using (var process = Process.Start(start))
        {
            var stdin = Console.OpenStandardInput();
            var stdout = Console.OpenStandardOutput();
            var stderr = Console.OpenStandardError();
            var toHost = new Thread(() => Copy(stdin, process.StandardInput.BaseStream));
            var fromOut = new Thread(() => Copy(process.StandardOutput.BaseStream, stdout));
            var fromErr = new Thread(() => Copy(process.StandardError.BaseStream, stderr));
            toHost.IsBackground = true;
            fromOut.IsBackground = true;
            fromErr.IsBackground = true;
            toHost.Start();
            fromOut.Start();
            fromErr.Start();
            process.WaitForExit();
            return process.ExitCode;
        }
    }

    private static string Quote(string[] args)
    {
        var parts = new string[args.Length];
        for (var i = 0; i < args.Length; i++)
        {
            var value = args[i] ?? "";
            if (value.Length == 0 || value.IndexOfAny(new[] { ' ', '\t', '"' }) >= 0)
            {
                parts[i] = "\"" + value.Replace("\"", "\\\"") + "\"";
            }
            else
            {
                parts[i] = value;
            }
        }
        return string.Join(" ", parts);
    }

    private static string FindOnPath(string name, string skipFolder)
    {
        var skip = Path.GetFullPath(skipFolder).TrimEnd('\\');
        var path = Environment.GetEnvironmentVariable("PATH") ?? "";
        foreach (var item in path.Split(Path.PathSeparator))
        {
            if (string.IsNullOrWhiteSpace(item)) continue;
            string full;
            try { full = Path.GetFullPath(item.Trim().Trim('"')); }
            catch { continue; }
            if (full.Equals(skip, StringComparison.OrdinalIgnoreCase)) continue;
            var candidate = Path.Combine(full, name);
            if (File.Exists(candidate)) return candidate;
        }
        return null;
    }

    private static void Copy(Stream from, Stream to)
    {
        try
        {
            from.CopyTo(to);
            to.Flush();
        }
        catch
        {
        }
    }
}
