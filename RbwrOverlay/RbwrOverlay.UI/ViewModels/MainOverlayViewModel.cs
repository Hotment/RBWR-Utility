using System.Net;
using System.Collections.ObjectModel;
using System.Diagnostics;
using System.Globalization;
using System.Runtime.InteropServices;
using Avalonia.Media;
using Avalonia.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using RbwrOverlay.Core.Calculations;
using RbwrOverlay.Core.Models;
using RbwrOverlay.Core.Services;
using RbwrOverlay.UI.Services;
using RbwrOverlay.Platform;

namespace RbwrOverlay.UI.ViewModels;

public enum HudTab
{
    Monitor,
    ServerSync,
    Settings,
    Feedback
}

public partial class MainOverlayViewModel : ViewModelBase, IDisposable
{
    public const string AppVersion = "2.4.2";
    public string GlobalAppVersion => AppVersion;
    public string AppVersionText => $"RBWR Overlay v{AppVersion}";
    public string VersionText => $"RBWR Overlay v{AppVersion}";

    private readonly Calculator _calc;
    private readonly ISettingsService _settingsService;
    private readonly IApiClient _apiClient;
    private readonly IProcessMonitor _processMonitor;
    private readonly ILoggingService _logger;
    private readonly IThemeService _themeService;
    private readonly AppSettings _settings;
    private bool _isInitializingThemes;

    private readonly SemaphoreSlim _connectLock = new(1, 1);
    public int MaxConnectionRetries { get; set; } = 2;
    public int ConnectionRetryDelayMs { get; set; } = 1000;

    private readonly DispatcherTimer _dtlTimer;
    private readonly DiscordPresenceService _discord;
    private bool _isUpdatingFields;
    private bool _isDisposed;

    private ServerInfo? _activeServer;
    private List<ServerInfo> _cachedServers = new();
    private DateTimeOffset? _heartbeatTimestamp;
    private double _initialDtl;
    private double? _lastSyncedDemand;
    private double? _lastSwitchedNextDemand;
    private double? _pendingDemandValue;
    private bool _nextDemandSwitched;
    private bool _demandChangedWaitingHeartbeat;
    private bool _isManualDemandOverride;
    private bool _zeroSecRefetchDone;
    private DateTime _lastServerPollTime = DateTime.MinValue;
    private bool _turbineAlertTriggered;
    private double? _liveTurbineHealth;
    private double? _liveFwp1Speed;
    private double? _liveFwp2Speed;
    private double _lastCalculatedThermal;
    private double _lastCalculatedFlow;
    private FwpSplitMode _fwpSplitMode = FwpSplitMode.LeadLag;
    private readonly HashSet<int> _triggeredDemandNotifications = new();
    private double? _lastNotifiedNextDemand;
    private const long RbwrPlaceId = RobloxLogReader.RbwrPlaceId;

    [DllImport("user32.dll")]
    private static extern bool MessageBeep(uint uType);

    private static void PlayNotificationChime()
    {
        if (OperatingSystem.IsWindows())
        {
            try { MessageBeep(0x00000040); } catch { }
            return;
        }

        if (OperatingSystem.IsLinux())
        {
            _ = Task.Run(() =>
            {
                string[] soundCandidates =
                {
                    "/usr/share/sounds/freedesktop/stereo/message.oga",
                    "/usr/share/sounds/freedesktop/stereo/bell.oga",
                    "/usr/share/sounds/ocean/stereo/message-new-instant.oga",
                    "/usr/share/sounds/ocean/stereo/bell.oga"
                };

                string? soundFile = soundCandidates.FirstOrDefault(File.Exists);
                (string cmd, string args)[] players = soundFile != null
                    ? new[]
                    {
                        ("paplay", $"\"{soundFile}\""),
                        ("pw-play", $"\"{soundFile}\""),
                        ("canberra-gtk-play", "-i message")
                    }
                    : new[]
                    {
                        ("canberra-gtk-play", "-i message")
                    };

                foreach (var (cmd, args) in players)
                {
                    try
                    {
                        using var proc = Process.Start(new ProcessStartInfo
                        {
                            FileName = cmd,
                            Arguments = args,
                            UseShellExecute = false,
                            CreateNoWindow = true,
                            RedirectStandardOutput = true,
                            RedirectStandardError = true
                        });
                        if (proc != null) return;
                    }
                    catch
                    {
                    }
                }
            });
        }
    }

    [ObservableProperty]
    private HudTab _currentTab = HudTab.Monitor;

    [ObservableProperty]
    private bool _isMonitorTabActive = true;

    [ObservableProperty]
    private bool _isSyncTabActive;

    [ObservableProperty]
    private bool _isSettingsTabActive;

    [ObservableProperty]
    private bool _isFeedbackTabActive;


    [ObservableProperty]
    private int _selectedUnit = 1;

    [ObservableProperty]
    private string _unitSuffix = "APRM";

    [ObservableProperty]
    private bool _isUnit1Active = true;

    [ObservableProperty]
    private bool _isUnit2Active;

    [ObservableProperty]
    private bool _isTcrActive;

    [ObservableProperty]
    private bool _isFwpActive;

    [ObservableProperty]
    private double _powerBarValue;

