using System.Diagnostics;

namespace RbwrOverlay.Core.Services;

public readonly record struct UpdateTarget(
    string CurrentExecutablePath,
    string TargetPath,
    string TempDownloadPath,
    bool IsLinuxAppImage,
    bool IsArchiveBundle);

public static class SelfUpdateHelper
{
    public static string SanitizeUpdateFileName(string? rawFileName, string fallback)
    {
        if (string.IsNullOrWhiteSpace(rawFileName))
            return fallback;
        string name = Path.GetFileName(rawFileName.Trim().Replace('\\', '/'));
        if (string.IsNullOrWhiteSpace(name) || name == "." || name == ".." ||
            name.Contains("..", StringComparison.Ordinal) ||
            name.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0 ||
            name.IndexOfAny(['"', '\'', '&', '|', ';', '`', '$', '^', '%', '\r', '\n']) >= 0)
        {
            return fallback;
        }
        return name;
    }

    public static UpdateTarget ResolveUpdateTarget(
        string? downloadFileName,
        string latestVersion,
        string? currentExecutableOverride = null,
        string? appImageEnvOverride = null)
    {
        string currentExe = currentExecutableOverride
            ?? Process.GetCurrentProcess().MainModule?.FileName
            ?? AppDomain.CurrentDomain.BaseDirectory;

        string? appImagePath = appImageEnvOverride ?? Environment.GetEnvironmentVariable("APPIMAGE");
        bool hasAppImage = OperatingSystem.IsLinux() && !string.IsNullOrWhiteSpace(appImagePath);

        string safeVer = SanitizeUpdateFileName(latestVersion, "latest");
        string defaultFileName = OperatingSystem.IsWindows()
            ? $"RBWR_APRM_Calculator_v{safeVer}.exe"
            : OperatingSystem.IsLinux()
                ? $"RBWR_APRM_Calculator_v{safeVer}.AppImage"
                : $"RBWR_APRM_Calculator_v{safeVer}.zip";

        string fileName = SanitizeUpdateFileName(downloadFileName, defaultFileName);
        bool isAppImageAsset = fileName.EndsWith(".AppImage", StringComparison.OrdinalIgnoreCase);
        bool isArchive = fileName.EndsWith(".tar.gz", StringComparison.OrdinalIgnoreCase)
            || fileName.EndsWith(".zip", StringComparison.OrdinalIgnoreCase);

        if (hasAppImage && isAppImageAsset)
        {
            string? appImgDir = Path.GetDirectoryName(appImagePath);
            if (!string.IsNullOrEmpty(appImgDir) && IsDirectoryWritable(appImgDir))
            {
                return new UpdateTarget(
                    CurrentExecutablePath: appImagePath!,
                    TargetPath: appImagePath!,
                    TempDownloadPath: appImagePath + ".download.tmp",
                    IsLinuxAppImage: true,
                    IsArchiveBundle: false);
            }
        }

        string exeDir = Path.GetDirectoryName(currentExe) ?? AppDomain.CurrentDomain.BaseDirectory;
        string targetDir = ResolveWritableDirectory(exeDir);
        string targetPath = Path.Combine(targetDir, fileName);

        return new UpdateTarget(
            CurrentExecutablePath: hasAppImage ? appImagePath! : currentExe,
            TargetPath: targetPath,
            TempDownloadPath: targetPath + ".download.tmp",
            IsLinuxAppImage: OperatingSystem.IsLinux() && isAppImageAsset,
            IsArchiveBundle: isArchive);
    }

    public static string ResolveWritableDirectory(string preferredDir)
    {
        bool isAppImageMount = OperatingSystem.IsLinux()
            && preferredDir.StartsWith("/tmp/.mount_", StringComparison.Ordinal);

        if (!isAppImageMount && !string.IsNullOrWhiteSpace(preferredDir) && IsDirectoryWritable(preferredDir))
        {
            return preferredDir;
        }

        string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        if (!string.IsNullOrEmpty(home))
        {
            string downloads = Path.Combine(home, "Downloads");
            if (Directory.Exists(downloads) && IsDirectoryWritable(downloads))
            {
                return downloads;
            }
            if (IsDirectoryWritable(home))
            {
                return home;
            }
        }

        return Path.GetTempPath();
    }

    public static bool IsDirectoryWritable(string dirPath)
    {
        try
        {
            if (string.IsNullOrWhiteSpace(dirPath) || !Directory.Exists(dirPath))
                return false;

            string probe = Path.Combine(dirPath, $".rbwr_write_probe_{Guid.NewGuid():N}.tmp");
            using (File.Create(probe)) { }
            File.Delete(probe);
            return true;
        }
        catch
        {
            return false;
        }
    }

    public static void InstallAndLaunch(UpdateTarget target)
    {
        if (OperatingSystem.IsWindows())
        {
            var psi = new ProcessStartInfo
            {
                FileName = "powershell.exe",
                CreateNoWindow = true,
                UseShellExecute = false
            };
            psi.ArgumentList.Add("-NoProfile");
            psi.ArgumentList.Add("-NonInteractive");
            psi.ArgumentList.Add("-WindowStyle");
            psi.ArgumentList.Add("Hidden");
            psi.ArgumentList.Add("-Command");
            psi.ArgumentList.Add(
                "Start-Sleep -Seconds 2; " +
                "Remove-Item -LiteralPath $env:RBWR_UPD_CUR -Force -ErrorAction SilentlyContinue; " +
                "Move-Item -LiteralPath $env:RBWR_UPD_TMP -Destination $env:RBWR_UPD_DST -Force; " +
                "Start-Process -FilePath $env:RBWR_UPD_DST");
            psi.Environment["RBWR_UPD_CUR"] = target.CurrentExecutablePath;
            psi.Environment["RBWR_UPD_TMP"] = target.TempDownloadPath;
            psi.Environment["RBWR_UPD_DST"] = target.TargetPath;
            Process.Start(psi);
            return;
        }

        if (OperatingSystem.IsLinux() && target.IsLinuxAppImage)
        {
            File.SetUnixFileMode(
                target.TempDownloadPath,
                UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.UserExecute |
                UnixFileMode.GroupRead | UnixFileMode.GroupExecute |
                UnixFileMode.OtherRead | UnixFileMode.OtherExecute);

            File.Move(target.TempDownloadPath, target.TargetPath, overwrite: true);

            var psi = new ProcessStartInfo
            {
                FileName = target.TargetPath,
                UseShellExecute = false
            };
            psi.Environment.Remove("APPIMAGE");
            psi.Environment.Remove("APPDIR");
            psi.Environment.Remove("OWD");
            psi.Environment.Remove("ARGV0");
            Process.Start(psi);
            return;
        }

        File.Move(target.TempDownloadPath, target.TargetPath, overwrite: true);

        if (OperatingSystem.IsLinux() && target.IsArchiveBundle)
        {
            string folder = Path.GetDirectoryName(target.TargetPath) ?? target.TargetPath;
            Process.Start(new ProcessStartInfo("xdg-open", folder) { UseShellExecute = false });
            return;
        }

        Process.Start(new ProcessStartInfo(target.TargetPath) { UseShellExecute = true });
    }
}
