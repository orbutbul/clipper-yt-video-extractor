using System;
using System.Diagnostics;
using System.IO;
using System.Threading;

internal static class Program
{
    private static int Main()
    {
        var folder = Path.GetDirectoryName(Process.GetCurrentProcess().MainModule.FileName);
        var hostDir = Path.GetFullPath(Path.Combine(folder, ".."));
        var host = Path.Combine(hostDir, "host.py");
        var localPython = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            @"Programs\Python\Python313");
        var python = Path.Combine(localPython, "python.exe");
        if (!File.Exists(python))
        {
            python = Path.Combine(localPython, "pythonw.exe");
        }
        var start = new ProcessStartInfo
        {
            FileName = python,
            Arguments = "-u \"" + host + "\"",
            WorkingDirectory = Path.GetFullPath(Path.Combine(hostDir, "..")),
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
            var toHost = new Thread(() => Copy(stdin, process.StandardInput.BaseStream));
            var fromHost = new Thread(() => Copy(process.StandardOutput.BaseStream, stdout));
            var err = new Thread(() => Copy(process.StandardError.BaseStream, Stream.Null));
            toHost.IsBackground = true;
            fromHost.IsBackground = true;
            err.IsBackground = true;
            toHost.Start();
            fromHost.Start();
            err.Start();
            if (!process.WaitForExit(300000))
            {
                try { process.Kill(); } catch { }
                return 1;
            }
            return process.ExitCode;
        }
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
