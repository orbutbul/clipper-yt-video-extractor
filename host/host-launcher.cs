using System;
using System.Diagnostics;
using System.IO;
using System.Threading;

internal static class Program
{
    private static int Main()
    {
        var folder = Path.GetDirectoryName(Process.GetCurrentProcess().MainModule.FileName);
        var host = Path.Combine(folder, "host.py");
        var pythonw = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            @"Programs\Python\Python313\pythonw.exe");
        if (!File.Exists(pythonw))
        {
            pythonw = Path.Combine(folder, @"..\..\..\AppData\Local\Programs\Python\Python313\pythonw.exe");
        }
        var start = new ProcessStartInfo
        {
            FileName = pythonw,
            Arguments = "-u \"" + host + "\"",
            WorkingDirectory = Path.GetFullPath(Path.Combine(folder, "..")),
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
            toHost.IsBackground = true;
            fromHost.IsBackground = true;
            toHost.Start();
            fromHost.Start();
            process.WaitForExit();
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
