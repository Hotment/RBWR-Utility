using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using RbwrOverlay.Core.Models;
using RbwrOverlay.Core.Services;
using RbwrThemeCreator.Services;

namespace RbwrThemeCreator.ViewModels;

public partial class CreatorUpdateViewModel : ObservableObject
{
    private readonly ICreatorUpdateService _updateService;
    private readonly Action<string> _onSkipVersion;

    [ObservableProperty] private string _latestVersion = string.Empty;
    [ObservableProperty] private string _currentVersion = string.Empty;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(EffectiveReleaseNotes))]
    private string _releaseNotes = string.Empty;

    [ObservableProperty] private string _downloadFileName = string.Empty;
    [ObservableProperty] private string _downloadUrl = string.Empty;
    [ObservableProperty] private double _downloadProgress;
    [ObservableProperty] private bool _isDownloading;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(HasDownloadStatus))]
    [NotifyPropertyChangedFor(nameof(IsDownloadError))]
    private string _downloadStatus = string.Empty;

    public bool HasDownloadStatus => !string.IsNullOrWhiteSpace(DownloadStatus);
    public bool IsDownloadError => DownloadStatus.StartsWith("Update failed", StringComparison.OrdinalIgnoreCase);

    public string EffectiveReleaseNotes => string.IsNullOrWhiteSpace(ReleaseNotes)
        ? "Improvements, bug fixes, and visual refinements."
        : ReleaseNotes.Trim();

    public event EventHandler? RequestClose;

    public CreatorUpdateViewModel(
        ICreatorUpdateService updateService,
        UpdateInfo updateInfo,
        string currentVersion,
        Action<string> onSkipVersion)
    {
        _updateService = updateService;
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
        if (IsDownloading || string.IsNullOrEmpty(DownloadUrl))
            return;

        IsDownloading = true;
        DownloadStatus = $"Downloading v{LatestVersion}...";

        try
        {
            var target = SelfUpdateHelper.ResolveUpdateTarget(
                DownloadFileName,
                LatestVersion);

            var progress = new Progress<double>(p =>
            {
                DownloadProgress = p * 100.0;
                DownloadStatus = $"Downloading release package... {DownloadProgress:F0}%";
            });

            await _updateService.DownloadUpdateAsync(DownloadUrl, target.TempDownloadPath, progress);

            DownloadStatus = "Download complete. Restarting into new build...";
            await Task.Delay(1000);

            SelfUpdateHelper.InstallAndLaunch(target);

            Environment.Exit(0);
        }
        catch (Exception ex)
        {
            DownloadStatus = $"Update failed: {ex.Message}";
            IsDownloading = false;
        }
    }

    [RelayCommand]
    public void SkipVersion()
    {
        _onSkipVersion(LatestVersion);
        RequestClose?.Invoke(this, EventArgs.Empty);
    }

    [RelayCommand]
    public void RemindLater()
    {
        if (!IsDownloading)
            RequestClose?.Invoke(this, EventArgs.Empty);
    }
}