    [ObservableProperty]
    private double _powerBarMaximum = 120.0;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(CompactPrimaryDisplayBrush))]
    private IBrush _compactPrimaryBrush = ThemeService.ResolveBrush("NeonCyan", "#00f0ff");

    public IBrush CompactPrimaryDisplayBrush => ThemeService.TryResolveBrush("El_CompactPrimaryValue_Foreground") ?? CompactPrimaryBrush;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(CompactFlowDisplayBrush))]
    private IBrush _compactFlowBrush = ThemeService.ResolveBrush("TextMuted", "#73839c");

    public IBrush CompactFlowDisplayBrush => ThemeService.TryResolveBrush("El_CompactFlowValue_Foreground") ?? CompactFlowBrush;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(CompactLoadDisplayBrush))]
    private IBrush _compactLoadBrush = ThemeService.ResolveBrush("NeonCyan", "#00f0ff");

    public IBrush CompactLoadDisplayBrush => ThemeService.TryResolveBrush("El_CompactLoadValue_Foreground") ?? CompactLoadBrush;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsFwpAutoButtonActive))]
    private bool _isFwpAutoMode;

    [ObservableProperty]
    private bool _isFwpEqualMode;

    [ObservableProperty]
    private bool _isFwpLeadLagMode = true;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsFwpManualButtonActive))]
    [NotifyPropertyChangedFor(nameof(IsFwp1ManualInputVisible))]
    [NotifyPropertyChangedFor(nameof(IsFwp2ManualInputVisible))]
    [NotifyPropertyChangedFor(nameof(IsFwp1SpeedTextVisible))]
    [NotifyPropertyChangedFor(nameof(IsFwp2SpeedTextVisible))]
    private bool _isFwpManualMode;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsFwpAutoButtonActive))]
    [NotifyPropertyChangedFor(nameof(IsFwpManualButtonActive))]
    private bool _isFwpConfigMode;

    public bool IsFwpAutoButtonActive => IsFwpAutoMode || IsFwpConfigMode;
    public bool IsFwpManualButtonActive => IsFwpManualMode || IsFwpConfigMode;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsFwp1ManualInputVisible))]
    [NotifyPropertyChangedFor(nameof(IsFwp1SpeedTextVisible))]
    private bool _isFwp1ManualAuto;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsFwp2ManualInputVisible))]
    [NotifyPropertyChangedFor(nameof(IsFwp2SpeedTextVisible))]
    private bool _isFwp2ManualAuto;

    public bool IsFwp1ManualInputVisible => IsFwpManualMode && !IsFwp1ManualAuto;
    public bool IsFwp2ManualInputVisible => IsFwpManualMode && !IsFwp2ManualAuto;
    public bool IsFwp1SpeedTextVisible => !IsFwp1ManualInputVisible;
    public bool IsFwp2SpeedTextVisible => !IsFwp2ManualInputVisible;

    [ObservableProperty]
    private string _fwpSourceBadgeText = "CALC";

    [ObservableProperty]
    private string _fwp1SpeedInput = "50";

    [ObservableProperty]
    private string _fwp2SpeedInput = "50";

    [ObservableProperty]
    private string _fwp1SpeedText = "OFF";

    [ObservableProperty]
    private string _fwp2SpeedText = "OFF";

    [ObservableProperty]
    private string _fwp1FlowText = "OFF";

    [ObservableProperty]
    private string _fwp2FlowText = "OFF";

    [ObservableProperty]
    private string _fwp1OcvText = "OFF";

    [ObservableProperty]
    private double _fwp1OcvPercent;

    [ObservableProperty]
    private string _fwp1McvText = "OFF";

    [ObservableProperty]
    private double _fwp1McvPercent;

    [ObservableProperty]
    private string _fwp2OcvText = "OFF";

    [ObservableProperty]
    private double _fwp2OcvPercent;

    [ObservableProperty]
    private string _fwp2McvText = "OFF";

    [ObservableProperty]
    private double _fwp2McvPercent;

    [ObservableProperty]
    private string _demandInput = "0";

    [ObservableProperty]
    private string _rtpInput = "0.000";

    [ObservableProperty]
    private string _generatorLoadText = "0.00 MWe";

    [ObservableProperty]
    private string _feedwaterFlowText = "0.00 kg/s";

    [ObservableProperty]
    private string _auxUsageText = "61.32 MWe";

    [ObservableProperty]
    private string _mssText = "0.00% MSS";

    [ObservableProperty]
    private string _oclText = "0.00% OCL";

    [ObservableProperty]
    private double _deaeratorInletValvePercent;

    [ObservableProperty]
    private string _deaeratorInletValveText = "0.0%";

    [ObservableProperty]
    private string _detailedValveLeftLabelText = "DEAERATOR INLET VALVE";

    [ObservableProperty]
    private string _detailedValveLeftValueText = "0.0%";

    [ObservableProperty]
    private double _detailedValveLeftPercent;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(DeaeratorValveTextBrush))]
    [NotifyPropertyChangedFor(nameof(DeaeratorValveBarBrush))]
    private IBrush _detailedValveLeftBrush = ThemeService.ResolveBrush("NeonGreen", "#39ff14");

    public IBrush DeaeratorValveTextBrush => ThemeService.TryResolveBrush("El_DeaeratorValveValue_Foreground") ?? DetailedValveLeftBrush;
    public IBrush DeaeratorValveBarBrush => ThemeService.TryResolveBrush("El_DeaeratorValveBar_Foreground") ?? DetailedValveLeftBrush;
    public IBrush TurbineValveTextBrush => ThemeService.TryResolveBrush("El_TurbineValveValue_Foreground") ?? ThemeService.ResolveBrush("NeonPurple", "#b026ff");
    public IBrush TurbineValveBarBrush => ThemeService.TryResolveBrush("El_TurbineValveBar_Foreground") ?? ThemeService.ResolveBrush("NeonPurple", "#b026ff");

    [ObservableProperty]
    private TooltipItem? _detailedValveLeftTooltip;

    [ObservableProperty]
    private double _turbineControlValvePercent;

    [ObservableProperty]
    private string _turbineControlValveText = "0.0%";

    [ObservableProperty]
    private string _mainStatusPowerText = "0.00% APRM";

    [ObservableProperty]
    private string _mainStatusSubText = "APRM REACTOR POWER STATUS";

    [ObservableProperty]
    private double _thermalPowerPercent;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(PowerBannerBorderBrush))]
    [NotifyPropertyChangedFor(nameof(PowerBannerTextBrush))]
    private IBrush _mainPowerBrush = ThemeService.ResolveBrush("NeonCyan", "#00f0ff");

    public IBrush PowerBannerBorderBrush => ThemeService.TryResolveBrush("El_PowerBanner_BorderBrush") ?? ThemeService.TryResolveBrush("PowerBannerBorder") ?? MainPowerBrush;
    public IBrush PowerBannerTextBrush => ThemeService.TryResolveBrush("El_MainPowerReadout_Foreground") ?? ThemeService.TryResolveBrush("PowerBannerText") ?? MainPowerBrush;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(PowerBannerBarBrush))]
    private IBrush _powerBarBrush = ThemeService.ResolveBrush("NeonCyan", "#00f0ff");

    public IBrush PowerBannerBarBrush => ThemeService.TryResolveBrush("El_MainPowerBar_Foreground") ?? ThemeService.TryResolveBrush("PowerBannerBar") ?? PowerBarBrush;

    [ObservableProperty]
    private string _compactRtpText = "0.0% APRM";

    [ObservableProperty]
    private string _compactFlowText = "[0 kg/s]";

    [ObservableProperty]
    private string _compactLoadText = "0.00 MWe";

    [ObservableProperty]
    private string _compactSubLoadText = "Aux 61.32 MWe";

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(CompactSubLoadDisplayBrush))]
    private IBrush _compactSubLoadBrush = ThemeService.ResolveBrush("TextMuted", "#73839c");

    public IBrush CompactSubLoadDisplayBrush => ThemeService.TryResolveBrush("El_CompactSubLoadValue_Foreground") ?? CompactSubLoadBrush;

    [ObservableProperty]
    private string _detailedLoadLabelText = "GENERATOR LOAD";

    [ObservableProperty]
    private string _detailedLoadValueText = "0.00 MWe";

    [ObservableProperty]
    private string _detailedFlowLabelText = "FEEDWATER FLOW";

    [ObservableProperty]
    private string _detailedBottomRightText = "Aux Usage: 61.32 MWe";

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(AuxUsageTextBrush))]
    private IBrush _detailedBottomRightBrush = ThemeService.ResolveBrush("TextMuted", "#73839c");

    public IBrush AuxUsageTextBrush => ThemeService.TryResolveBrush("El_AuxUsageText_Foreground") ?? DetailedBottomRightBrush;

    [ObservableProperty]
    private TooltipItem? _mainBannerTooltip;

    [ObservableProperty]
    private TooltipItem? _detailedLoadTooltip;

    [ObservableProperty]
    private TooltipItem? _detailedFlowTooltip;

    [ObservableProperty]
    private TooltipItem? _detailedBottomRightTooltip;

    [ObservableProperty]
    private TooltipItem? _compactPrimaryTooltip;

    [ObservableProperty]
    private TooltipItem? _compactSecondaryTooltip;

    [ObservableProperty]
    private TooltipItem? _compactCounterTooltipItem;

    [ObservableProperty]
    private bool _isOverpowerRisk;

    [ObservableProperty]
    private bool _isError;

    [ObservableProperty]
    private string _recircIndicatorText = string.Empty;

    [ObservableProperty]
    private bool _isRecircOverrideActive;


    [ObservableProperty]
    private bool _isCompact;

    [ObservableProperty]
    private bool _isTopmost = true;

    [ObservableProperty]
    private bool _topmostOnRoblox = true;

    [ObservableProperty]
    private double _overlayOpacity = 0.90;

    [ObservableProperty]
    private double _uiScale = 1.0;

    [ObservableProperty]
    private double _uiScalePreview = 1.0;

    [ObservableProperty]
    private double _compactUiScale = 1.0;

    [ObservableProperty]
    private double _compactUiScalePreview = 1.0;

    public double ActiveUiScale => IsCompact ? CompactUiScale : UiScale;

    public double DemandSliderValue
    {
        get
        {
            if (double.TryParse(DemandInput, NumberStyles.Any, CultureInfo.InvariantCulture, out double val))
            {
                return Math.Clamp(val, 0.0, 1200.0);
            }
            return 0.0;
        }
        set
        {
            if (_isUpdatingFields) return;
            double clamped = Math.Clamp(value, 0.0, 1200.0);
            double snapped = Math.Round(clamped / 10.0) * 10.0;

            if (double.TryParse(DemandInput, NumberStyles.Any, CultureInfo.InvariantCulture, out double cur) && Math.Abs(cur - snapped) < 0.001)
            {
                return;
            }

            DemandInput = ((int)snapped).ToString(CultureInfo.InvariantCulture);
            OnPropertyChanged(nameof(DemandSliderValue));
            OnPropertyChanged(nameof(DemandSliderText));
            NotifyPresetStates();
        }
    }

    public string DemandSliderText => $"{DemandSliderValue:F0} MW";

    public bool IsPreset0Active => Math.Abs(DemandSliderValue - 0.0) < 0.001;
    public bool IsPreset300Active => Math.Abs(DemandSliderValue - 300.0) < 0.001;
    public bool IsPreset600Active => Math.Abs(DemandSliderValue - 600.0) < 0.001;
    public bool IsPreset950Active => Math.Abs(DemandSliderValue - 950.0) < 0.001;
    public bool IsPreset1100Active => Math.Abs(DemandSliderValue - 1100.0) < 0.001;
    public bool IsPreset1200Active => Math.Abs(DemandSliderValue - 1200.0) < 0.001;

    private void NotifyPresetStates()
    {
        OnPropertyChanged(nameof(IsPreset0Active));
        OnPropertyChanged(nameof(IsPreset300Active));
        OnPropertyChanged(nameof(IsPreset600Active));
        OnPropertyChanged(nameof(IsPreset950Active));
        OnPropertyChanged(nameof(IsPreset1100Active));
        OnPropertyChanged(nameof(IsPreset1200Active));
    }

    [ObservableProperty]
    private string _pinSymbol = "UNPIN";

    [ObservableProperty]
    private string _connectionStatusText = "UNSYNCED";

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(SyncBadgeBorderBrush))]
    [NotifyPropertyChangedFor(nameof(SyncBadgeTextBrush))]
    private IBrush _connectionStatusBrush = ThemeService.ResolveBrush("TextMuted", "#73839c");

    public IBrush SyncBadgeBorderBrush => ThemeService.TryResolveBrush("El_SyncBadge_BorderBrush") ?? ConnectionStatusBrush;
    public IBrush SyncBadgeTextBrush => ThemeService.TryResolveBrush("El_SyncBadgeText_Foreground") ?? ThemeService.TryResolveBrush("El_SyncBadge_Foreground") ?? ConnectionStatusBrush;

    [ObservableProperty]
    private string _heartbeatAgeText = "No Server Connected";

    [ObservableProperty]
    private string _currentJobId = string.Empty;

    [ObservableProperty]
    private string _jobIdInput = string.Empty;

    [ObservableProperty]
    private ObservableCollection<string> _cachedJobIds = new();

    [ObservableProperty]
    private string _serverDtlText = "---";

    [ObservableProperty]
    private string _compactServerDtlText = "--";

    [ObservableProperty]
    private bool _showNextDemandInCompact;

    [ObservableProperty]
    private string _compactDisplayCounterText = "--s";

    [ObservableProperty]
    private string _compactCounterTooltip = "Not Synced: No server connected. Click to toggle target/countdown or open Server Sync tab.";

    [ObservableProperty]
    private bool _isSynced;

    [ObservableProperty]
    private bool _isSyncError;

    [ObservableProperty]
    private bool _hasSyncIssue = true;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(CompactCounterDisplayBrush))]
    private IBrush _compactCounterBrush = ThemeService.ResolveBrush("TextMuted", "#73839c");

    public IBrush CompactCounterDisplayBrush => ThemeService.TryResolveBrush("El_CompactCounterText_Foreground") ?? ThemeService.TryResolveBrush("El_CompactCounterButton_Foreground") ?? CompactCounterBrush;

    [ObservableProperty]
    private IBrush _compactErrorIndicatorBrush = ThemeService.ResolveBrush("NeonGold", "#ffaa00");

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(DtlTextBrush))]
    private IBrush _serverDtlBrush = ThemeService.ResolveBrush("TextMuted", "#73839c");

    public IBrush DtlTextBrush => ThemeService.TryResolveBrush("El_DtlText_Foreground") ?? ServerDtlBrush;

    [ObservableProperty]
    private double _demandTimeLeftSeconds;

    [ObservableProperty]
    private string _dtlCountdownText = "--s";

    [ObservableProperty]
    private double _dtlProgressPercent = 100.0;

    [ObservableProperty]
    private string _customCalibInput = string.Empty;

    [ObservableProperty]
    private string _syncStatusMessage = string.Empty;

    [ObservableProperty]
    private IBrush _syncStatusBrush = ThemeService.ResolveBrush("NeonGreen", "#39ff14");

    [ObservableProperty]
    private double _turbineHealthValue = 100.0;

    [ObservableProperty]
    private string _turbineHealthText = "Turbine Health: --%";

    [ObservableProperty]
    private IBrush _turbineHealthBrush = ThemeService.ResolveBrush("NeonGreen", "#39ff14");


    [ObservableProperty]
    private string _demandThresholdSecondsInput = "60";

    [ObservableProperty]
    private string _recircOverrideInput = string.Empty;

    [ObservableProperty]
    private bool _enableTurbineHealthAlert;

    [ObservableProperty]
    private string _turbineHealthThresholdInput = "65";

    [ObservableProperty]
    private bool _enableDemandChangeNotification = true;

    [ObservableProperty]
    private string _demandNotifyNewTimeInput = string.Empty;

    public ObservableCollection<int> DemandNotifyTriggerTimes { get; } = new();
    public bool HasDemandNotifyTriggerTimes => DemandNotifyTriggerTimes.Count > 0;

    [ObservableProperty]
    private string _demandNotifyStatusText = "ENABLED";

    [ObservableProperty]
    private IBrush _demandNotifyStatusBrush = ThemeService.ResolveBrush("NeonGreen", "#39ff14");

    [ObservableProperty]
    private string _topmostStatusText = "ENABLED";

    [ObservableProperty]
    private IBrush _topmostStatusBrush = ThemeService.ResolveBrush("NeonGreen", "#39ff14");

    [ObservableProperty]
    private string _turbineAlertStatusText = "DISABLED";

    [ObservableProperty]
    private IBrush _turbineAlertStatusBrush = ThemeService.ResolveBrush("NeonRed", "#ff003c");

    [ObservableProperty]
    private bool _showTooltips = true;

    [ObservableProperty]
    private bool _enableDiscordPresence = true;

    [ObservableProperty]
    private string _discordPresenceStatusText = "ENABLED";

    [ObservableProperty]
    private IBrush _discordPresenceStatusBrush = ThemeService.ResolveBrush("NeonGreen", "#39ff14");

    [ObservableProperty]
    private string _tooltipsStatusText = "ENABLED";

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(TooltipsButtonDisplayBrush))]
    private IBrush _tooltipsStatusBrush = ThemeService.ResolveBrush("NeonGreen", "#39ff14");

    public IBrush TooltipsButtonDisplayBrush => ThemeService.TryResolveBrush("El_TooltipsToggleButton_Foreground") ?? TooltipsStatusBrush;

    [ObservableProperty]
    private bool _autoSyncOnJoin = true;

    [ObservableProperty]
    private string _autoSyncOnJoinStatusText = "ENABLED";

    [ObservableProperty]
    private IBrush _autoSyncOnJoinStatusBrush = ThemeService.ResolveBrush("NeonGreen", "#39ff14");


    [ObservableProperty]
    private string _feedbackAuthor = string.Empty;

    [ObservableProperty]
    private string _feedbackContent = string.Empty;

    [ObservableProperty]
    private bool _feedbackIsAnonymous = true;

    [ObservableProperty]
    private string _feedbackStatusMessage = string.Empty;

    [ObservableProperty]
    private IBrush _feedbackStatusBrush = ThemeService.ResolveBrush("NeonCyan", "#00f0ff");

    [ObservableProperty]
    private bool _isSubmittingFeedback;

    [ObservableProperty]
    private string _updateStatusText = "Checking for updates...";

    [ObservableProperty]
    private bool _isUpdateAvailable;

    [ObservableProperty]
    private string _latestVersionText = string.Empty;

    [ObservableProperty]
    private string _releaseNotesText = string.Empty;

    [ObservableProperty]
    private string _downloadUrl = string.Empty;

    [ObservableProperty]
    private string _downloadFileName = string.Empty;

    public ObservableCollection<InstalledThemeInfo> AvailableThemes { get; } = new();

    [ObservableProperty]
    private InstalledThemeInfo? _selectedThemeItem;

    [ObservableProperty]
    private string _themeStatusMessage = string.Empty;

    [ObservableProperty]
    private bool _hasThemeStatusMessage;

    [ObservableProperty]
    private IBrush _themeStatusBrush = ThemeService.ResolveBrush("NeonCyan", "#00f0ff");

    public event Action<string, string, bool>? RequestShowMessage;
    public event Action<UpdateInfo>? RequestShowUpdate;
    public event Action? RequestQuit;
    public event Action? RequestOpenTablet;
    public event Action? RequestOpenThemeSelector;
    public event Action? RequestInstallThemePicker;
    public bool IsTabletOpen { get; set; }
    public IApiClient ApiClient => _apiClient;

    [RelayCommand]
    public void OpenTablet() => RequestOpenTablet?.Invoke();

    internal Tablet.ViewModels.TabletViewModel CreateTabletViewModel() =>
        new(_settings, _settingsService, _processMonitor, _logger, () => CurrentJobId);

    public MainOverlayViewModel(
        ISettingsService? settingsService = null,
        IApiClient? apiClient = null,
        IProcessMonitor? processMonitor = null,
        ILoggingService? logger = null,
        IThemeService? themeService = null)
    {
        _logger = logger ?? LoggingService.Instance;
        _settingsService = settingsService ?? new SettingsService(_logger);
        _settings = _settingsService.LoadSettings();
        _apiClient = apiClient ?? new ApiClient(logger: _logger);
        _processMonitor = processMonitor ?? ProcessMonitorFactory.Create(_logger);
        _themeService = themeService ?? new ThemeService(_logger);

        int initialUnit = _settings.SelectedUnit is >= 1 and <= 4 ? _settings.SelectedUnit : 1;
        _settings.SelectedUnit = initialUnit;

        _calc = new Calculator(_settings.Usage)
        {
            SelectedUnit = initialUnit
        };

        _selectedUnit = initialUnit;
        if (!Enum.TryParse<FwpSplitMode>(_settings.FwpSplitMode, ignoreCase: true, out _fwpSplitMode))
        {
            _fwpSplitMode = FwpSplitMode.LeadLag;
            _settings.FwpSplitMode = nameof(FwpSplitMode.LeadLag);
        }
        _isFwpAutoMode = _fwpSplitMode == FwpSplitMode.Auto;
        _isFwpEqualMode = _fwpSplitMode == FwpSplitMode.Equal;
        _isFwpLeadLagMode = _fwpSplitMode == FwpSplitMode.LeadLag;
        _isFwpManualMode = _fwpSplitMode == FwpSplitMode.Manual;
        _isFwpConfigMode = _fwpSplitMode == FwpSplitMode.Config;
        _isFwp1ManualAuto = _settings.ManualFwp1Auto && !_settings.ManualFwp2Auto;
        _isFwp2ManualAuto = _settings.ManualFwp2Auto;
        _fwp1SpeedInput = Math.Clamp(_settings.ManualFwp1Speed, 0.0, 100.0).ToString("0.#", CultureInfo.InvariantCulture);
        _fwp2SpeedInput = Math.Clamp(_settings.ManualFwp2Speed, 0.0, 100.0).ToString("0.#", CultureInfo.InvariantCulture);
        _isCompact = _settings.IsCompact;
        _isTopmost = _settings.IsTopmost;
        _topmostOnRoblox = _settings.TopmostOnRoblox;
        _overlayOpacity = _settings.Opacity;
        _uiScale = _settings.UiScale <= 0 ? 1.0 : _settings.UiScale;
        _uiScalePreview = _uiScale;
        _compactUiScale = _settings.CompactUiScale <= 0 ? 1.0 : _settings.CompactUiScale;
        _compactUiScalePreview = _compactUiScale;
        _currentJobId = _settings.LastJobId;
        _jobIdInput = _settings.LastJobId;

        _demandThresholdSecondsInput = _settings.NextDemandThresholdSeconds.ToString();
        _enableTurbineHealthAlert = _settings.EnableTurbineHealthAlert;
        _turbineHealthThresholdInput = ((int)_settings.TurbineHealthThreshold).ToString();
        _enableDemandChangeNotification = _settings.EnableDemandChangeNotification;
        SyncDemandNotifyTriggerTimesFromSettings();
        _showTooltips = _settings.ShowTooltips;
        TooltipCatalog.SetEnabled(_showTooltips);
        _enableDiscordPresence = _settings.EnableDiscordPresence;
        _autoSyncOnJoin = _settings.AutoSyncOnJoin;

        _discord = new DiscordPresenceService(_logger);
        _discord.SetEnabled(_enableDiscordPresence);

        UpdatePinSymbol();
        UpdateUnitVisuals();
        UpdateSettingsVisuals();
        UpdateSyncVisuals();
        InitializeThemes();

        _dtlTimer = new DispatcherTimer
        {
            Interval = TimeSpan.FromSeconds(1)
        };
        _dtlTimer.Tick += OnDtlTimerTick;
        _dtlTimer.Start();

        _processMonitor.RobloxActiveChanged += OnRobloxActiveChanged;
        _processMonitor.StartMonitoring();

        UpdateCalculationsFromDemand(0.0);

        if (!string.IsNullOrEmpty(_currentJobId))
        {
            Dispatcher.UIThread.Post(async () => await ConnectServerAsync(_currentJobId, false));
        }

        _ = RunUpdateCheckAsync(isManual: false);
    }


    partial void OnUiScaleChanged(double value)
    {
        _uiScalePreview = value;
        _settings.UiScale = Math.Round(value, 2);
        _settingsService.SaveSettings(_settings);
        OnPropertyChanged(nameof(ActiveUiScale));
    }

    partial void OnCompactUiScaleChanged(double value)
    {
        _compactUiScalePreview = value;
        _settings.CompactUiScale = Math.Round(value, 2);
        _settingsService.SaveSettings(_settings);
        OnPropertyChanged(nameof(ActiveUiScale));
    }

    partial void OnIsCompactChanged(bool value)
    {
        OnPropertyChanged(nameof(ActiveUiScale));
    }

    partial void OnDemandInputChanged(string value)
    {
        OnPropertyChanged(nameof(DemandSliderValue));
        OnPropertyChanged(nameof(DemandSliderText));
        NotifyPresetStates();

        if (_isUpdatingFields) return;
        if (double.TryParse(value, NumberStyles.Any, CultureInfo.InvariantCulture, out double dem))
        {
            _demandChangedWaitingHeartbeat = true;
            _isManualDemandOverride = true;
            _pendingDemandValue = dem;
            UpdateCalculationsFromDemand(dem);
        }
    }

    partial void OnRtpInputChanged(string value)
    {
        if (_isUpdatingFields) return;
        if (double.TryParse(value, NumberStyles.Any, CultureInfo.InvariantCulture, out double rtp))
        {
            UpdateCalculationsFromRtp(rtp);
        }
    }

    partial void OnFwp1SpeedInputChanged(string value)
    {
        if (_isUpdatingFields) return;
        if (double.TryParse(value, NumberStyles.Any, CultureInfo.InvariantCulture, out double spd))
        {
            _settings.ManualFwp1Speed = Math.Clamp(spd, 0.0, 100.0);
            _settingsService.SaveSettings(_settings);
            UpdateFwpReadouts();
        }
    }

    partial void OnFwp2SpeedInputChanged(string value)
    {
        if (_isUpdatingFields) return;
        if (double.TryParse(value, NumberStyles.Any, CultureInfo.InvariantCulture, out double spd))
        {
            _settings.ManualFwp2Speed = Math.Clamp(spd, 0.0, 100.0);
            _settingsService.SaveSettings(_settings);
            UpdateFwpReadouts();
        }
    }

    public void UpdateCalculationsFromDemand(double demand)
    {
        if (_isUpdatingFields) return;
        _isUpdatingFields = true;

        try
        {
            if (demand < 0)
            {
                SetErrorState();
            }
            else
            {
                double thermal = _calc.CalcThermal(demand);
                double flow = _calc.CalcFlow(thermal);
                double genLoad = _calc.CalcGenLoad(thermal);

                RtpInput = thermal.ToString("F3", CultureInfo.InvariantCulture);
                _settings.Usage = _calc.Usage;

                RenderOutputs(thermal, flow, genLoad);
            }
        }
        catch
        {
            SetErrorState();
        }
        finally
        {
            _isUpdatingFields = false;
        }
    }

    public void UpdateCalculationsFromRtp(double thermal)
    {
        if (_isUpdatingFields) return;
        _isUpdatingFields = true;

        try
        {
            if (thermal < 0 || thermal > 250)
            {
                SetErrorState();
            }
            else
            {
                double flow = _calc.CalcFlow(thermal);
                double genLoad = _calc.CalcGenLoad(thermal);

                var uCalc = _calc.SelectedUnit == 1 ? _calc.UsageCalc1 : _calc.UsageCalc2;
                _calc.Usage = uCalc.CalculateUsage(flow, thermal, _calc.RecircOverride ?? _calc.EstimatedNextRecirc, _calc.LiveAprm, _calc.LiveRecirc);

                double demand = Math.Max(0.0, Math.Round(genLoad - _calc.Usage));
                DemandInput = ((int)Math.Round(demand)).ToString(CultureInfo.InvariantCulture);

                RenderOutputs(thermal, flow, genLoad);
            }
        }
        catch
        {
            SetErrorState();
        }
        finally
        {
            _isUpdatingFields = false;
        }
    }

    internal static string FormatCompact(double value, int decimals = 2)
    {
        if (!double.IsFinite(value)) return "OFFSCALE";
        double av = Math.Abs(value);
        if (av >= 1e6) return value.ToString("0.##e+0", CultureInfo.InvariantCulture);
        return value.ToString($"F{decimals}", CultureInfo.InvariantCulture);
    }

    private void RenderOutputs(double thermal, double flow, double genLoad)
    {
        IsError = false;
        _lastCalculatedThermal = thermal;
        _lastCalculatedFlow = flow;
        bool isTcr = _calc.SelectedUnit == 3;
        bool isFwp = _calc.SelectedUnit == 4;
        UnitSuffix = _calc.SelectedUnit == 1 ? "APRM" : "RTP";

        double mss = _calc.CalcMss(thermal);
        double ocl = _calc.CalcOcl(thermal);
        double dioValve = _calc.CalcDeaeratorInletValve(thermal);
        double tcvValve = _calc.CalcTurbineControlValve(thermal);

        GeneratorLoadText = $"{FormatCompact(genLoad, 2)} MWe";
        FeedwaterFlowText = $"{FormatCompact(flow, 2)} kg/s";
        AuxUsageText = $"{FormatCompact(_calc.Usage, 2)} MWe";
        MssText = $"{FormatCompact(mss, 2)}% MSS";
        OclText = $"{FormatCompact(ocl, 2)}% OCL";
        DeaeratorInletValvePercent = double.IsFinite(dioValve) ? dioValve : 0.0;
        DeaeratorInletValveText = $"{FormatCompact(dioValve, 1)}%";
        TurbineControlValvePercent = double.IsFinite(tcvValve) ? tcvValve : 0.0;
        TurbineControlValveText = $"{FormatCompact(tcvValve, 1)}%";
        CompactFlowText = $"[{FormatCompact(Math.Round(flow), 0)} kg/s]";

        ThermalPowerPercent = double.IsFinite(thermal) ? Math.Clamp(thermal, 0.0, 120.0) : 120.0;

        if (isFwp)
        {
            DetailedLoadLabelText = "GENERATOR LOAD";
            DetailedLoadValueText = $"{FormatCompact(genLoad, 2)} MWe";
            DetailedFlowLabelText = "FEEDWATER FLOW";
            UpdateTcrTurbineHealthReadouts();
            UpdateFwpReadouts();
            UpdateRecircIndicator();
            return;
        }

        if (isTcr)
        {
            MainStatusPowerText = $"{FormatCompact(mss, 2)}% MSS / {FormatCompact(ocl, 2)}% OCL";
            CompactRtpText = $"{FormatCompact(mss, 1)}% MSS";
            CompactLoadText = $"{FormatCompact(ocl, 1)}% OCL";
            DetailedLoadLabelText = "GENERATOR LOAD";
            DetailedLoadValueText = $"{FormatCompact(genLoad, 2)} MWe";
            DetailedFlowLabelText = "STEAM FLOW";
            DetailedBottomRightText = $"Aux Usage: {FormatCompact(_calc.Usage, 2)} MWe";
        }
        else
        {
            MainStatusPowerText = $"{FormatCompact(thermal, 2)}% {UnitSuffix}";
            CompactRtpText = $"{FormatCompact(thermal, 1)}% {UnitSuffix}";
            CompactLoadText = $"{FormatCompact(genLoad, 2)} MWe";
            CompactSubLoadText = $"Aux {FormatCompact(_calc.Usage, 2)} MWe";
            DetailedLoadLabelText = "GENERATOR LOAD";
            DetailedLoadValueText = $"{FormatCompact(genLoad, 2)} MWe";
            DetailedFlowLabelText = "FEEDWATER FLOW";
            DetailedBottomRightText = $"Aux Usage: {FormatCompact(_calc.Usage, 2)} MWe";
        }

        UpdateTcrTurbineHealthReadouts();

        PowerBarMaximum = 120.0;
        PowerBarValue = ThermalPowerPercent;
        CompactFlowBrush = ThemeService.ResolveBrush("TextMuted", "#73839c");
        CompactLoadBrush = ThemeService.ResolveBrush("NeonCyan", "#00f0ff");

        const double limit = 108.0;
        if (thermal > limit)
        {
            IsOverpowerRisk = true;
            MainStatusSubText = $"SCRAM OVERPOWER RISK (>{limit:F0}%)";
            MainPowerBrush = ThemeService.ResolveBrush("NeonRed", "#ff003c");
            PowerBarBrush = ThemeService.ResolveBrush("NeonRed", "#ff003c");
        }
        else if (thermal >= 95.0)
        {
            IsOverpowerRisk = false;
            MainStatusSubText = "APPROACHING PEAK LOAD";
            MainPowerBrush = ThemeService.ResolveBrush("NeonGold", "#ffaa00");
            PowerBarBrush = ThemeService.ResolveBrush("NeonGold", "#ffaa00");
        }
        else
        {
            IsOverpowerRisk = false;
            MainStatusSubText = isTcr ? "MAIN STEAM SEALING & OIL COOLING STATUS" : "APRM REACTOR POWER STATUS";
            MainPowerBrush = ThemeService.ResolveBrush("NeonCyan", "#00f0ff");
            PowerBarBrush = ThemeService.ResolveBrush("NeonCyan", "#00f0ff");
        }

        CompactPrimaryBrush = MainPowerBrush;
        UpdateFwpReadouts();
        UpdateRecircIndicator();
    }

    private void SetErrorState()
    {
        IsError = true;
        bool isTcr = _calc.SelectedUnit == 3;
        bool isFwp = _calc.SelectedUnit == 4;
        var red = ThemeService.ResolveBrush("NeonRed", "#ff003c");
        var muted = ThemeService.ResolveBrush("TextMuted", "#73839c");

        GeneratorLoadText = "ERROR";
        FeedwaterFlowText = "ERROR";
        AuxUsageText = "---";
        MssText = "ERROR";
        OclText = "ERROR";
        DeaeratorInletValvePercent = 0;
        DeaeratorInletValveText = "ERROR";
        TurbineControlValvePercent = 0;
        TurbineControlValveText = "ERROR";
        MainStatusPowerText = "ERR";
        MainStatusSubText = "VALUE OUT OF RANGE";
        CompactRtpText = "ERR";
        CompactFlowText = "[---]";
        CompactFlowBrush = muted;
        CompactLoadText = "ERROR";
        CompactLoadBrush = red;
        DetailedLoadValueText = "ERROR";
        DetailedBottomRightText = isFwp ? "RTP: ---" : "Aux Usage: ---";
        if (!isTcr)
        {
            CompactSubLoadText = isFwp ? "--" : "Aux ---";
            CompactSubLoadBrush = muted;
        }
        Fwp1SpeedText = "ERR";
        Fwp2SpeedText = "ERR";
        Fwp1OcvText = "ERR";
        Fwp1McvText = "ERR";
        Fwp2OcvText = "ERR";
        Fwp2McvText = "ERR";
        Fwp1OcvPercent = 0;
        Fwp1McvPercent = 0;
        Fwp2OcvPercent = 0;
        Fwp2McvPercent = 0;
        UpdateTcrTurbineHealthReadouts();
        ThermalPowerPercent = 0;
        PowerBarValue = 0;
        MainPowerBrush = red;
        PowerBarBrush = red;
        CompactPrimaryBrush = red;
        UpdateRecircIndicator();
    }

    private void UpdateRecircIndicator()
    {
        if (_calc.RecircOverride.HasValue)
        {
            IsRecircOverrideActive = true;
            RecircIndicatorText = $"OVR: {_calc.RecircOverride.Value:F0}%";
        }
        else
        {
            IsRecircOverrideActive = false;
            RecircIndicatorText = string.Empty;
        }
    }


    [RelayCommand]
    public void SwitchTab(string tabName)
    {
        CurrentTab = tabName switch
        {
            "Sync" => HudTab.ServerSync,
            "Settings" => HudTab.Settings,
            "Feedback" => HudTab.Feedback,
            _ => HudTab.Monitor
        };

        IsMonitorTabActive = CurrentTab == HudTab.Monitor;
        IsSyncTabActive = CurrentTab == HudTab.ServerSync;
        IsSettingsTabActive = CurrentTab == HudTab.Settings;
        IsFeedbackTabActive = CurrentTab == HudTab.Feedback;
    }


    [RelayCommand]
    public void SelectUnit(object? parameter)
    {
        int unit = 1;
        if (parameter is int i) unit = i;
        else if (parameter is string s)
        {
            if (s.Equals("TCR", StringComparison.OrdinalIgnoreCase)) unit = 3;
            else if (s.Equals("FWP", StringComparison.OrdinalIgnoreCase)) unit = 4;
            else if (int.TryParse(s, out int parsed)) unit = parsed;
        }
        else if (parameter is double d) unit = (int)d;

        if (unit is < 1 or > 4) return;
        SelectedUnit = unit;
        _calc.SelectedUnit = unit;
        _settings.SelectedUnit = unit;
        _demandChangedWaitingHeartbeat = false;

        UpdateUnitVisuals();

        if (_activeServer != null)
        {
            var uState = unit == 1 ? _activeServer.Unit1 : _activeServer.Unit2;
            ApplyServerRecircContext(uState, _nextDemandSwitched);
            if (uState != null)
            {
                double? targetDem = _nextDemandSwitched ? uState.NextDemand : uState.Demand;
                if (targetDem.HasValue)
                {
                    _lastSyncedDemand = targetDem.Value;
                    double cVal = Math.Max(0, targetDem.Value);
                    DemandInput = ((int)Math.Round(cVal)).ToString(CultureInfo.InvariantCulture);
                    _isManualDemandOverride = false;
                    UpdateCalculationsFromDemand(cVal);
                }
            }
        }
        else
        {
            if (double.TryParse(DemandInput, NumberStyles.Any, CultureInfo.InvariantCulture, out double dVal))
            {
                UpdateCalculationsFromDemand(dVal);
            }
        }

        _settingsService.SaveSettings(_settings);
    }

    [RelayCommand]
    public void SelectFwpSplitMode(string? modeName)
    {
        if (string.IsNullOrWhiteSpace(modeName)) return;
        if (!Enum.TryParse<FwpSplitMode>(modeName.Trim(), ignoreCase: true, out var parsed)
            || parsed == FwpSplitMode.Config)
        {
            return;
        }

        _fwpSplitMode = parsed;
        IsFwpAutoMode = _fwpSplitMode == FwpSplitMode.Auto;
        IsFwpEqualMode = _fwpSplitMode == FwpSplitMode.Equal;
        IsFwpLeadLagMode = _fwpSplitMode == FwpSplitMode.LeadLag;
        IsFwpManualMode = _fwpSplitMode == FwpSplitMode.Manual;
        IsFwpConfigMode = false;

        _settings.FwpSplitMode = _fwpSplitMode.ToString();
        _settingsService.SaveSettings(_settings);
        UpdateFwpReadouts();
    }

    [RelayCommand]
    public void ToggleFwp1ManualAuto()
    {
        bool next = !IsFwp1ManualAuto;
        IsFwp1ManualAuto = next;
        if (next) IsFwp2ManualAuto = false;
        _settings.ManualFwp1Auto = IsFwp1ManualAuto;
        _settings.ManualFwp2Auto = IsFwp2ManualAuto;
        _settingsService.SaveSettings(_settings);
        UpdateFwpReadouts();
    }

    [RelayCommand]
    public void ToggleFwp2ManualAuto()
    {
        bool next = !IsFwp2ManualAuto;
        IsFwp2ManualAuto = next;
        if (next) IsFwp1ManualAuto = false;
        _settings.ManualFwp1Auto = IsFwp1ManualAuto;
        _settings.ManualFwp2Auto = IsFwp2ManualAuto;
        _settingsService.SaveSettings(_settings);
        UpdateFwpReadouts();
    }

    [RelayCommand]
    public void AdjustDemand(object? parameter)
    {
        double delta = 0.0;
        if (parameter is double d) delta = d;
        else if (parameter is int i) delta = i;
        else if (parameter is string s && double.TryParse(s, NumberStyles.Any, CultureInfo.InvariantCulture, out double parsed)) delta = parsed;

        if (!double.TryParse(DemandInput, NumberStyles.Any, CultureInfo.InvariantCulture, out double val))
        {
            val = 0.0;
        }

        double newVal = Math.Max(0.0, Math.Round(val + delta));
        _demandChangedWaitingHeartbeat = true;
        _pendingDemandValue = newVal;
        DemandInput = ((int)newVal).ToString(CultureInfo.InvariantCulture);
        UpdateCalculationsFromDemand(newVal);
    }

    [RelayCommand]
    public void SetPresetDemand(object? parameter)
    {
        double presetValue = 0.0;
        if (parameter is double d) presetValue = d;
        else if (parameter is int i) presetValue = i;
        else if (parameter is string s && double.TryParse(s, NumberStyles.Any, CultureInfo.InvariantCulture, out double parsed)) presetValue = parsed;

        double rounded = Math.Round(presetValue);
        _demandChangedWaitingHeartbeat = true;
        _pendingDemandValue = rounded;
        DemandInput = ((int)rounded).ToString(CultureInfo.InvariantCulture);
        UpdateCalculationsFromDemand(rounded);
    }

    [RelayCommand]
    public void CommitUiScale()
    {
        double clamped = Math.Clamp(Math.Round(UiScalePreview, 2), 0.5, 3.0);
        UiScale = clamped;
        UiScalePreview = clamped;
    }

    [RelayCommand]
    public void CommitCompactUiScale()
    {
        double clamped = Math.Clamp(Math.Round(CompactUiScalePreview, 2), 0.5, 3.0);
        CompactUiScale = clamped;
        CompactUiScalePreview = clamped;
    }

    [RelayCommand]
    public void SetUiScalePreset(object? parameter)
    {
        double scale = 1.0;
        if (parameter is double d) scale = d;
        else if (parameter is string s && double.TryParse(s, NumberStyles.Any, CultureInfo.InvariantCulture, out double parsed)) scale = parsed;
        scale = Math.Clamp(scale, 0.5, 3.0);
        UiScalePreview = scale;
        UiScale = scale;
    }

    [RelayCommand]
    public void SetCompactUiScalePreset(object? parameter)
    {
        double scale = 1.0;
        if (parameter is double d) scale = d;
        else if (parameter is string s && double.TryParse(s, NumberStyles.Any, CultureInfo.InvariantCulture, out double parsed)) scale = parsed;
        scale = Math.Clamp(scale, 0.5, 3.0);
        CompactUiScalePreview = scale;
        CompactUiScale = scale;
    }

    [RelayCommand]
    public void ResetRecircOverride()
    {
        _calc.RecircOverride = null;
        RecircOverrideInput = string.Empty;
        UpdateRecircIndicator();
        if (double.TryParse(DemandInput, NumberStyles.Any, CultureInfo.InvariantCulture, out double dVal))
        {
            UpdateCalculationsFromDemand(dVal);
        }
    }

    [RelayCommand]
    public void ToggleCompact()
    {
        IsCompact = !IsCompact;
        _settings.IsCompact = IsCompact;
        _settingsService.SaveSettings(_settings);
    }

    [RelayCommand]
    public void ToggleTopmost()
    {
        IsTopmost = !IsTopmost;
        _settings.IsTopmost = IsTopmost;
        UpdatePinSymbol();
        _settingsService.SaveSettings(_settings);
    }

    [RelayCommand]
    public void Quit() => RequestQuit?.Invoke();


    [RelayCommand]
    public async Task ConnectServerFromInputAsync()
    {
        if (!string.IsNullOrWhiteSpace(JobIdInput))
        {
            await ConnectServerAsync(JobIdInput.Trim(), true);
        }
    }

    public async Task ConnectServerAsync(string query, bool isUserInitiated = false)
    {
        if (string.IsNullOrWhiteSpace(query)) return;

        if (isUserInitiated)
        {
            await _connectLock.WaitAsync();
        }
        else
        {
            if (!await _connectLock.WaitAsync(0))
            {
                return;
            }
        }

        try
        {
            CurrentJobId = query.Trim();
            JobIdInput = CurrentJobId;
            _settings.LastJobId = CurrentJobId;
            _settingsService.SaveSettings(_settings);

            if (isUserInitiated)
            {
                _demandChangedWaitingHeartbeat = false;
                _lastSyncedDemand = null;
            }

            int retriesAttempted = 0;
            ServerFetchResult fetchResult;

            while (true)
            {
                fetchResult = await _apiClient.GetLatestServersDetailedAsync();

                if (fetchResult.IsSuccess || fetchResult.ErrorKind != ServerFetchErrorKind.ConnectionLost || retriesAttempted >= MaxConnectionRetries)
                {
                    break;
                }

                retriesAttempted++;
                SetSyncStatus($"Connection lost with server. Retrying (attempt {retriesAttempted}/{MaxConnectionRetries})...", "#ffaa00");
                ConnectionStatusText = "RETRYING";
                ConnectionStatusBrush = ThemeService.ResolveBrush("NeonGold", "#ffaa00");
                UpdateSyncVisuals();

                if (ConnectionRetryDelayMs > 0)
                {
                    await Task.Delay(ConnectionRetryDelayMs);
                }
            }

            if (fetchResult.IsSuccess)
            {
                var servers = fetchResult.Servers;
                if (servers.Count > 0)
                {
                    _cachedServers = servers;
                    CachedJobIds.Clear();
                    foreach (var s in servers)
                    {
                        if (!string.IsNullOrEmpty(s.JobId) && !CachedJobIds.Contains(s.JobId))
                        {
                            CachedJobIds.Add(s.JobId);
                        }
                    }

                    var matched = _apiClient.FindServerByIdOrJobId(servers, CurrentJobId);
                    if (matched != null)
                    {
                        var missing = matched.ValidateSync();
                        if (missing.Count == 0)
                        {
                            string syncMsg = retriesAttempted > 0
                                ? $"Server Synced Successfully (reconnected after {retriesAttempted} {(retriesAttempted == 1 ? "retry" : "retries")})"
                                : "Server Synced Successfully";
                            OnServerConnected(matched, syncMsg);
                        }
                        else
                        {
                            ClearLiveServerState();
                            IsSynced = false;
                            IsSyncError = true;
                            HasSyncIssue = true;
                            SetSyncStatus($"Sync Warning: Missing {string.Join(", ", missing)}", "#ffaa00");
                            ConnectionStatusText = "DESYNCED";
                            ConnectionStatusBrush = ThemeService.ResolveBrush("NeonGold", "#ffaa00");
                            UpdateSyncVisuals();
                        }
                    }
                    else
                    {
                        ClearLiveServerState();
                        IsSynced = false;
                        IsSyncError = true;
                        HasSyncIssue = true;
                        SetSyncStatus($"Server '{CurrentJobId}' not found in public list", "#ff003c");
                        ConnectionStatusText = "DESYNCED";
                        ConnectionStatusBrush = ThemeService.ResolveBrush("NeonGold", "#ffaa00");
                        UpdateSyncVisuals();
                    }
                }
                else
                {
                    ClearLiveServerState();
                    IsSynced = false;
                    IsSyncError = true;
                    HasSyncIssue = true;
                    SetSyncStatus("No active servers found on API", "#ff003c");
                    ConnectionStatusText = "UNSYNCED";
                    ConnectionStatusBrush = ThemeService.ResolveBrush("NeonRed", "#ff003c");
                    UpdateSyncVisuals();
                }
            }
            else
            {
                ClearLiveServerState();
                IsSynced = false;
                IsSyncError = true;
                HasSyncIssue = true;
                ConnectionStatusText = "UNSYNCED";
                ConnectionStatusBrush = ThemeService.ResolveBrush("NeonRed", "#ff003c");

                switch (fetchResult.ErrorKind)
                {
                    case ServerFetchErrorKind.ConnectionLost:
                        string retryInfo = retriesAttempted > 0
                            ? $" (retried {retriesAttempted}x)"
                            : " (retried)";
                        string detail = !string.IsNullOrWhiteSpace(fetchResult.ErrorMessage)
                            ? $": {fetchResult.ErrorMessage}"
                            : "";
                        SetSyncStatus($"Connection lost with server{retryInfo}{detail}", "#ff003c");
                        break;

                    case ServerFetchErrorKind.HttpError:
                        string httpMsg = fetchResult.StatusCode switch
                        {
                            HttpStatusCode.NotFound => "Server API endpoint not found (HTTP 404)",
                            HttpStatusCode.InternalServerError => "Server internal error (HTTP 500)",
                            (HttpStatusCode)429 => "Server API rate limited (HTTP 429)",
                            HttpStatusCode.Forbidden => "Server API access forbidden (HTTP 403)",
                            HttpStatusCode.Unauthorized => "Server API unauthorized (HTTP 401)",
                            _ => !string.IsNullOrWhiteSpace(fetchResult.ErrorMessage)
                                ? fetchResult.ErrorMessage
                                : $"Server API error: HTTP {(int?)fetchResult.StatusCode} ({fetchResult.StatusCode})"
                        };
                        SetSyncStatus(httpMsg, "#ff003c");
                        break;

                    case ServerFetchErrorKind.ParseError:
                        SetSyncStatus($"Invalid response format: {fetchResult.ErrorMessage ?? "Malformed JSON"}", "#ff003c");
                        break;

                    default:
                        SetSyncStatus(!string.IsNullOrWhiteSpace(fetchResult.ErrorMessage)
                            ? fetchResult.ErrorMessage
                            : "Failed to contact server API", "#ff003c");
                        break;
                }

                UpdateSyncVisuals();
            }
        }
        catch (Exception ex)
        {
            _logger.Warning($"Error during server connection sync: {ex.Message}");
            ClearLiveServerState();
            IsSynced = false;
            IsSyncError = true;
            HasSyncIssue = true;
            SetSyncStatus($"Error syncing server: {ex.Message}", "#ff003c");
            ConnectionStatusText = "UNSYNCED";
            ConnectionStatusBrush = ThemeService.ResolveBrush("NeonRed", "#ff003c");
            UpdateSyncVisuals();
        }
        finally
        {
            _connectLock.Release();
        }
    }

    private void ClearLiveServerState()
    {
        _activeServer = null;
        _liveFwp1Speed = null;
        _liveFwp2Speed = null;
        UpdateFwpReadouts();
    }

    private void ApplyServerRecircContext(UnitState? uState, bool useNextEstimate)
    {
        if (uState == null)
        {
            _calc.LiveAprm = null;
            _calc.LiveRecirc = null;
            _calc.EstimatedNextRecirc = null;
            return;
        }
        _calc.LiveAprm = uState.CurrentAprm;
        _calc.LiveRecirc = uState.CurrentRecirc;
        _calc.EstimatedNextRecirc = useNextEstimate ? uState.EstimatedNextRecirc : null;
    }

    internal void OnServerConnected(ServerInfo server, string? syncStatus = null)
    {
        _activeServer = server;
        _heartbeatTimestamp = server.HeartbeatTimestamp ?? DateTimeOffset.UtcNow;
        IsSynced = true;
        IsSyncError = false;
        HasSyncIssue = false;
        UpdateSyncVisuals();

        var uState = _calc.SelectedUnit == 1 ? server.Unit1 : server.Unit2;
        ApplyServerRecircContext(uState, _nextDemandSwitched);
        _initialDtl = uState?.DemandTimeLeft ?? 0.0;
        double? curDem = uState?.Demand;
        double? nextDem = uState?.NextDemand;

        ConnectionStatusText = "SYNCED";
        ConnectionStatusBrush = ThemeService.ResolveBrush("NeonGreen", "#39ff14");

        var now = DateTimeOffset.UtcNow;
        var hb = _heartbeatTimestamp ?? now;
        double elapsed = (now - hb).TotalSeconds;
        double liveDtl = Math.Max(0.0, _initialDtl - elapsed + _settings.DtlCalibrationOffset);

        if (liveDtl > 0.0)
        {
            _zeroSecRefetchDone = false;
        }

        int thresh = _settings.NextDemandThresholdSeconds;

        if (_nextDemandSwitched)
        {
            if (nextDem.HasValue && nextDem.Value != _lastSwitchedNextDemand)
            {
                _nextDemandSwitched = false;
                _logger.Info($"New upcoming demand detected ({nextDem.Value} MWe) - updating Next Demand display.");
            }
            else if (liveDtl > thresh)
            {
                _nextDemandSwitched = false;
            }
        }

        if (_demandChangedWaitingHeartbeat)
        {
            if (curDem.HasValue && (_pendingDemandValue == null || Math.Abs(curDem.Value - _pendingDemandValue.Value) < 1.0 || curDem.Value != _lastSyncedDemand))
            {
                _demandChangedWaitingHeartbeat = false;
                _nextDemandSwitched = false;
                _lastSyncedDemand = curDem.Value;
                double calcVal = Math.Max(0.0, Math.Round(curDem.Value));
                DemandInput = ((int)calcVal).ToString(CultureInfo.InvariantCulture);
                _demandChangedWaitingHeartbeat = false;
                _isManualDemandOverride = false;
                UpdateCalculationsFromDemand(calcVal);
            }
        }
        else
        {
            if (liveDtl >= thresh)
            {
                if (curDem.HasValue && curDem.Value != _lastSyncedDemand)
                {
                    _lastSyncedDemand = curDem.Value;
                    double calcVal = Math.Max(0.0, Math.Round(curDem.Value));
                    DemandInput = ((int)calcVal).ToString(CultureInfo.InvariantCulture);
                    _demandChangedWaitingHeartbeat = false;
                    _isManualDemandOverride = false;
                    UpdateCalculationsFromDemand(calcVal);
                }
            }
            else
            {
                if (!_nextDemandSwitched)
                {
                    _nextDemandSwitched = true;
                    _demandChangedWaitingHeartbeat = true;
                    if (nextDem.HasValue)
                    {
                        double calcVal = Math.Max(0.0, Math.Round(nextDem.Value));
                        _lastSwitchedNextDemand = nextDem.Value;
                        _pendingDemandValue = calcVal;
                        DemandInput = ((int)calcVal).ToString(CultureInfo.InvariantCulture);
                        UpdateCalculationsFromDemand(calcVal);
                    }
                }
            }
        }

        double? tHealth = server.Unit2?.TurbineHealth ?? server.Unit1?.TurbineHealth;
        _liveTurbineHealth = tHealth;
        _liveFwp1Speed = server.Unit2?.Fwp1Speed;
        _liveFwp2Speed = server.Unit2?.Fwp2Speed;
        if (tHealth.HasValue)
        {
            TurbineHealthValue = Math.Clamp(tHealth.Value, 0.0, 100.0);
            TurbineHealthText = $"Turbine Health: {tHealth.Value:F1}%";
            TurbineHealthBrush = tHealth.Value > _settings.TurbineHealthThreshold
                ? ThemeService.ResolveBrush("NeonGreen", "#39ff14")
                : ThemeService.ResolveBrush("NeonRed", "#ff003c");

            if (tHealth.Value > _settings.TurbineHealthThreshold)
            {
                _turbineAlertTriggered = false;
            }
            else if (_settings.EnableTurbineHealthAlert && !_turbineAlertTriggered)
            {
                _turbineAlertTriggered = true;
                string unitLabel = server.Unit2?.TurbineHealth != null ? "Unit 2" : "Unit 1";
                RequestShowMessage?.Invoke("TURBINE HEALTH WARNING",
                    $"{unitLabel} Turbine Health is LOW ({tHealth.Value:F1}%)!\nAlert Threshold: {_settings.TurbineHealthThreshold:F1}%.",
                    true);
            }
        }
        else
        {
            TurbineHealthValue = 100.0;
            TurbineHealthText = "Turbine Health: --%";
            TurbineHealthBrush = ThemeService.ResolveBrush("TextMuted", "#73839c");
        }

        UpdateTcrTurbineHealthReadouts();
        UpdateFwpReadouts();

        TickDtlCountdown();
        SetSyncStatus(syncStatus ?? "Server Synced Successfully", "#39ff14");
    }

    [RelayCommand]
    public void CalibrateDtl(object? parameter)
    {
        double seconds = 0.0;
        if (parameter is double d) seconds = d;
        else if (parameter is int i) seconds = i;
        else if (parameter is string s && double.TryParse(s, NumberStyles.Any, CultureInfo.InvariantCulture, out double parsed)) seconds = parsed;

        if (_activeServer == null) return;
        _settings.DtlCalibrationOffset += seconds;
        _settingsService.SaveSettings(_settings);
        TickDtlCountdown();
    }

    [RelayCommand]
    public void ApplyCustomCalib()
    {
        if (_activeServer == null) return;
        if (double.TryParse(CustomCalibInput.Trim(), NumberStyles.Any, CultureInfo.InvariantCulture, out double targetDtl))
        {
            double elapsed = (DateTimeOffset.UtcNow - (_heartbeatTimestamp ?? DateTimeOffset.UtcNow)).TotalSeconds;
            _settings.DtlCalibrationOffset = targetDtl - _initialDtl + elapsed;
            _settingsService.SaveSettings(_settings);
            CustomCalibInput = string.Empty;
            TickDtlCountdown();
        }
    }

    private void OnDtlTimerTick(object? sender, EventArgs e)
    {
        TickDtlCountdown();
        UpdateDiscordPresence();
        CheckAutoSyncOnJoin();
    }

    private string? _targetAutoSyncJobId;
    private string? _lastAutoSyncedJobId;
    private DateTime _lastAutoSyncAttemptTime = DateTime.MinValue;
    private bool _isAutoSyncInProgress;

    private void CheckAutoSyncOnJoin()
    {
        _ = CheckAutoSyncOnJoinAsync();
    }

    internal async Task CheckAutoSyncOnJoinAsync()
    {
        if (!AutoSyncOnJoin || !_processMonitor.IsRobloxRunning)
        {
            if (!_processMonitor.IsRobloxRunning)
            {
                _targetAutoSyncJobId = null;
                _lastAutoSyncedJobId = null;
            }
            return;
        }

        if (_processMonitor.CurrentPlaceId != RbwrPlaceId)
        {
            _targetAutoSyncJobId = null;
            _lastAutoSyncedJobId = null;
            return;
        }

        string? detectedJobId = _processMonitor.CurrentJobId;
        if (string.IsNullOrWhiteSpace(detectedJobId)) return;

        if (_activeServer != null && string.Equals(_activeServer.JobId, detectedJobId, StringComparison.OrdinalIgnoreCase))
        {
            _targetAutoSyncJobId = detectedJobId;
            _lastAutoSyncedJobId = detectedJobId;
            return;
        }

        if (_isAutoSyncInProgress) return;

        bool isNewJob = !string.Equals(detectedJobId, _targetAutoSyncJobId, StringComparison.OrdinalIgnoreCase);
        double secondsSinceLastAttempt = (DateTime.UtcNow - _lastAutoSyncAttemptTime).TotalSeconds;

        if (!isNewJob && secondsSinceLastAttempt < 3.0)
        {
            return;
        }

        _targetAutoSyncJobId = detectedJobId;
        _lastAutoSyncAttemptTime = DateTime.UtcNow;
        _isAutoSyncInProgress = true;

        try
        {
            _logger.Info($"[AutoSync] {(isNewJob ? "Detected" : "Retrying")} RBWR server join with Job ID: {detectedJobId}. Synchronizing overlay (overriding existing sync)...");

            CurrentJobId = detectedJobId;
            JobIdInput = detectedJobId;

            await ConnectServerAsync(detectedJobId, isUserInitiated: true);

            if (_activeServer != null && string.Equals(_activeServer.JobId, detectedJobId, StringComparison.OrdinalIgnoreCase))
            {
                _lastAutoSyncedJobId = detectedJobId;
                _logger.Info($"[AutoSync] Successfully synced and overridden to Job ID: {detectedJobId}");
            }
        }
        catch (Exception ex)
        {
            _logger.Warning($"[AutoSync] Error during auto-sync to {detectedJobId}: {ex.Message}");
        }
        finally
        {
            _isAutoSyncInProgress = false;
        }
    }

    private void UpdateDiscordPresence()
    {
        if (!EnableDiscordPresence) return;

        bool robloxRunning = _processMonitor.IsRobloxRunning;
        string overlayMode = IsCompact ? "Compact HUD" : "Detailed HUD";

        const string WithTablet = "RBWR Overlay + RBWR Tablet";
        bool tablet = IsTabletOpen;
        string hover = tablet ? $"{overlayMode} + Tablet" : overlayMode;

        if (!robloxRunning)
        {
            _discord.Update(new PresenceSnapshot
            {
                Details = tablet ? WithTablet : "RBWR Overlay",
                State = "Waiting for Roblox",
                SmallImageText = hover
            });
            return;
        }

        bool inRbwr = _processMonitor.CurrentPlaceId == RbwrPlaceId;
        if (!inRbwr)
        {
            _discord.Update(new PresenceSnapshot
            {
                Details = tablet ? WithTablet : "RBWR Overlay",
                State = "Roblox",
                SmallImageText = hover
            });
            return;
        }

        string unit = SelectedUnit switch { 1 => "Unit 1", 2 => "Unit 2", 3 => "Unit 2 TCR", _ => "Unit 2 FWP" };
        string prefix = _activeServer != null ? "Calculating" : "RBWR";
        string details = IsError ? $"{prefix} | {unit}" : $"{prefix} | {unit} | {MainStatusPowerText}";

        string state;
        if (_activeServer != null)
        {
            state = IsError ? "Synced with server" : $"Synced | {GeneratorLoadText}";
            var uState = SelectedUnit == 1 ? _activeServer.Unit1 : _activeServer.Unit2;
            if (uState?.NextDemand is double nd && nd >= 0)
                state = $"{state} | Next {nd:F0} MWe";
        }
        else
        {
            state = IsError ? "Operating the plant" : GeneratorLoadText;
        }

        if (tablet)
        {
            string compactState = _activeServer != null
                ? $"Synced | {unit} | {(IsError ? "no data" : MainStatusPowerText)} | {state.Replace("Synced | ", string.Empty)}"
                : $"{unit} | {state}";
            _discord.Update(new PresenceSnapshot
            {
                Details = WithTablet,
                State = compactState,
                SmallImageText = $"{hover}: {details} - {state}"
            });
            return;
        }

        _discord.Update(new PresenceSnapshot
        {
            Details = details,
            State = state,
            SmallImageText = overlayMode
        });
    }

    [RelayCommand]
    public void ToggleDiscordPresence()
    {
        EnableDiscordPresence = !EnableDiscordPresence;
        _settings.EnableDiscordPresence = EnableDiscordPresence;
        _discord.SetEnabled(EnableDiscordPresence);
        UpdateSettingsVisuals();
        _settingsService.SaveSettings(_settings);
        if (EnableDiscordPresence) UpdateDiscordPresence();
    }

    [RelayCommand]
    public void ToggleAutoSyncOnJoin()
    {
        AutoSyncOnJoin = !AutoSyncOnJoin;
        _settings.AutoSyncOnJoin = AutoSyncOnJoin;
        UpdateSettingsVisuals();
        _settingsService.SaveSettings(_settings);
        if (AutoSyncOnJoin)
        {
            _targetAutoSyncJobId = null;
            _lastAutoSyncedJobId = null;
            CheckAutoSyncOnJoin();
        }
    }

    internal void TickDtlCountdown()
    {
        if (_activeServer == null)
        {
            HeartbeatAgeText = "No Server Connected";
            UpdateSyncVisuals();
            return;
        }

        var now = DateTimeOffset.UtcNow;
        var hb = _heartbeatTimestamp ?? now;
        double elapsed = (now - hb).TotalSeconds;

        HeartbeatAgeText = elapsed < 60 ? $"Updated {elapsed:F0}s ago" : $"Updated {(elapsed / 60):F1}m ago";

        double liveDtl = Math.Max(0.0, _initialDtl - elapsed + _settings.DtlCalibrationOffset);
        DemandTimeLeftSeconds = liveDtl;
        DtlCountdownText = $"{Math.Round(liveDtl):F0}s";
        DtlProgressPercent = Math.Clamp((liveDtl / 120.0) * 100.0, 0.0, 100.0);

        if (liveDtl > 0.0)
        {
            _zeroSecRefetchDone = false;
        }

        var uState = _calc.SelectedUnit == 1 ? _activeServer.Unit1 : _activeServer.Unit2;
        double? nextDem = uState?.NextDemand;

        string formatDemand(double? dem, bool compact)
        {
            if (!dem.HasValue) return compact ? "--" : "--- MWe";
            double v = dem.Value;
            if (v == -5) return "Fire Drill";
            if (v == -4) return "Evac";
            if (v == -3) return "RST";
            if (v == -2) return "LOOP";
            if (v == -1) return "Maint";
            return compact ? $"{v:F0}" : $"{v:F0} MWe";
        }

        ServerDtlText = formatDemand(nextDem, false);
        CompactServerDtlText = formatDemand(nextDem, true);
        UpdateCompactCounterDisplay(liveDtl, nextDem);

        if (_triggeredDemandNotifications.Count > 0)
        {
            if (nextDem.HasValue && _lastNotifiedNextDemand.HasValue && nextDem.Value != _lastNotifiedNextDemand.Value)
            {
                _triggeredDemandNotifications.Clear();
            }
            else
            {
                _triggeredDemandNotifications.RemoveWhere(t => liveDtl > t + 2.0);
            }
        }

        if (_settings.EnableDemandChangeNotification && DemandNotifyTriggerTimes.Count > 0 && liveDtl > 0.0 && nextDem.HasValue)
        {
            List<int>? newlyCrossed = null;
            foreach (int triggerSec in DemandNotifyTriggerTimes)
            {
                double windowFloor = Math.Max(0.0, triggerSec - 10.0);
                if (triggerSec > 0 && liveDtl <= triggerSec && liveDtl > windowFloor && !_triggeredDemandNotifications.Contains(triggerSec))
                {
                    newlyCrossed ??= new List<int>();
                    newlyCrossed.Add(triggerSec);
                }
            }

            if (newlyCrossed is { Count: > 0 })
            {
                foreach (int t in newlyCrossed)
                    _triggeredDemandNotifications.Add(t);
                _lastNotifiedNextDemand = nextDem.Value;

                int secsLeft = Math.Max(1, (int)Math.Ceiling(liveDtl));
                string timeFormatted = $"{secsLeft / 60:D2}:{secsLeft % 60:D2}";
                string unitLabel = _calc.SelectedUnit == 1 ? "Unit 1" : "Unit 2";
                string nextLabel = formatDemand(nextDem, false);
                string curLabel = formatDemand(uState?.Demand, false);

                PlayNotificationChime();

                RequestShowMessage?.Invoke(
                    "UPCOMING DEMAND CHANGE",
                    $"{unitLabel} demand changes to {nextLabel} in {timeFormatted} ({secsLeft}s).\nCurrent Demand: {curLabel}.",
                    false);
            }
        }

        int thresh = _settings.NextDemandThresholdSeconds;

        if (_nextDemandSwitched)
        {
            if (nextDem.HasValue && nextDem.Value != _lastSwitchedNextDemand)
            {
                _nextDemandSwitched = false;
            }
            else if (liveDtl > thresh)
            {
                _nextDemandSwitched = false;
            }
        }

        if (liveDtl <= thresh && !_nextDemandSwitched)
        {
            _nextDemandSwitched = true;
            _demandChangedWaitingHeartbeat = true;
            if (nextDem.HasValue)
            {
                double calcVal = Math.Max(0.0, Math.Round(nextDem.Value));
                _lastSwitchedNextDemand = nextDem.Value;
                _pendingDemandValue = calcVal;
                DemandInput = ((int)calcVal).ToString(CultureInfo.InvariantCulture);
                UpdateCalculationsFromDemand(calcVal);
            }
            _ = ConnectServerAsync(CurrentJobId);
        }

        if (liveDtl <= 0.0 && !_zeroSecRefetchDone)
        {
            _zeroSecRefetchDone = true;
            _demandChangedWaitingHeartbeat = true;
            if (nextDem.HasValue)
            {
                double calcVal = Math.Max(0.0, Math.Round(nextDem.Value));
                _lastSwitchedNextDemand = nextDem.Value;
                _pendingDemandValue = calcVal;
                DemandInput = ((int)calcVal).ToString(CultureInfo.InvariantCulture);
                UpdateCalculationsFromDemand(calcVal);
            }
            _ = ConnectServerAsync(CurrentJobId);
        }

        if (_nextDemandSwitched && (DateTime.UtcNow - _lastServerPollTime).TotalSeconds >= 10.0)
        {
            _lastServerPollTime = DateTime.UtcNow;
            _ = ConnectServerAsync(CurrentJobId);
        }
    }

    private string _lastSyncStatusHex = "#39ff14";

    private void SetSyncStatus(string msg, string hexColor)
    {
        SyncStatusMessage = msg;
        _lastSyncStatusHex = hexColor;
        SyncStatusBrush = ThemeService.ResolveBrushForHex(hexColor);
    }


    partial void OnOverlayOpacityChanged(double value)
    {
        _settings.Opacity = Math.Clamp(value, 0.20, 1.00);
        _settingsService.SaveSettings(_settings);
    }

    [RelayCommand]
    public void ToggleRobloxTopmost()
    {
        TopmostOnRoblox = !TopmostOnRoblox;
        _settings.TopmostOnRoblox = TopmostOnRoblox;
        UpdateSettingsVisuals();
        _settingsService.SaveSettings(_settings);
    }

    [RelayCommand]
    public void ToggleTooltips()
    {
        ShowTooltips = !ShowTooltips;
        _settings.ShowTooltips = ShowTooltips;
        TooltipCatalog.SetEnabled(ShowTooltips);
        UpdateUnitVisuals();
        UpdateSettingsVisuals();
        UpdateSyncVisuals();
        if (_activeServer != null)
        {
            var now = DateTimeOffset.UtcNow;
            var hb = _heartbeatTimestamp ?? now;
            double elapsed = (now - hb).TotalSeconds;
            double liveDtl = Math.Max(0.0, _initialDtl - elapsed + _settings.DtlCalibrationOffset);
            var uState = _calc.SelectedUnit == 1 ? _activeServer.Unit1 : _activeServer.Unit2;
            UpdateCompactCounterDisplay(liveDtl, uState?.NextDemand);
        }
        _settingsService.SaveSettings(_settings);
    }

    [RelayCommand]
    public void ToggleTurbineAlertSetting()
    {
        EnableTurbineHealthAlert = !EnableTurbineHealthAlert;
        _settings.EnableTurbineHealthAlert = EnableTurbineHealthAlert;
        UpdateSettingsVisuals();
        _settingsService.SaveSettings(_settings);
    }

    [RelayCommand]
    public void ToggleDemandNotifySetting()
    {
        EnableDemandChangeNotification = !EnableDemandChangeNotification;
        _settings.EnableDemandChangeNotification = EnableDemandChangeNotification;
        if (!EnableDemandChangeNotification)
            _triggeredDemandNotifications.Clear();
        UpdateSettingsVisuals();
        _settingsService.SaveSettings(_settings);
    }

    [RelayCommand]
    public void AddDemandNotifyTime()
    {
        if (!int.TryParse(DemandNotifyNewTimeInput?.Trim(), out int sec))
            return;
        sec = Math.Clamp(sec, 1, 3600);
        if (!DemandNotifyTriggerTimes.Contains(sec))
        {
            _settings.DemandChangeNotificationTimes ??= new List<int>();
            if (!_settings.DemandChangeNotificationTimes.Contains(sec))
                _settings.DemandChangeNotificationTimes.Add(sec);
            SyncDemandNotifyTriggerTimesFromSettings();
            _settingsService.SaveSettings(_settings);
        }
        DemandNotifyNewTimeInput = string.Empty;
    }

    [RelayCommand]
    public void RemoveDemandNotifyTime(int sec)
    {
        _settings.DemandChangeNotificationTimes?.Remove(sec);
        _triggeredDemandNotifications.Remove(sec);
        SyncDemandNotifyTriggerTimesFromSettings();
        _settingsService.SaveSettings(_settings);
    }

    private void SyncDemandNotifyTriggerTimesFromSettings()
    {
        var normalized = (_settings.DemandChangeNotificationTimes ?? new List<int>())
            .Where(t => t >= 1 && t <= 3600)
            .Distinct()
            .OrderByDescending(t => t)
            .ToList();
        _settings.DemandChangeNotificationTimes = normalized;

        DemandNotifyTriggerTimes.Clear();
        foreach (int t in normalized)
            DemandNotifyTriggerTimes.Add(t);
        OnPropertyChanged(nameof(HasDemandNotifyTriggerTimes));
    }

    partial void OnDemandThresholdSecondsInputChanged(string value)
    {
        if (int.TryParse(value, out int thresh))
        {
            _settings.NextDemandThresholdSeconds = Math.Max(0, thresh);
            _settingsService.SaveSettings(_settings);
        }
    }

    partial void OnTurbineHealthThresholdInputChanged(string value)
    {
        if (double.TryParse(value, NumberStyles.Any, CultureInfo.InvariantCulture, out double thresh))
        {
            _settings.TurbineHealthThreshold = Math.Clamp(thresh, 0.0, 100.0);
            _settingsService.SaveSettings(_settings);
            if (_liveTurbineHealth.HasValue)
            {
                TurbineHealthBrush = _liveTurbineHealth.Value > _settings.TurbineHealthThreshold
                    ? ThemeService.ResolveBrush("NeonGreen", "#39ff14")
                    : ThemeService.ResolveBrush("NeonRed", "#ff003c");
                UpdateTcrTurbineHealthReadouts();
            }
        }
    }

    partial void OnRecircOverrideInputChanged(string value)
    {
        if (string.IsNullOrWhiteSpace(value))
        {
            _calc.RecircOverride = null;
        }
        else if (double.TryParse(value, NumberStyles.Any, CultureInfo.InvariantCulture, out double v))
        {
            _calc.RecircOverride = Math.Clamp(v, 0.0, 100.0);
        }

        UpdateRecircIndicator();
        if (double.TryParse(DemandInput, NumberStyles.Any, CultureInfo.InvariantCulture, out double dVal))
        {
            UpdateCalculationsFromDemand(dVal);
        }
    }

    [RelayCommand]
    public void OpenLog()
    {
        try
        {
            string path = _logger.GetLogFilePath();
            if (File.Exists(path))
            {
                Process.Start(new ProcessStartInfo(path) { UseShellExecute = true });
            }
        }
        catch (Exception ex)
        {
            _logger.Error("Failed to open log file", ex);
        }
    }

    [RelayCommand]
    public void OpenTicketsPage()
    {
        OpenBrowser("https://rbwr.hotment.dev/tickets");
    }

    [RelayCommand]
    public void OpenDiscordServer()
    {
        OpenBrowser("https://rbwr.hotment.dev/discord");
    }

    private static void OpenBrowser(string url)
    {
        try
        {
            if (RuntimeInformation.IsOSPlatform(OSPlatform.Windows))
            {
                Process.Start(new ProcessStartInfo(url) { UseShellExecute = true });
            }
            else if (RuntimeInformation.IsOSPlatform(OSPlatform.Linux))
            {
                Process.Start("xdg-open", url);
            }
            else if (RuntimeInformation.IsOSPlatform(OSPlatform.OSX))
            {
                Process.Start("open", url);
            }
            else
            {
                Process.Start(new ProcessStartInfo(url) { UseShellExecute = true });
            }
        }
        catch
        {
            try
            {
                Process.Start(new ProcessStartInfo(url) { UseShellExecute = true });
            }
            catch { }
        }
    }

    [RelayCommand]
    public async Task SubmitFeedbackAsync()
    {
        if (IsSubmittingFeedback) return;

        if (string.IsNullOrWhiteSpace(FeedbackContent))
        {
            FeedbackStatusMessage = "Error: Suggestion text cannot be empty.";
            FeedbackStatusBrush = ThemeService.ResolveBrush("NeonRed", "#ff003c");
            return;
        }

        IsSubmittingFeedback = true;
        FeedbackStatusMessage = "Transmitting to RBWR server...";
        FeedbackStatusBrush = ThemeService.ResolveBrush("NeonCyan", "#00f0ff");

        bool success = await _apiClient.SubmitSuggestionAsync(FeedbackAuthor, FeedbackContent, FeedbackIsAnonymous);
        IsSubmittingFeedback = false;

        if (success)
        {
            FeedbackStatusMessage = "Feedback submitted successfully!";
            FeedbackStatusBrush = ThemeService.ResolveBrush("NeonGreen", "#39ff14");
            FeedbackContent = string.Empty;
        }
        else
        {
            FeedbackStatusMessage = "Error: Failed to reach feedback server.";
            FeedbackStatusBrush = ThemeService.ResolveBrush("NeonRed", "#ff003c");
        }
    }


    [RelayCommand]
    public async Task CheckUpdatesAsync() => await RunUpdateCheckAsync(isManual: true);

    public async Task RunUpdateCheckAsync(bool isManual = false)
    {
        if (!isManual)
        {
            await Task.Delay(1500);
        }

        UpdateStatusText = "Checking for latest release...";
        var info = await _apiClient.CheckForUpdatesAsync(AppVersion, isManual ? string.Empty : _settings.SkippedVersion);
        if (info.IsAvailable)
        {
            IsUpdateAvailable = true;
            LatestVersionText = $"Version {info.Version} is available!";
            ReleaseNotesText = info.ReleaseNotes;
            DownloadUrl = info.DownloadUrl;
            DownloadFileName = info.FileName;
#if NIX
            UpdateStatusText = "Auto update isn't available on the Nix build";
#else
            UpdateStatusText = "Update ready to install.";
#endif

            RequestShowUpdate?.Invoke(info);
        }
        else
        {
#if NIX
            var buildType = " Nix build";
#else
            var buildType = "";
#endif
            IsUpdateAvailable = false;
            UpdateStatusText = $"Application is up to date (v{AppVersion}{buildType}).";
            if (isManual)
            {
                RequestShowMessage?.Invoke("SYSTEM UPDATE", $"Application is up to date (v{AppVersion}{buildType}).", false);
            }
        }
    }

    public void SkipVersion(string version)
    {
        _settings.SkippedVersion = version;
        _settingsService.SaveSettings(_settings);
        IsUpdateAvailable = false;
        UpdateStatusText = $"Version {version} skipped.";
        _logger.Info($"Update check: Version {version} skipped by user and saved to settings.");
    }

    [RelayCommand]
    public async Task UpdateNowAsync()
    {
#if NIX
        UpdateStatusText = "Auto update isn't available on the Nix build";
#else
        if (string.IsNullOrEmpty(DownloadUrl)) return;

        UpdateStatusText = "Downloading update package...";
        try
        {
            var target = SelfUpdateHelper.ResolveUpdateTarget(DownloadFileName, LatestVersionText);

            await _apiClient.DownloadUpdateAsync(DownloadUrl, target.TempDownloadPath);

            UpdateStatusText = target.IsArchiveBundle && OperatingSystem.IsLinux()
                ? $"Downloaded to {Path.GetDirectoryName(target.TargetPath)}. Opening folder..."
                : "Restarting into updated version...";
            await Task.Delay(1000);

            SelfUpdateHelper.InstallAndLaunch(target);

            if (!(target.IsArchiveBundle && OperatingSystem.IsLinux()))
            {
                Environment.Exit(0);
            }
        }
        catch (Exception ex)
        {
            _logger.Error("Self-update failed", ex);
            UpdateStatusText = $"Update failed: {ex.Message}";
        }
#endif
    }


    private void OnRobloxActiveChanged(object? sender, bool isRoblox)
    {
        if (TopmostOnRoblox)
        {
            IsTopmost = isRoblox;
            UpdatePinSymbol();
        }
    }

    private void UpdatePinSymbol()
    {
        PinSymbol = IsTopmost ? "UNPIN" : "PIN";
    }

    private void UpdateSyncVisuals()
    {
        var gold = ThemeService.ResolveBrush("NeonGold", "#ffaa00");
        var red = ThemeService.ResolveBrush("NeonRed", "#ff003c");
        var muted = ThemeService.ResolveBrush("TextMuted", "#73839c");

        if (_activeServer == null)
        {
            HasSyncIssue = true;
            if (ConnectionStatusText == "RETRYING")
            {
                CompactErrorIndicatorBrush = gold;
                CompactCounterBrush = gold;
                ServerDtlBrush = gold;
                ServerDtlText = "RETRY";
                CompactServerDtlText = "RETRY";
                CompactCounterTooltip = string.IsNullOrWhiteSpace(SyncStatusMessage)
                    ? "Connection lost. Retrying server connection..."
                    : SyncStatusMessage;
                CompactCounterTooltipItem = TooltipCatalog.Get("CompactCounterRetrying");
                CompactDisplayCounterText = "...";
            }
            else if (IsSyncError)
            {
                CompactErrorIndicatorBrush = red;
                CompactCounterBrush = red;
                ServerDtlBrush = red;
                ServerDtlText = "ERR";
                CompactServerDtlText = "ERR";
                CompactCounterTooltip = string.IsNullOrWhiteSpace(SyncStatusMessage)
                    ? "Sync Error. Click to toggle target/countdown or check Server Sync tab."
                    : $"Sync Error: {SyncStatusMessage}. Click to toggle target/countdown or check Server Sync tab.";
                CompactCounterTooltipItem = TooltipCatalog.Get("CompactCounterError");
                CompactDisplayCounterText = ShowNextDemandInCompact ? "-- MW" : "--s";
            }
            else
            {
                CompactErrorIndicatorBrush = gold;
                CompactCounterBrush = muted;
                ServerDtlBrush = muted;
                ServerDtlText = "---";
                CompactServerDtlText = "--";
                CompactCounterTooltip = ShowNextDemandInCompact
                    ? "Next Demand target (Not Synced). Click to switch to countdown or open Server Sync tab."
                    : "Demand Time Left countdown (Not Synced). Click to switch to Next Demand or open Server Sync tab.";
                CompactCounterTooltipItem = TooltipCatalog.Get("CompactCounterUnsynced");
                CompactDisplayCounterText = ShowNextDemandInCompact ? "-- MW" : "--s";
            }
        }
        else
        {
            HasSyncIssue = false;
            CompactErrorIndicatorBrush = gold;
            CompactCounterBrush = gold;
            ServerDtlBrush = gold;
        }
    }

    private void UpdateCompactCounterDisplay(double liveDtl, double? nextDem)
    {
        if (_activeServer == null)
        {
            UpdateSyncVisuals();
            return;
        }

        HasSyncIssue = false;
        var gold = ThemeService.ResolveBrush("NeonGold", "#ffaa00");
        CompactCounterBrush = gold;
        ServerDtlBrush = gold;

        if (ShowNextDemandInCompact)
        {
            string formattedNext = nextDem.HasValue
                ? (nextDem.Value switch
                {
                    -5 => "Fire Drill",
                    -4 => "Evac",
                    -3 => "RST",
                    -2 => "LOOP",
                    -1 => "Maint",
                    _ => $"{nextDem.Value:F0} MW"
                })
                : "-- MW";

            CompactDisplayCounterText = formattedNext;
            CompactCounterTooltip = "Next Demand Target. Click to switch to Demand Time Left (DTL) countdown.";
            CompactCounterTooltipItem = TooltipCatalog.Get("CompactCounterNextDemand");
        }
        else
        {
            CompactDisplayCounterText = $"{Math.Round(liveDtl):F0}s";
            CompactCounterTooltip = "Demand Time Left countdown. Click to switch to Next Demand target.";
            CompactCounterTooltipItem = TooltipCatalog.Get("CompactCounterCountdown");
        }
    }

    [RelayCommand]
    public void ToggleCompactCounter()
    {
        ShowNextDemandInCompact = !ShowNextDemandInCompact;

        if (_activeServer != null)
        {
            var now = DateTimeOffset.UtcNow;
            var hb = _heartbeatTimestamp ?? now;
            double elapsed = (now - hb).TotalSeconds;
            double liveDtl = Math.Max(0.0, _initialDtl - elapsed + _settings.DtlCalibrationOffset);
            var uState = _calc.SelectedUnit == 1 ? _activeServer.Unit1 : _activeServer.Unit2;
            UpdateCompactCounterDisplay(liveDtl, uState?.NextDemand);
        }
        else
        {
            UpdateSyncVisuals();
        }
    }

    private void UpdateUnitVisuals()
    {
        IsUnit1Active = SelectedUnit == 1;
        IsUnit2Active = SelectedUnit == 2;
        IsTcrActive = SelectedUnit == 3;
        IsFwpActive = SelectedUnit == 4;
        UnitSuffix = SelectedUnit == 1 ? "APRM" : "RTP";

        bool isTcr = SelectedUnit == 3;
        bool isFwp = SelectedUnit == 4;
        MainBannerTooltip = TooltipCatalog.Get(isFwp ? "MainBannerFwp" : isTcr ? "MainBannerTcr" : "MainBannerReactor");
        DetailedLoadTooltip = TooltipCatalog.Get("DetailedLoadReactor");
        DetailedFlowTooltip = TooltipCatalog.Get(isTcr ? "DetailedFlowTcr" : "DetailedFlowReactor");
        DetailedValveLeftTooltip = TooltipCatalog.Get(isTcr ? "DetailedBottomTcr" : "DeaeratorInletValve");
        DetailedBottomRightTooltip = TooltipCatalog.Get("DetailedBottomReactor");
        CompactPrimaryTooltip = TooltipCatalog.Get(isFwp ? "CompactPrimaryFwp" : isTcr ? "CompactPrimaryTcr" : "CompactPrimaryReactor");
        CompactSecondaryTooltip = TooltipCatalog.Get(isFwp ? "CompactSecondaryFwp" : isTcr ? "CompactSecondaryTcr" : "CompactSecondaryReactor");
        UpdateTcrTurbineHealthReadouts();
        UpdateFwpReadouts();
    }

    private void UpdateFwpReadouts()
    {
        var muted = ThemeService.ResolveBrush("TextMuted", "#73839c");
        var gold = ThemeService.ResolveBrush("NeonGold", "#ffaa00");
        var red = ThemeService.ResolveBrush("NeonRed", "#ff003c");
        var cyan = ThemeService.ResolveBrush("NeonCyan", "#00f0ff");

        bool useLiveDirect = _activeServer != null && !_nextDemandSwitched && !_isManualDemandOverride;
        var (p1, p2, usedLive) = Calculator.ResolveFwpSplit(
            _lastCalculatedFlow,
            _fwpSplitMode,
            _liveFwp1Speed,
            _liveFwp2Speed,
            useLiveDirect,
            _settings.ManualFwp1Speed,
            _settings.ManualFwp2Speed,
            IsFwp1ManualAuto,
            IsFwp2ManualAuto);

        double ocv1 = _calc.CalcOcv(p1);
        double mcv1 = _calc.CalcMcv(p1);
        double ocv2 = _calc.CalcOcv(p2);
        double mcv2 = _calc.CalcMcv(p2);

        bool p1Running = p1 > 0.1;
        bool p2Running = p2 > 0.1;

        FwpSourceBadgeText = _fwpSplitMode == FwpSplitMode.Manual
            ? ((IsFwp1ManualAuto || IsFwp2ManualAuto) ? "MAN+AUTO" : "MANUAL")
            : (usedLive ? "LIVE" : "CALC");

        Fwp1SpeedText = p1Running ? $"{p1:F1}%" : "OFF";
        Fwp2SpeedText = p2Running ? $"{p2:F1}%" : "OFF";
        Fwp1FlowText = p1Running ? $"{p1 * 10.0:F0} kg/s" : "OFF";
        Fwp2FlowText = p2Running ? $"{p2 * 10.0:F0} kg/s" : "OFF";

        Fwp1OcvText = p1Running ? $"{ocv1:F1}%" : "OFF";
        Fwp1OcvPercent = p1Running ? ocv1 : 0.0;
        Fwp1McvText = p1Running ? $"{mcv1:F1}%" : "OFF";
        Fwp1McvPercent = p1Running ? mcv1 : 0.0;

        Fwp2OcvText = p2Running ? $"{ocv2:F1}%" : "OFF";
        Fwp2OcvPercent = p2Running ? ocv2 : 0.0;
        Fwp2McvText = p2Running ? $"{mcv2:F1}%" : "OFF";
        Fwp2McvPercent = p2Running ? mcv2 : 0.0;

        if (_calc.SelectedUnit != 4 || IsError)
        {
            return;
        }

        double totalSpeed = p1 + p2;
        double displayFlow = _fwpSplitMode == FwpSplitMode.Manual || usedLive
            ? totalSpeed * 10.0
            : _lastCalculatedFlow;

        MainStatusPowerText = $"{displayFlow:F0} kg/s ({totalSpeed:F0}%)";
        PowerBarMaximum = 200.0;
        PowerBarValue = Math.Clamp(totalSpeed, 0.0, 200.0);

        if (totalSpeed > 195.0)
        {
            IsOverpowerRisk = true;
            MainStatusSubText = "FWP CAPACITY NEAR MAX (>195%)";
            MainPowerBrush = red;
            PowerBarBrush = red;
        }
        else if (totalSpeed >= 170.0)
        {
            IsOverpowerRisk = false;
            MainStatusSubText = "HIGH FWP BAY LOAD";
            MainPowerBrush = gold;
            PowerBarBrush = gold;
        }
        else
        {
            IsOverpowerRisk = false;
            string modeLabel = _fwpSplitMode switch
            {
                FwpSplitMode.Equal => "EQUAL 50/50",
                FwpSplitMode.LeadLag => "LEAD-LAG",
                FwpSplitMode.Config => string.Empty,
                FwpSplitMode.Manual => IsFwp2ManualAuto
                    ? "MANUAL (FWP 2 AUTO)"
                    : IsFwp1ManualAuto
                        ? "MANUAL (FWP 1 AUTO)"
                        : "MANUAL SPLIT",
                _ => usedLive ? "LIVE SYNC" : "AUTO SPLIT"
            };
            MainStatusSubText = string.IsNullOrEmpty(modeLabel)
                ? "FWP BAY COOLING"
                : $"FWP BAY COOLING • {modeLabel}";
            MainPowerBrush = cyan;
            PowerBarBrush = cyan;
        }

        DetailedBottomRightText = $"RTP: {_lastCalculatedThermal:F1}% | Flow: {_lastCalculatedFlow:F0} kg/s";
        DetailedBottomRightBrush = muted;

        CompactRtpText = p1Running ? $"P1 O{Math.Round(ocv1):F0} M{Math.Round(mcv1):F0}" : "P1 OFF";
        CompactPrimaryBrush = p1Running ? cyan : muted;
        CompactFlowText = p1Running ? $"{p1:F0}% [{p1 * 10.0:F0}]" : "--";
        CompactFlowBrush = muted;

        CompactLoadText = p2Running ? $"P2 O{Math.Round(ocv2):F0} M{Math.Round(mcv2):F0}" : "P2 OFF";
        CompactLoadBrush = p2Running ? cyan : muted;
        CompactSubLoadText = p2Running ? $"{p2:F0}% [{p2 * 10.0:F0}]" : "--";
        CompactSubLoadBrush = muted;

        string splitName = _fwpSplitMode == FwpSplitMode.Manual
            ? (IsFwp2ManualAuto ? "MANUAL (FWP 2 AUTO)" : IsFwp1ManualAuto ? "MANUAL (FWP 1 AUTO)" : "MANUAL")
            : _fwpSplitMode == FwpSplitMode.Config
                ? "AUTO"
                : _fwpSplitMode.ToString().ToUpperInvariant();
        CompactPrimaryTooltip = TooltipCatalog.Custom(
            "FWP 1 — OCV & MCV",
            p1Running
                ? $"Speed: {p1:F1}% ({p1 * 10.0:F0} kg/s) | OCV: {ocv1:F1}% | MCV: {mcv1:F1}% | Mode: {splitName}"
                : $"Pump OFF (0%) | Mode: {splitName}");
        CompactSecondaryTooltip = TooltipCatalog.Custom(
            "FWP 2 — OCV & MCV",
            p2Running
                ? $"Speed: {p2:F1}% ({p2 * 10.0:F0} kg/s) | OCV: {ocv2:F1}% | MCV: {mcv2:F1}% | Mode: {splitName}"
                : $"Pump OFF (0%) | Mode: {splitName}");
    }

    private void UpdateTcrTurbineHealthReadouts()
    {
        var muted = ThemeService.ResolveBrush("TextMuted", "#73839c");
        var green = ThemeService.ResolveBrush("NeonGreen", "#39ff14");
        DetailedBottomRightBrush = muted;

        if (_calc.SelectedUnit == 3)
        {
            DetailedValveLeftLabelText = "TURBINE HEALTH";
            if (_liveTurbineHealth.HasValue)
            {
                double clamped = Math.Clamp(_liveTurbineHealth.Value, 0.0, 100.0);
                CompactSubLoadText = $"Turb {_liveTurbineHealth.Value:F1}%";
                CompactSubLoadBrush = TurbineHealthBrush;
                DetailedValveLeftValueText = $"{_liveTurbineHealth.Value:F1}%";
                DetailedValveLeftPercent = clamped;
                DetailedValveLeftBrush = TurbineHealthBrush;
            }
            else
            {
                CompactSubLoadText = "Turb --%";
                CompactSubLoadBrush = muted;
                DetailedValveLeftValueText = "--%";
                DetailedValveLeftPercent = 0.0;
                DetailedValveLeftBrush = muted;
            }
        }
        else
        {
            CompactSubLoadBrush = muted;
            DetailedValveLeftLabelText = "DEAERATOR INLET VALVE";
            DetailedValveLeftValueText = DeaeratorInletValveText;
            DetailedValveLeftPercent = DeaeratorInletValvePercent;
            DetailedValveLeftBrush = green;
        }
    }

    private void UpdateSettingsVisuals()
    {
        var green = ThemeService.ResolveBrush("NeonGreen", "#39ff14");
        var red = ThemeService.ResolveBrush("NeonRed", "#ff003c");

        TopmostStatusText = TopmostOnRoblox ? "ENABLED" : "DISABLED";
        TopmostStatusBrush = TopmostOnRoblox ? green : red;

        TurbineAlertStatusText = EnableTurbineHealthAlert ? "ENABLED" : "DISABLED";
        TurbineAlertStatusBrush = EnableTurbineHealthAlert ? green : red;

        DemandNotifyStatusText = EnableDemandChangeNotification ? "ENABLED" : "DISABLED";
        DemandNotifyStatusBrush = EnableDemandChangeNotification ? green : red;

        DiscordPresenceStatusText = EnableDiscordPresence ? "ENABLED" : "DISABLED";
        DiscordPresenceStatusBrush = EnableDiscordPresence ? green : red;

        AutoSyncOnJoinStatusText = AutoSyncOnJoin ? "ENABLED" : "DISABLED";
        AutoSyncOnJoinStatusBrush = AutoSyncOnJoin ? green : red;

        TooltipsStatusText = ShowTooltips ? "ENABLED" : "DISABLED";
        TooltipsStatusBrush = ShowTooltips ? green : red;
    }

    private void InitializeThemes()
    {
        RefreshThemeList(_settings.SelectedThemeId);
        if (!string.IsNullOrWhiteSpace(_settings.SelectedThemeId)
            && !string.Equals(_settings.SelectedThemeId, ThemeService.DefaultThemeId, StringComparison.OrdinalIgnoreCase))
        {
            var result = _themeService.ApplyTheme(_settings.SelectedThemeId);
            if (!result.Success)
            {
                bool tooNew = result.ErrorMessage?.Contains("needs overlay v", StringComparison.Ordinal) == true;
                SetThemeStatus(tooNew
                        ? $"{result.ErrorMessage} Using the default theme for now."
                        : $"Saved theme '{_settings.SelectedThemeId}' failed: {result.ErrorMessage}",
                    isError: !tooNew, isWarning: tooNew);
                _themeService.ApplyTheme(ThemeService.DefaultThemeId);
                _settings.SelectedThemeId = ThemeService.DefaultThemeId;
                _settingsService.SaveSettings(_settings);
                RefreshThemeList(ThemeService.DefaultThemeId);
            }
            else
            {
                RefreshThemeDynamicBrushes();
            }
        }
    }

    private void RefreshThemeList(string? targetThemeId)
    {
        _isInitializingThemes = true;
        try
        {
            IReadOnlyList<InstalledThemeInfo> themes;
            try
            {
                themes = _themeService.DiscoverThemes();
            }
            catch (Exception ex)
            {
                _logger.Warning($"Theme discovery failed; keeping built-in default: {ex.Message}");
                themes = Array.Empty<InstalledThemeInfo>();
            }

            AvailableThemes.Clear();
            bool hasDefault = themes.Any(t => string.Equals(t.Id, ThemeService.DefaultThemeId, StringComparison.OrdinalIgnoreCase));
            if (!hasDefault)
            {
                AvailableThemes.Add(ThemeService.CreateDefaultThemeInfo());
            }
            foreach (var t in themes)
            {
                AvailableThemes.Add(t);
            }

            SelectedThemeItem = AvailableThemes.FirstOrDefault(
                t => string.Equals(t.Id, targetThemeId, StringComparison.OrdinalIgnoreCase))
                ?? AvailableThemes.FirstOrDefault(t => string.Equals(t.Id, ThemeService.DefaultThemeId, StringComparison.OrdinalIgnoreCase))
                ?? AvailableThemes.FirstOrDefault();
        }
        finally
        {
            _isInitializingThemes = false;
        }
    }

    partial void OnSelectedThemeItemChanged(InstalledThemeInfo? value)
    {
        if (_isInitializingThemes) return;
        if (value == null)
        {
            var fallback = AvailableThemes.FirstOrDefault(t => string.Equals(t.Id, _themeService.ActiveThemeId, StringComparison.OrdinalIgnoreCase))
                ?? AvailableThemes.FirstOrDefault(t => string.Equals(t.Id, ThemeService.DefaultThemeId, StringComparison.OrdinalIgnoreCase))
                ?? AvailableThemes.FirstOrDefault();
            if (fallback != null)
            {
                _isInitializingThemes = true;
                try { SelectedThemeItem = fallback; }
                finally { _isInitializingThemes = false; }
            }
            return;
        }
        ApplyThemeAndSave(value.Id);
    }

    public ThemeApplyResult ApplyThemeAndSave(string themeId)
    {
        var result = _themeService.ApplyTheme(themeId);
        if (result.Success)
        {
            _settings.SelectedThemeId = result.ThemeId;
            _settingsService.SaveSettings(_settings);
            RefreshThemeDynamicBrushes();

            var activeInfo = AvailableThemes.FirstOrDefault(
                t => string.Equals(t.Id, result.ThemeId, StringComparison.OrdinalIgnoreCase));
            string displayName = result.ThemeId == ThemeService.DefaultThemeId
                ? "Cyberpunk (Built-in)"
                : (activeInfo?.Name ?? SelectedThemeItem?.Name ?? result.ThemeId);

            if (!ThemeService.IsCompatibleWithAppVersion(activeInfo?.Manifest?.MinAppVersion, AppVersion))
            {
                SetThemeStatus(
                    $"Active: {displayName} (targets v{activeInfo!.Manifest!.MinAppVersion}+; current is v{AppVersion})",
                    isError: false,
                    isWarning: true);
            }
            else
            {
                SetThemeStatus($"Active: {displayName}", isError: false);
            }
        }
        else
        {
            SetThemeStatus($"Theme error: {result.ErrorMessage}", isError: true);
        }
        return result;
    }

    private void RefreshThemeDynamicBrushes()
    {
        var gold = ThemeService.ResolveBrush("NeonGold", "#ffaa00");
        var cyan = ThemeService.ResolveBrush("NeonCyan", "#00f0ff");
        var red = ThemeService.ResolveBrush("NeonRed", "#ff003c");
        var green = ThemeService.ResolveBrush("NeonGreen", "#39ff14");
        var muted = ThemeService.ResolveBrush("TextMuted", "#73839c");

        UpdateSettingsVisuals();
        UpdateSyncVisuals();

        if (IsError || ThermalPowerPercent > 108.0)
        {
            MainPowerBrush = red;
            PowerBarBrush = red;
        }
        else if (ThermalPowerPercent >= 95.0)
        {
            MainPowerBrush = gold;
            PowerBarBrush = gold;
        }
        else
        {
            MainPowerBrush = cyan;
            PowerBarBrush = cyan;
        }
        OnPropertyChanged(nameof(PowerBannerBorderBrush));
        OnPropertyChanged(nameof(PowerBannerTextBrush));
        OnPropertyChanged(nameof(PowerBannerBarBrush));
        OnPropertyChanged(nameof(SyncBadgeBorderBrush));
        OnPropertyChanged(nameof(SyncBadgeTextBrush));
        OnPropertyChanged(nameof(DeaeratorValveTextBrush));
        OnPropertyChanged(nameof(DeaeratorValveBarBrush));
        OnPropertyChanged(nameof(TurbineValveTextBrush));
        OnPropertyChanged(nameof(TurbineValveBarBrush));
        OnPropertyChanged(nameof(DtlTextBrush));
        OnPropertyChanged(nameof(AuxUsageTextBrush));
        OnPropertyChanged(nameof(CompactPrimaryDisplayBrush));
        OnPropertyChanged(nameof(CompactFlowDisplayBrush));
        OnPropertyChanged(nameof(CompactLoadDisplayBrush));
        OnPropertyChanged(nameof(CompactSubLoadDisplayBrush));
        OnPropertyChanged(nameof(CompactCounterDisplayBrush));
        OnPropertyChanged(nameof(TooltipsButtonDisplayBrush));

        ConnectionStatusBrush = ConnectionStatusText switch
        {
            "SYNCED" => green,
            "RETRYING" or "DESYNCED" => gold,
            _ => IsSyncError ? red : muted
        };

        TurbineHealthBrush = _liveTurbineHealth.HasValue
            ? (_liveTurbineHealth.Value > _settings.TurbineHealthThreshold ? green : red)
            : muted;
        UpdateTcrTurbineHealthReadouts();
        if (SelectedUnit != 4)
        {
            CompactPrimaryBrush = MainPowerBrush;
            CompactFlowBrush = muted;
            CompactLoadBrush = IsError ? red : cyan;
        }
        UpdateFwpReadouts();
        SyncStatusBrush = ThemeService.ResolveBrushForHex(_lastSyncStatusHex);

        if (!string.IsNullOrWhiteSpace(FeedbackStatusMessage))
        {
            FeedbackStatusBrush = FeedbackStatusMessage.StartsWith("Error:", StringComparison.OrdinalIgnoreCase)
                ? red
                : FeedbackStatusMessage.StartsWith("Transmitting", StringComparison.OrdinalIgnoreCase)
                    ? cyan
                    : green;
        }
        else
        {
            FeedbackStatusBrush = cyan;
        }
    }

    private void SetThemeStatus(string message, bool isError, bool isWarning = false)
    {
        ThemeStatusMessage = message;
        HasThemeStatusMessage = !string.IsNullOrWhiteSpace(message);
        ThemeStatusBrush = isError
            ? ThemeService.ResolveBrush("NeonRed", "#ff003c")
            : isWarning
                ? ThemeService.ResolveBrush("NeonGold", "#ffaa00")
                : ThemeService.ResolveBrush("NeonGreen", "#39ff14");
    }

    [RelayCommand]
    public void InstallTheme() => RequestInstallThemePicker?.Invoke();

    [RelayCommand]
    public void OpenThemeSelector() => RequestOpenThemeSelector?.Invoke();

    internal ThemeSelectorViewModel CreateThemeSelectorViewModel() => new(
        _themeService,
        themeId =>
        {
            RefreshThemeList(themeId);
            return ApplyThemeAndSave(themeId);
        },
        path =>
        {
            var (success, installed, error) = _themeService.InstallTheme(path);
            if (!success || installed == null)
            {
                SetThemeStatus($"Install failed: {error}", isError: true);
                return (false, error);
            }
            RefreshThemeList(installed.Id);
            var applyRes = ApplyThemeAndSave(installed.Id);
            return (applyRes.Success, applyRes.ErrorMessage);
        },
        ReloadThemes,
        () => RefreshThemeList(SelectedThemeItem?.Id ?? _settings.SelectedThemeId),
        TryCreateTemplateTheme,
        OpenThemesFolder);

    public void InstallThemeFromPath(string sourcePath)
    {
        var (success, installed, error) = _themeService.InstallTheme(sourcePath);
        if (!success || installed == null)
        {
            SetThemeStatus($"Install failed: {error}", isError: true);
            return;
        }

        RefreshThemeList(installed.Id);
        ApplyThemeAndSave(installed.Id);
    }

    [RelayCommand]
    public void ReloadThemes()
    {
        string currentId = SelectedThemeItem?.Id ?? _settings.SelectedThemeId;
        RefreshThemeList(currentId);
        ApplyThemeAndSave(SelectedThemeItem?.Id ?? ThemeService.DefaultThemeId);
    }

    [RelayCommand]
    public void CreateTemplateTheme() => TryCreateTemplateTheme();

    private (bool Success, string? ErrorMessage) TryCreateTemplateTheme()
    {
        try
        {
            var template = _themeService.CreateTemplateTheme();
            RefreshThemeList(template.Id);
            var applyRes = ApplyThemeAndSave(template.Id);
            if (!applyRes.Success)
            {
                return (false, applyRes.ErrorMessage);
            }
            SetThemeStatus($"Created & applied '{template.Name}' in themes/{template.Id}/", isError: false);
            return (true, null);
        }
        catch (Exception ex)
        {
            SetThemeStatus($"Template creation failed: {ex.Message}", isError: true);
            return (false, ex.Message);
        }
    }

    [RelayCommand]
    public void OpenThemesFolder()
    {
        try
        {
            Directory.CreateDirectory(_themeService.ThemesDirectory);
            Process.Start(new ProcessStartInfo(_themeService.ThemesDirectory) { UseShellExecute = true });
        }
        catch (Exception ex)
        {
            _logger.Error("Failed to open themes folder", ex);
            SetThemeStatus($"Could not open folder: {ex.Message}", isError: true);
        }
    }

    public void Dispose()
    {
        if (_isDisposed) return;
        _isDisposed = true;
        _connectLock.Dispose();
        _dtlTimer.Stop();
        _discord.Dispose();
        _processMonitor.RobloxActiveChanged -= OnRobloxActiveChanged;
        _processMonitor.Dispose();
        GC.SuppressFinalize(this);
    }

    public void ToggleUnits()
    {
      if (_selectedUnit == 1)
      {
        SelectUnit(2);
      }
      else
      {
        SelectUnit(1);
      }
    }
}
