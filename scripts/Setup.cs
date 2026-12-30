// Compiled by the Windows .NET Framework compiler. No installer runtime to install.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;
using System.Threading.Tasks;
using System.Windows.Forms;

[assembly: AssemblyProduct("YT Downloader")]
[assembly: AssemblyTitle("YT Downloader Setup")]

internal sealed class Setup : Form {
    readonly Label stage = new Label();
    readonly ProgressBar bar = new ProgressBar();
    readonly string[] options;
    readonly bool silent;
    int lastPercent;

    [STAThread]
    static int Main(string[] args) {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        using (var setup = new Setup(args)) {
            Application.Run(setup);
        }
        return Environment.ExitCode;
    }

    Setup(string[] args) {
        options = args;
        silent = Array.IndexOf(args, "--silent") >= 0;
        Text = "YT Downloader Setup";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        FormBorderStyle = FormBorderStyle.FixedDialog;
        StartPosition = FormStartPosition.CenterScreen;
        ControlBox = false;
        AutoScaleMode = AutoScaleMode.Dpi;
        ClientSize = new Size(480, 194);
        BackColor = Color.White;
        Font = new Font("Segoe UI", 10F);
        var title = new Label { Text = "Installing YT Downloader", AutoSize = true,
            Font = new Font("Segoe UI", 16F, FontStyle.Bold), ForeColor = Color.FromArgb(24,43,82),
            Location = new Point(24, 21) };
        stage.SetBounds(27, 74, 430, 26);
        stage.Text = "Preparing the app…";
        bar.SetBounds(28, 110, 424, 13);
        bar.Style = ProgressBarStyle.Continuous;
        var note = new Label { Text = "This may take a few minutes. Keep this window open.",
            ForeColor = Color.FromArgb(80,98,128), AutoSize = true, Location = new Point(25, 143) };
        Controls.AddRange(new Control[] { title, stage, bar, note });
        if (silent) { ShowInTaskbar = false; Opacity = 0; }
        Shown += BeginSetup;
    }

    async void BeginSetup(object sender, EventArgs args) {
        try {
            await Task.Run((Action)Install);
            Environment.ExitCode = 0;
        } catch (Exception ex) {
            Environment.ExitCode = 1;
            string message = ex.Message;
            if (silent) Console.Error.WriteLine(message);
            else MessageBox.Show(this, message, "Setup could not finish",
                MessageBoxButtons.OK, MessageBoxIcon.Error);
        } finally {
            Close();
        }
    }

    void Progress(int percent, string text) {
        if (percent <= lastPercent) return;
        lastPercent = percent;
        BeginInvoke((Action)delegate { stage.Text = text; bar.Value = percent; });
    }

    void Extract(string directory) {
        string prefix = directory + Path.DirectorySeparatorChar;
        using (Stream data = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip")) {
            using (var hash = SHA256.Create()) {
                string actual = BitConverter.ToString(hash.ComputeHash(data)).Replace("-", "");
                if (actual != Payload.Sha256)
                    throw new IOException("The download is incomplete. Download Setup.exe again.");
            }
            data.Position = 0;
            using (var zip = new ZipArchive(data, ZipArchiveMode.Read)) {
                int count = 0;
                foreach (var entry in zip.Entries) {
                    string file = Path.GetFullPath(Path.Combine(directory, entry.FullName));
                    if (!file.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException("Unexpected file in package.");
                    Directory.CreateDirectory(Path.GetDirectoryName(file));
                    using (var input = entry.Open())
                    using (var output = new FileStream(file, FileMode.CreateNew, FileAccess.Write))
                        input.CopyTo(output);
                    Progress(5 + 50 * ++count / zip.Entries.Count, "Unpacking the app…");
                }
            }
        }
    }

    void Install() {
        string dir = Path.GetFullPath(Path.Combine(Path.GetTempPath(), "yt-setup-" + Guid.NewGuid().ToString("N")));
        Directory.CreateDirectory(dir);
        try {
            Progress(2, "Checking the installer…");
            Extract(dir);
            string args = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File \"" +
                Path.Combine(dir, "install.ps1") + "\" -Prebuilt";
            for (int i = 0; i < options.Length; i++) {
                switch (options[i]) {
                    case "--silent": break;
                    case "--no-launch": args += " -NoLaunch"; break;
                    case "--no-shortcuts": args += " -NoShortcuts"; break;
                    case "--force-portable": args += " -ForcePortable"; break;
                    case "--install-dir":
                        string path = Path.GetFullPath(options[++i]).TrimEnd('\\');
                        if (path.Length < 4) throw new ArgumentException("Choose an app folder.");
                        args += " -InstallDir \"" + path + "\"";
                        break;
                    default: throw new ArgumentException("Unknown setup option.");
                }
            }
            var start = new ProcessStartInfo {
                FileName = Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"),
                Arguments = args, WorkingDirectory = dir, CreateNoWindow = true,
                UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true
            };
            // Launching from PowerShell 7 can pass an incompatible Utility module to 5.1.
            start.EnvironmentVariables["PSModulePath"] =
                Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\Modules");
            Progress(58, "Checking media tools…");
            using (var process = Process.Start(start)) {
                Task<string> error = process.StandardError.ReadToEndAsync();
                string line;
                while ((line = process.StandardOutput.ReadLine()) != null) {
                    if (line.Contains("Downloading a private copy")) Progress(64, "Downloading media tools…");
                    if (line.StartsWith("[2/4]")) Progress(76, "Installing the app…");
                    if (line.StartsWith("[3/4]")) Progress(85, "Checking the app…");
                    if (line.StartsWith("[4/4]")) Progress(96, "Finishing setup…");
                }
                process.WaitForExit();
                if (process.ExitCode != 0) {
                    string reason = error.Result.Trim();
                    if (reason.Contains("Close YT Downloader"))
                        reason = "Close YT Downloader and open Setup.exe again.";
                    else if (reason.Contains("Download failed") || reason.Contains("SHA-256"))
                        reason = "Could not verify or download media tools. Check your internet connection and try again.";
                    else if (reason.Length == 0) reason = "Please download Setup.exe again.";
                    throw new IOException(reason);
                }
            }
            Progress(100, "All set!");
        } finally {
            try { Directory.Delete(dir, true); }
            catch (IOException) { /* An antivirus scan can temporarily lock a setup file. */ }
            catch (UnauthorizedAccessException) { }
        }
    }
}
