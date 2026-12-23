namespace RbwrOverlay.Core.Services;

/// <summary>
/// Resolves a writable directory for persistent user files (settings, logs, crash reports, themes).
/// On Linux AppImage builds, <see cref="AppDomain.BaseDirectory"/> points into a read-only
/// <c>/tmp/.mount_*</c> SquashFS mount, so we prefer the directory containing the <c>.AppImage</c>
/// file itself (via the <c>APPIMAGE</c> environment variable) and fall back to user config storage
/// if that directory is not writable.
/// </summary>
public static class AppPaths
{
    public static string GetWritableDataDirectory(
        string appFolderName = "RbwrOverlay",
        string? baseDirectoryOverride = null,
        string? appImageEnvOverride = null,
        string? fallbackConfigRootOverride = null)
    {
        string? appImagePath = appImageEnvOverride ?? Environment.GetEnvironmentVariable("APPIMAGE");
        if (!string.IsNullOrWhiteSpace(appImagePath))
        {
            string? appImageDir = Path.GetDirectoryName(appImagePath.Trim());
            if (!string.IsNullOrEmpty(appImageDir) && SelfUpdateHelper.IsDirectoryWritable(appImageDir))
            {
                return appImageDir;
            }
        }

        string baseDir = (baseDirectoryOverride ?? AppDomain.CurrentDomain.BaseDirectory)
            .TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);

        bool isAppImageMount = baseDir.StartsWith("/tmp/.mount_", StringComparison.Ordinal)
            || baseDir.Contains("/.mount_", StringComparison.Ordinal);

        if (!isAppImageMount && !string.IsNullOrWhiteSpace(baseDir) && SelfUpdateHelper.IsDirectoryWritable(baseDir))
        {
            return baseDir;
        }

        string configRoot = !string.IsNullOrWhiteSpace(fallbackConfigRootOverride)
            ? fallbackConfigRootOverride
            : Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);

        if (string.IsNullOrWhiteSpace(configRoot))
        {
            string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            configRoot = !string.IsNullOrWhiteSpace(home)
                ? Path.Combine(home, ".config")
                : Path.GetTempPath();
        }

        string fallbackDir = Path.Combine(configRoot, appFolderName);
        try
        {
            Directory.CreateDirectory(fallbackDir);
            if (SelfUpdateHelper.IsDirectoryWritable(fallbackDir))
            {
                return fallbackDir;
            }
        }
        catch
        {
            // Fall through to temp directory
        }

        return Path.GetTempPath();
    }
}
