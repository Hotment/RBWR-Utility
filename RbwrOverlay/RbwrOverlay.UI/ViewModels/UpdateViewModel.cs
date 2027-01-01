using System.Diagnostics;
using Avalonia.Media;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using RbwrOverlay.Core.Models;
using RbwrOverlay.Core.Services;
using RbwrOverlay.UI.Services;

namespace RbwrOverlay.UI.ViewModels;

public partial class UpdateViewModel : ViewModelBase
{

    private readonly IApiClient _apiClient;
    private readonly ILoggingService _logger;
    private readonly Action<string> _onSkipVersion;

    [ObservableProperty]
    private string _latestVersion = string.Empty;

    [ObservableProperty]
    private string _currentVersion = string.Empty;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(EffectiveReleaseNotes))]
    private string _releaseNotes = string.Empty;

    [ObservableProperty]
    private string _downloadFileName = string.Empty;

    [ObservableProperty]
    private string _downloadUrl = string.Empty;

    [ObservableProperty]
    private double _downloadProgress;

    [ObservableProperty]
    private bool _isDownloading;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(HasDownloadStatus))]
    [NotifyPropertyChangedFor(nameof(IsDownloadError))]
    [NotifyPropertyChangedFor(nameof(DownloadStatusBrush))]
    private string _downloadStatus = string.Empty;

    public bool HasDownloadStatus => !string.IsNullOrWhiteSpace(DownloadStatus);

    public bool IsDownloadError => DownloadStatus.StartsWith("Update failed", StringComparison.OrdinalIgnoreCase);

    public IBrush DownloadStatusBrush => IsDownloadError
        ? ThemeService.ResolveBrush("NeonRed", "#ff003c")
        : ThemeService.ResolveBrush("NeonCyan", "#00f0ff");

    public string EffectiveReleaseNotes => string.IsNullOrWhiteSpace(ReleaseNotes)
        ? "Performance improvements, stability fixes, and operational refinements."
        : ReleaseNotes.Trim();

    public event EventHandler? RequestClose;

    public UpdateViewModel(
        IApiClient apiClient,
        UpdateInfo updateInfo,
        string currentVersion,
        Action<string> onSkipVersion,
        ILoggingService? logger = null)
    {
        _apiClient = apiClient;
        _logger = logger ?? LoggingService.Instance;
        _onSkipVersion = onSkipVersion;

        _latestVersion = updateInfo.Version;
        _currentVersion = currentVersion;
        _releaseNotes = updateInfo.ReleaseNotes;
        _downloadFileName = updateInfo.FileName;
        _downloadUrl = updateInfo.DownloadUrl;
    }

    [RelayCommand]
    public async Task UpdateNowAsync()
    {
#if MANAGED
        IsDownloading = false;
        DownloadStatus = "Update RBWR Overlay through your package manager.";
#else
        if (IsDownloading || string.IsNullOrEmpty(DownloadUrl)) return;

        IsDownloading = true;
        DownloadStatus = $"Downloading v{LatestVersion}...";

        try
        {
            var target = SelfUpdateHelper.ResolveUpdateTarget(DownloadFileName, LatestVersion);

            var progressReporter = new Progress<double>(p =>
            {
                DownloadProgress = p * 100.0;
                DownloadStatus = $"Downloading release package... {DownloadProgress:F0}%";
            });

            await _apiClient.DownloadUpdateAsync(DownloadUrl, target.TempDownloadPath, progressReporter);

            DownloadStatus = target.IsArchiveBundle && OperatingSystem.IsLinux()
                ? $"Downloaded to {Path.GetDirectoryName(target.TargetPath)}. Opening folder..."
                : "Download complete. Restarting into new build...";
            await Task.Delay(1000);

            SelfUpdateHelper.InstallAndLaunch(target);

            if (!(target.IsArchiveBundle && OperatingSystem.IsLinux()))
            {
                Environment.Exit(0);
            }
            else
            {
                IsDownloading = false;
            }
        }
        catch (Exception ex)
        {
            _logger.Error("Self-update failed", ex);
            DownloadStatus = $"Update failed: {ex.Message}";
            IsDownloading = false;
        }
#endif
    }

    [RelayCommand]
    public void SkipVersion()
    {
        _onSkipVersion?.Invoke(LatestVersion);
        RequestClose?.Invoke(this, EventArgs.Empty);
    }

    [RelayCommand]
    public void RemindLater()
    {
        RequestClose?.Invoke(this, EventArgs.Empty);
    }
}
