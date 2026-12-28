using RbwrOverlay.Core.Models;
using RbwrOverlay.Core.Services;
using RbwrOverlay.Platform;
using RbwrOverlay.UI.ViewModels;
using Xunit;

namespace RbwrOverlay.Tests;

public class ViewModelTests
{
    private class DummySettingsService : ISettingsService
    {
        public AppSettings Settings { get; set; } = new();

        public DummySettingsService(AppSettings? settings = null)
        {
            if (settings != null) Settings = settings;
        }

        public AppSettings LoadSettings() => Settings;
        public void SaveSettings(AppSettings settings) => Settings = settings;
    }


    private class DummyProcessMonitor : IProcessMonitor
    {
        public bool IsRobloxActive { get; set; } = false;
        public bool IsRobloxRunning { get; set; } = false;
        public long? CurrentPlaceId { get; set; } = null;
        public string? CurrentJobId { get; set; } = null;
#pragma warning disable CS0067
        public event EventHandler<bool>? RobloxActiveChanged;
#pragma warning restore CS0067
        public void StartMonitoring() { }
        public void StopMonitoring() { }
        public string GetForegroundWindowInfo() => "RobloxPlayerBeta";
        public void Dispose() { }
    }

    private static MainOverlayViewModel CreateTestVm(DummySettingsService? settings = null, DummyProcessMonitor? processMonitor = null)
    {
        settings ??= new DummySettingsService();
        processMonitor ??= new DummyProcessMonitor();
        var logger = LoggingService.Instance;
        return new MainOverlayViewModel(settings, null, processMonitor, logger);
    }

    [Fact]
    public void TestTabSwitching()
    {
        var vm = CreateTestVm();
        
        Assert.True(vm.IsMonitorTabActive);
        Assert.False(vm.IsSyncTabActive);

        vm.SwitchTab("Sync");
        Assert.False(vm.IsMonitorTabActive);
        Assert.True(vm.IsSyncTabActive);

        vm.SwitchTab("Settings");
        Assert.True(vm.IsSettingsTabActive);
        Assert.False(vm.IsSyncTabActive);

        vm.SwitchTab("Feedback");
        Assert.True(vm.IsFeedbackTabActive);
        Assert.False(vm.IsSettingsTabActive);

        vm.SwitchTab("Monitor");
        Assert.True(vm.IsMonitorTabActive);
        Assert.False(vm.IsFeedbackTabActive);
    }

    [Fact]
    public void TestGlobalAppVersionProperties()
    {
        var vm = CreateTestVm();
        Assert.Equal(MainOverlayViewModel.AppVersion, vm.GlobalAppVersion);
        Assert.Equal($"RBWR Overlay v{MainOverlayViewModel.AppVersion}", vm.AppVersionText);
        Assert.Equal($"RBWR Overlay v{MainOverlayViewModel.AppVersion}", vm.VersionText);
    }

    [Fact]
    public void TestUnitSwitching()
    {
        var vm = CreateTestVm();
        
        Assert.True(vm.IsUnit1Active);
        Assert.False(vm.IsUnit2Active);
        Assert.False(vm.IsTcrActive);
        Assert.Equal("APRM", vm.UnitSuffix);

        vm.SelectUnit("2");
        Assert.False(vm.IsUnit1Active);
        Assert.True(vm.IsUnit2Active);
        Assert.False(vm.IsTcrActive);
        Assert.Equal("RTP", vm.UnitSuffix);

        vm.SelectUnit("3");
        Assert.False(vm.IsUnit1Active);
        Assert.False(vm.IsUnit2Active);
        Assert.True(vm.IsTcrActive);
        Assert.False(vm.IsFwpActive);
        Assert.Equal("RTP", vm.UnitSuffix);

        vm.SelectUnit("4");
        Assert.False(vm.IsUnit1Active);
        Assert.False(vm.IsUnit2Active);
        Assert.False(vm.IsTcrActive);
        Assert.True(vm.IsFwpActive);
        Assert.Equal("RTP", vm.UnitSuffix);

        vm.SelectUnit("FWP");
        Assert.True(vm.IsFwpActive);

        vm.SelectUnit(1);
        Assert.True(vm.IsUnit1Active);
        Assert.False(vm.IsUnit2Active);
        Assert.False(vm.IsTcrActive);
        Assert.False(vm.IsFwpActive);
        Assert.Equal("APRM", vm.UnitSuffix);
    }

    [Fact]
    public void TestTcrSectionDisplaysMssOclMweAndSteamFlow()
    {
        var vm = CreateTestVm();
        vm.SetPresetDemand("1000");

        Assert.EndsWith("% APRM", vm.CompactRtpText);
        Assert.EndsWith(" MWe", vm.CompactLoadText);
        Assert.Equal($"TCV {vm.TurbineControlValveText}", vm.CompactSubLoadText);
        Assert.EndsWith(" kg/s]", vm.CompactFlowText);
        Assert.Equal("DEAERATOR INLET VALVE", vm.DetailedValveLeftLabelText);
        Assert.Equal(vm.DeaeratorInletValveText, vm.DetailedValveLeftValueText);

        vm.SelectUnit("3");
        Assert.True(vm.IsTcrActive);
        Assert.EndsWith("% MSS", vm.CompactRtpText);
        Assert.EndsWith("% OCL", vm.CompactLoadText);
        Assert.Equal("Turb --%", vm.CompactSubLoadText);
        Assert.DoesNotContain("MWe", vm.CompactSubLoadText);
        Assert.EndsWith(" kg/s]", vm.CompactFlowText);
        Assert.Contains("% MSS / ", vm.MainStatusPowerText);
        Assert.EndsWith("% OCL", vm.MainStatusPowerText);
        Assert.Equal("GENERATOR LOAD", vm.DetailedLoadLabelText);
        Assert.EndsWith(" MWe", vm.DetailedLoadValueText);
        Assert.StartsWith("Aux Usage: ", vm.DetailedBottomRightText);
        Assert.Equal("TURBINE HEALTH", vm.DetailedValveLeftLabelText);
        Assert.Equal("--%", vm.DetailedValveLeftValueText);
        Assert.Equal(0.0, vm.DetailedValveLeftPercent);
        Assert.EndsWith("%", vm.TurbineControlValveText);
        Assert.InRange(vm.TurbineControlValvePercent, 0.0, 100.0);

        vm.OnServerConnected(new ServerInfo
        {
            JobId = "1111-2222",
            Unit1 = new UnitState { Demand = 900, NextDemand = 950, DemandTimeLeft = 120, TurbineHealth = 92.4 },
            Unit2 = new UnitState { Demand = 950, NextDemand = 1000, DemandTimeLeft = 120, TurbineHealth = 84.7 }
        });
        Assert.Equal("Turb 84.7%", vm.CompactSubLoadText);
        Assert.Equal("TURBINE HEALTH", vm.DetailedValveLeftLabelText);
        Assert.Equal("84.7%", vm.DetailedValveLeftValueText);
        Assert.Equal(84.7, vm.DetailedValveLeftPercent, 1);

        vm.SelectUnit("1");
        Assert.Equal($"TCV {vm.TurbineControlValveText}", vm.CompactSubLoadText);
        Assert.StartsWith("Aux Usage: ", vm.DetailedBottomRightText);
        Assert.Equal("DEAERATOR INLET VALVE", vm.DetailedValveLeftLabelText);
        Assert.Equal(vm.DeaeratorInletValveText, vm.DetailedValveLeftValueText);

        vm.SelectUnit("2");
        Assert.Equal($"TCV {vm.TurbineControlValveText}", vm.CompactSubLoadText);

        vm.SelectUnit("3");
        vm.SetPresetDemand("0");
        Assert.EndsWith("% MSS", vm.CompactRtpText);
        Assert.StartsWith("-", vm.CompactLoadText);
        Assert.Contains("/ -", vm.MainStatusPowerText);
        Assert.Equal("Turb 84.7%", vm.CompactSubLoadText);
        Assert.Equal("84.7%", vm.DetailedValveLeftValueText);
    }

    [Fact]
    public void TestFwpSectionDisplaysOcvMcvLeadDefaultAndManualAutoToggle()
    {
        var vm = CreateTestVm();
        vm.SelectUnit("FWP");
        Assert.True(vm.IsFwpActive);
        Assert.Equal(200.0, vm.PowerBarMaximum);

        // Default mode is LEAD (LeadLag)
        Assert.True(vm.IsFwpLeadLagMode);
        Assert.False(vm.IsFwpAutoMode);
        vm.SetPresetDemand("1000");
        Assert.Equal("CALC", vm.FwpSourceBadgeText);
        Assert.Equal("100.0%", vm.Fwp1SpeedText);
        Assert.Equal("1000 kg/s", vm.Fwp1FlowText);
        Assert.Equal("P1 O74 M78", vm.CompactRtpText);
        Assert.Equal("100% [1000]", vm.CompactFlowText);
        Assert.StartsWith("P2 O", vm.CompactLoadText);
        Assert.EndsWith("]", vm.CompactSubLoadText);

        // Equal 50/50 split at 1000 MW (~1362 kg/s -> ~68.1% per pump)
        vm.SelectFwpSplitMode("Equal");
        Assert.True(vm.IsFwpEqualMode);
        Assert.InRange(vm.Fwp1OcvPercent, 45.0, 50.0);
        Assert.InRange(vm.Fwp1McvPercent, 51.0, 56.0);

        // Manual independent speeds
        vm.SelectFwpSplitMode("Manual");
        Assert.True(vm.IsFwpManualMode);
        Assert.True(vm.IsFwp1ManualInputVisible);
        Assert.True(vm.IsFwp2ManualInputVisible);
        Assert.Equal("MANUAL", vm.FwpSourceBadgeText);
        vm.Fwp1SpeedInput = "70";
        vm.Fwp2SpeedInput = "100";
        Assert.Equal("70.0%", vm.Fwp1SpeedText);
        Assert.Equal("100.0%", vm.Fwp2SpeedText);
        Assert.Equal("P2 O74 M78", vm.CompactLoadText);

        // Toggle FWP 2 to AUTO in MAN mode: FWP 1 stays 70%, FWP 2 adjusts to remaining 1000 MW flow (~66.2%)
        vm.ToggleFwp2ManualAuto();
        Assert.True(vm.IsFwp2ManualAuto);
        Assert.False(vm.IsFwp1ManualAuto);
        Assert.True(vm.IsFwp1ManualInputVisible);
        Assert.False(vm.IsFwp2ManualInputVisible);
        Assert.Equal("MAN+AUTO", vm.FwpSourceBadgeText);
        Assert.Equal("FWP BAY COOLING • MANUAL (FWP 2 AUTO)", vm.MainStatusSubText);
        Assert.Equal("70.0%", vm.Fwp1SpeedText);
        Assert.InRange(vm.Fwp2OcvPercent, 44.0, 47.0);

        // Changing demand updates FWP 2 automatically while FWP 1 stays at 70%
        vm.SetPresetDemand("500");
        Assert.Equal("70.0%", vm.Fwp1SpeedText);
        Assert.StartsWith("11.", vm.Fwp2SpeedText);

        // Toggling FWP 1 to AUTO switches AUTO from FWP 2 -> FWP 1 in one click
        vm.ToggleFwp1ManualAuto();
        Assert.True(vm.IsFwp1ManualAuto);
        Assert.False(vm.IsFwp2ManualAuto);
        Assert.False(vm.IsFwp1ManualInputVisible);
        Assert.True(vm.IsFwp2ManualInputVisible);
        Assert.Equal("FWP BAY COOLING • MANUAL (FWP 1 AUTO)", vm.MainStatusSubText);

        // Live sync in Auto mode reads FWP1/FWP2 speeds without temperature
        vm.SelectFwpSplitMode("Auto");
        vm.OnServerConnected(new ServerInfo
        {
            JobId = "1111-2222",
            Unit1 = new UnitState { Demand = 500, NextDemand = 500, DemandTimeLeft = 180 },
            Unit2 = new UnitState
            {
                Demand = 500,
                NextDemand = 500,
                DemandTimeLeft = 180,
                Fwp1Speed = 0.0,
                Fwp2Speed = 80.0
            }
        });
        Assert.Equal("LIVE", vm.FwpSourceBadgeText);
        Assert.Equal("P1 OFF", vm.CompactRtpText);
        Assert.Equal("--", vm.CompactFlowText);
        Assert.StartsWith("P2 O", vm.CompactLoadText);
        Assert.Equal("80% [800]", vm.CompactSubLoadText);
        Assert.Equal("FWP BAY COOLING • LIVE SYNC", vm.MainStatusSubText);

        // Steady-demand heartbeat update (same Demand = 500) still refreshes live FWP speeds
        vm.OnServerConnected(new ServerInfo
        {
            JobId = "1111-2222",
            Unit1 = new UnitState { Demand = 500, NextDemand = 500, DemandTimeLeft = 170 },
            Unit2 = new UnitState
            {
                Demand = 500,
                NextDemand = 500,
                DemandTimeLeft = 170,
                Fwp1Speed = 40.0,
                Fwp2Speed = 41.0
            }
        });
        Assert.Equal("40% [400]", vm.CompactFlowText);
        Assert.Equal("41% [410]", vm.CompactSubLoadText);

        // Verify UnitState.FromJsonElement parses FWP1 and FWP2 speeds
        using var doc = System.Text.Json.JsonDocument.Parse("""{"FWP1": 68.5, "FWP2": 94.0}""");
        var parsed = UnitState.FromJsonElement(doc.RootElement);
        Assert.Equal(68.5, parsed.Fwp1Speed);
        Assert.Equal(94.0, parsed.Fwp2Speed);
    }

    [Fact]
    public void TestFwpSecretConfigModeLoadedOnlyFromSettingsWithDualHighlight()
    {
        var settingsService = new DummySettingsService();
        settingsService.Settings.SelectedUnit = 4;
        settingsService.Settings.FwpSplitMode = "Config";

        var vm = CreateTestVm(settingsService);
        Assert.True(vm.IsFwpActive);
        Assert.True(vm.IsFwpConfigMode);

        // Subtle dual highlight: both AUTO and MAN buttons appear active, without showing manual inputs or naming Config
        Assert.True(vm.IsFwpAutoButtonActive);
        Assert.True(vm.IsFwpManualButtonActive);
        Assert.False(vm.IsFwpManualMode);
        Assert.False(vm.IsFwp1ManualInputVisible);
        Assert.False(vm.IsFwp2ManualInputVisible);

        vm.SetPresetDemand("1200");
        Assert.DoesNotContain("Config", vm.MainStatusSubText, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("Config", vm.FwpSourceBadgeText, StringComparison.OrdinalIgnoreCase);
        Assert.Equal("68.0%", vm.Fwp1SpeedText);
        Assert.StartsWith("94.", vm.Fwp2SpeedText);

        vm.SetPresetDemand("500");
        Assert.Equal("OFF", vm.Fwp1SpeedText);
        Assert.StartsWith("81.", vm.Fwp2SpeedText);

        vm.SetPresetDemand("200");
        Assert.StartsWith("50.", vm.Fwp1SpeedText);
        Assert.Equal("OFF", vm.Fwp2SpeedText);

        // Clicking a normal mode exits Config mode, and UI command refuses selecting "Config" directly
        vm.SelectFwpSplitMode("LeadLag");
        Assert.False(vm.IsFwpConfigMode);
        Assert.True(vm.IsFwpLeadLagMode);
        Assert.False(vm.IsFwpAutoButtonActive);
        Assert.False(vm.IsFwpManualButtonActive);

        vm.SelectFwpSplitMode("Config");
        Assert.False(vm.IsFwpConfigMode);
        Assert.True(vm.IsFwpLeadLagMode);
    }

    [Fact]
    public void TestTooltipsCatalogAndToggle()
    {
        var settingsService = new DummySettingsService();
        var vm = CreateTestVm(settingsService);

        Assert.True(vm.ShowTooltips);
        Assert.Equal("ENABLED", vm.TooltipsStatusText);
        Assert.NotNull(vm.MainBannerTooltip);
        Assert.Equal("TARGET CORE THERMAL POWER", vm.MainBannerTooltip.Title);

        vm.SelectUnit("3");
        Assert.NotNull(vm.MainBannerTooltip);
        Assert.Equal("MAIN STEAM SEALING (MSS) & OIL COOLING (OCL)", vm.MainBannerTooltip.Title);
        Assert.NotNull(vm.DetailedLoadTooltip);
        Assert.Equal("GROSS GENERATOR LOAD", vm.DetailedLoadTooltip.Title);

        vm.ToggleTooltips();
        Assert.False(vm.ShowTooltips);
        Assert.False(settingsService.Settings.ShowTooltips);
        Assert.Equal("DISABLED", vm.TooltipsStatusText);
        Assert.Null(vm.MainBannerTooltip);

        vm.ToggleTooltips();
        Assert.True(vm.ShowTooltips);
        Assert.NotNull(vm.MainBannerTooltip);
    }

    [Fact]
    public void TestDemandAdjustmentsAndPresets()
    {
        var vm = CreateTestVm();
        
        vm.SetPresetDemand("40");
        Assert.Equal("40", vm.DemandInput);
        Assert.False(vm.IsError);
        Assert.True(vm.ThermalPowerPercent > 0);

        vm.AdjustDemand("10");
        Assert.Equal("50", vm.DemandInput);

        vm.AdjustDemand("-20");
        Assert.Equal("30", vm.DemandInput);

        vm.AdjustDemand("-50");
        Assert.Equal("0", vm.DemandInput);
        Assert.False(vm.IsError);
    }

    [Fact]
    public void TestOverpowerRiskDetection()
    {
        var vm = CreateTestVm();

        vm.UpdateCalculationsFromDemand(50.0);
        Assert.False(vm.IsOverpowerRisk);

        vm.UpdateCalculationsFromDemand(1600.0);
        Assert.True(vm.IsOverpowerRisk);
        Assert.Contains("SCRAM OVERPOWER RISK", vm.MainStatusSubText);
    }

    [Fact]
    public void TestCompactModeToggle()
    {
        var settingsService = new DummySettingsService();
        var vm = CreateTestVm(settingsService);

        Assert.False(vm.IsCompact);
        vm.ToggleCompact();
        Assert.True(vm.IsCompact);
        Assert.True(settingsService.Settings.IsCompact);

        vm.ToggleCompact();
        Assert.False(vm.IsCompact);
        Assert.False(settingsService.Settings.IsCompact);
    }

    [Fact]
    public void TestTopmostToggle()
    {
        var settingsService = new DummySettingsService();
        settingsService.Settings.IsTopmost = true;
        var vm = CreateTestVm(settingsService);

        Assert.True(vm.IsTopmost);
        Assert.Equal("UNPIN", vm.PinSymbol);
        vm.ToggleTopmost();
        Assert.False(vm.IsTopmost);
        Assert.Equal("PIN", vm.PinSymbol);
        Assert.False(settingsService.Settings.IsTopmost);
    }

    [Fact]
    public void TestAutoSyncOnJoinToggle()
    {
        var settingsService = new DummySettingsService();
        settingsService.Settings.AutoSyncOnJoin = true;
        var vm = CreateTestVm(settingsService);

        Assert.True(vm.AutoSyncOnJoin);
        Assert.Equal("ENABLED", vm.AutoSyncOnJoinStatusText);

        vm.ToggleAutoSyncOnJoin();
        Assert.False(vm.AutoSyncOnJoin);
        Assert.Equal("DISABLED", vm.AutoSyncOnJoinStatusText);
        Assert.False(settingsService.Settings.AutoSyncOnJoin);

        vm.ToggleAutoSyncOnJoin();
        Assert.True(vm.AutoSyncOnJoin);
        Assert.Equal("ENABLED", vm.AutoSyncOnJoinStatusText);
        Assert.True(settingsService.Settings.AutoSyncOnJoin);
    }

    [Fact]
    public async Task TestAutoSyncOnJoinOverridesCurrentJobId()
    {
        var proc = new DummyProcessMonitor
        {
            IsRobloxRunning = true,
            CurrentPlaceId = 87965778250086,
            CurrentJobId = "new-joined-job-12345"
        };
        var vm = CreateTestVm(processMonitor: proc);
        vm.CurrentJobId = "old-prior-job-99999";
        vm.JobIdInput = "old-prior-job-99999";

        await vm.CheckAutoSyncOnJoinAsync();

        Assert.Equal("new-joined-job-12345", vm.CurrentJobId);
        Assert.Equal("new-joined-job-12345", vm.JobIdInput);
    }

    [Fact]
    public async Task TestAutoSyncOnJoinDoesNotApplyJobId_WhenDifferentPlaceId()
    {
        var proc = new DummyProcessMonitor
        {
            IsRobloxRunning = true,
            CurrentPlaceId = 987654321,
            CurrentJobId = null
        };
        var vm = CreateTestVm(processMonitor: proc);
        vm.CurrentJobId = "old-prior-job-99999";
        vm.JobIdInput = "old-prior-job-99999";

        await vm.CheckAutoSyncOnJoinAsync();

        Assert.Equal("old-prior-job-99999", vm.CurrentJobId);
        Assert.Equal("old-prior-job-99999", vm.JobIdInput);
    }

    [Fact]
    public async Task TestAutoSyncOnJoinDoesNotApplyJobId_WhenUserLeftGame()
    {
        var proc = new DummyProcessMonitor
        {
            IsRobloxRunning = true,
            CurrentPlaceId = null,
            CurrentJobId = null
        };
        var vm = CreateTestVm(processMonitor: proc);
        vm.CurrentJobId = "old-prior-job-99999";
        vm.JobIdInput = "old-prior-job-99999";

        await vm.CheckAutoSyncOnJoinAsync();

        Assert.Equal("old-prior-job-99999", vm.CurrentJobId);
        Assert.Equal("old-prior-job-99999", vm.JobIdInput);
    }

    [Fact]
    public void TestRecircOverrideAndReset()
    {
        var vm = CreateTestVm();
        
        vm.RecircOverrideInput = "75";
        Assert.True(vm.IsRecircOverrideActive);
        Assert.Contains("OVR: 75%", vm.RecircIndicatorText);

        vm.ResetRecircOverride();
        Assert.False(vm.IsRecircOverrideActive);
        Assert.Equal(string.Empty, vm.RecircIndicatorText);
        Assert.Equal(string.Empty, vm.RecircOverrideInput);
    }

    [Fact]
    public void TestToggleCompactCounter()
    {
        var vm = CreateTestVm();
        Assert.False(vm.ShowNextDemandInCompact);

        vm.ToggleCompactCounter();
        Assert.True(vm.ShowNextDemandInCompact);
        Assert.Contains("MW", vm.CompactDisplayCounterText);

        vm.ToggleCompactCounter();
        Assert.False(vm.ShowNextDemandInCompact);
        Assert.Contains("s", vm.CompactDisplayCounterText);
    }

    [Fact]
    public void TestUiScaleAndPresets()
    {
        var settingsService = new DummySettingsService();
        var vm = CreateTestVm(settingsService);

        Assert.Equal(1.0, vm.UiScale);
        Assert.Equal(1.0, vm.UiScalePreview);

        vm.UiScale = 1.25;
        Assert.Equal(1.25, vm.UiScale);
        Assert.Equal(1.25, vm.UiScalePreview);
        Assert.Equal(1.25, settingsService.Settings.UiScale);

        vm.SetUiScalePreset("1.5");
        Assert.Equal(1.5, vm.UiScale);
        Assert.Equal(1.5, vm.UiScalePreview);
        Assert.Equal(1.5, settingsService.Settings.UiScale);

        vm.SetUiScalePreset("5.0");
        Assert.Equal(3.0, vm.UiScale);

        vm.SetUiScalePreset("0.1");
        Assert.Equal(0.5, vm.UiScale);
    }

    [Fact]
    public void TestCompactUiScaleAndPresets()
    {
        var settingsService = new DummySettingsService();
        var vm = CreateTestVm(settingsService);

        Assert.Equal(1.0, vm.CompactUiScale);
        Assert.Equal(1.0, vm.CompactUiScalePreview);

        vm.CompactUiScale = 1.25;
        Assert.Equal(1.25, vm.CompactUiScale);
        Assert.Equal(1.25, vm.CompactUiScalePreview);
        Assert.Equal(1.25, settingsService.Settings.CompactUiScale);
        Assert.Equal(1.0, vm.UiScale);

        vm.SetCompactUiScalePreset("1.5");
        Assert.Equal(1.5, vm.CompactUiScale);
        Assert.Equal(1.5, vm.CompactUiScalePreview);
        Assert.Equal(1.5, settingsService.Settings.CompactUiScale);

        vm.SetCompactUiScalePreset("5.0");
        Assert.Equal(3.0, vm.CompactUiScale);

        vm.SetCompactUiScalePreset("0.1");
        Assert.Equal(0.5, vm.CompactUiScale);
    }

    [Fact]
    public void TestSliderDragAndCommitOnLetGo()
    {
        var settingsService = new DummySettingsService();
        var vm = CreateTestVm(settingsService);

        vm.CompactUiScalePreview = 1.35;
        Assert.Equal(1.0, vm.CompactUiScale);
        Assert.Equal(1.0, settingsService.Settings.CompactUiScale);

        vm.CommitCompactUiScale();
        Assert.Equal(1.35, vm.CompactUiScale);
        Assert.Equal(1.35, settingsService.Settings.CompactUiScale);

        vm.UiScalePreview = 1.75;
        Assert.Equal(1.0, vm.UiScale);
        Assert.Equal(1.0, settingsService.Settings.UiScale);

        vm.CommitUiScale();
        Assert.Equal(1.75, vm.UiScale);
        Assert.Equal(1.75, settingsService.Settings.UiScale);
    }

    [Fact]
    public void TestActiveUiScaleSwitching()
    {
        var settingsService = new DummySettingsService();
        var vm = CreateTestVm(settingsService);

        vm.UiScale = 1.25;
        vm.CompactUiScale = 0.85;

        vm.IsCompact = false;
        Assert.Equal(1.25, vm.ActiveUiScale);

        vm.IsCompact = true;
        Assert.Equal(0.85, vm.ActiveUiScale);

        vm.ToggleCompact();
        Assert.False(vm.IsCompact);
        Assert.Equal(1.25, vm.ActiveUiScale);
    }

    [Fact]
    public void TestDemandSwitchAt60sAnd0sCalculatedDtl()
    {
        var settingsService = new DummySettingsService();
        settingsService.Settings.NextDemandThresholdSeconds = 60;
        var vm = CreateTestVm(settingsService);

        var server = new ServerInfo
        {
            JobId = "test-job-id",
            HeartbeatTimestamp = DateTimeOffset.UtcNow,
            Unit1 = new UnitState
            {
                Demand = 500,
                NextDemand = 800,
                DemandTimeLeft = 100
            }
        };

        // 1. Initial connect at 100s DTL (> 60s threshold): Demand should be current demand (500)
        vm.OnServerConnected(server);
        Assert.Equal("500", vm.DemandInput);

        // 2. Ticking DTL when calculated DTL > 60s (e.g. 70s via -30s offset): Demand remains 500
        vm.CalibrateDtl(-30.0);
        Assert.Equal("500", vm.DemandInput);
        Assert.Equal("70s", vm.DtlCountdownText);

        // 3. Ticking DTL when calculated DTL reaches 60s (e.g. 59s via -11s offset): Demand switches to NextDemand (800)
        vm.CalibrateDtl(-11.0); // total offset is -41s -> 100 - 41 = 59s
        Assert.Equal("800", vm.DemandInput);
        Assert.Equal("59s", vm.DtlCountdownText);

        // 4. At 0s DTL (via -60s additional offset -> 0s), demand is set again to NextDemand (800)
        vm.DemandInput = "600";
        vm.CalibrateDtl(-60.0); // liveDtl becomes 0s
        Assert.Equal("800", vm.DemandInput);
        Assert.Equal("0s", vm.DtlCountdownText);

        // 5. When new heartbeat arrives with updated current demand (800) and new upcoming demand (950) with reset DTL (120s):
        settingsService.Settings.DtlCalibrationOffset = 0.0;
        var updatedServer = new ServerInfo
        {
            JobId = "test-job-id",
            HeartbeatTimestamp = DateTimeOffset.UtcNow,
            Unit1 = new UnitState
            {
                Demand = 800,
                NextDemand = 950,
                DemandTimeLeft = 120
            }
        };
        vm.OnServerConnected(updatedServer);
        Assert.Equal("800", vm.DemandInput);
        Assert.Equal("950 MWe", vm.ServerDtlText);
    }

    [Fact]
    public async Task TestNextDemandButtonSyncErrorIndicators()
    {
        var dummyApi = new DummyApiClient();
        var settingsService = new DummySettingsService();
        var vm = new MainOverlayViewModel(settingsService, dummyApi, new DummyProcessMonitor(), LoggingService.Instance);

        // 1. Initial / Unsynced state
        Assert.True(vm.HasSyncIssue);
        Assert.False(vm.IsSynced);
        Assert.False(vm.IsSyncError);
        Assert.Contains("Not Synced", vm.CompactCounterTooltip);
        Assert.Equal("--s", vm.CompactDisplayCounterText);
        Assert.Equal("---", vm.ServerDtlText);

        // Toggle counter in unsynced state keeps HasSyncIssue = true
        vm.ToggleCompactCounter();
        Assert.True(vm.HasSyncIssue);
        Assert.Equal("-- MW", vm.CompactDisplayCounterText);
        Assert.Contains("Not Synced", vm.CompactCounterTooltip);

        // 2. Connected state
        var server = new ServerInfo
        {
            JobId = "job-123",
            HeartbeatTimestamp = DateTimeOffset.UtcNow,
            Unit1 = new UnitState
            {
                Demand = 500,
                NextDemand = 800,
                DemandTimeLeft = 100
            }
        };
        vm.OnServerConnected(server);
        Assert.False(vm.HasSyncIssue);
        Assert.True(vm.IsSynced);
        Assert.False(vm.IsSyncError);
        Assert.Equal("800 MW", vm.CompactDisplayCounterText);
        Assert.Contains("Next Demand Target", vm.CompactCounterTooltip);

        // Toggle counter in synced state switches to countdown
        vm.ToggleCompactCounter();
        Assert.False(vm.HasSyncIssue);
        Assert.Equal("100s", vm.CompactDisplayCounterText);

        // 3. Sync failure (Server not found in list)
        dummyApi.ServersToReturn = new List<ServerInfo>();
        await vm.ConnectServerAsync("nonexistent-job");
        Assert.True(vm.HasSyncIssue);
        Assert.False(vm.IsSynced);
        Assert.True(vm.IsSyncError);
        Assert.Equal("ERR", vm.ServerDtlText);
        Assert.Contains("Sync Error", vm.CompactCounterTooltip);
    }

    [Fact]
    public async Task Test_ConnectServer_ConnectionLoss_RetriesAndShowsRetriedOnFailure()
    {
        var dummyApi = new DummyApiClient();
        dummyApi.CustomDetailedResult = ServerFetchResult.ConnectionFailure("Network unreachable");

        using var vm = new MainOverlayViewModel(new DummySettingsService(), dummyApi, new DummyProcessMonitor(), LoggingService.Instance);
        vm.ConnectionRetryDelayMs = 0;
        vm.MaxConnectionRetries = 2;

        await vm.ConnectServerAsync("job-lost", isUserInitiated: true);

        Assert.Equal(3, dummyApi.FetchDetailedCalls); // 1 initial + 2 retries
        Assert.True(vm.HasSyncIssue);
        Assert.True(vm.IsSyncError);
        Assert.False(vm.IsSynced);
        Assert.Equal("UNSYNCED", vm.ConnectionStatusText);
        Assert.Contains("retried 2x", vm.SyncStatusMessage);
        Assert.Contains("Network unreachable", vm.SyncStatusMessage);
        Assert.Contains("Connection lost with server", vm.SyncStatusMessage);
    }

    [Fact]
    public async Task Test_ConnectServer_ConnectionLoss_RetriesAndRecovers()
    {
        var dummyApi = new DummyApiClient();
        var validServer = new ServerInfo
        {
            JobId = "job-retry-ok",
            HeartbeatTimestamp = DateTimeOffset.UtcNow,
            Unit1 = new UnitState
            {
                Demand = 400,
                NextDemand = 500,
                DemandTimeLeft = 60
            },
            Unit2 = new UnitState
            {
                Demand = 400,
                NextDemand = 500,
                DemandTimeLeft = 60
            }
        };

        // Attempt 1 fails with connection lost, attempt 2 succeeds
        dummyApi.ResultQueue.Enqueue(ServerFetchResult.ConnectionFailure("Connection reset"));
        dummyApi.ResultQueue.Enqueue(ServerFetchResult.Success(new List<ServerInfo> { validServer }));

        using var vm = new MainOverlayViewModel(new DummySettingsService(), dummyApi, new DummyProcessMonitor(), LoggingService.Instance);
        vm.ConnectionRetryDelayMs = 0;
        vm.MaxConnectionRetries = 2;

        await vm.ConnectServerAsync("job-retry-ok", isUserInitiated: true);

        Assert.Equal(2, dummyApi.FetchDetailedCalls);
        Assert.False(vm.HasSyncIssue);
        Assert.True(vm.IsSynced);
        Assert.False(vm.IsSyncError);
        Assert.Equal("SYNCED", vm.ConnectionStatusText);
        Assert.Contains("reconnected after 1 retry", vm.SyncStatusMessage);
    }

    [Fact]
    public async Task Test_ConnectServer_DifferentErrorMessages()
    {
        var dummyApi = new DummyApiClient();
        using var vm = new MainOverlayViewModel(new DummySettingsService(), dummyApi, new DummyProcessMonitor(), LoggingService.Instance);
        vm.ConnectionRetryDelayMs = 0;

        // HTTP 404
        dummyApi.CustomDetailedResult = ServerFetchResult.HttpFailure(System.Net.HttpStatusCode.NotFound, "Not Found");
        await vm.ConnectServerAsync("job-test", isUserInitiated: true);
        Assert.Contains("HTTP 404", vm.SyncStatusMessage);

        // HTTP 500
        dummyApi.CustomDetailedResult = ServerFetchResult.HttpFailure(System.Net.HttpStatusCode.InternalServerError, "Server Error");
        await vm.ConnectServerAsync("job-test", isUserInitiated: true);
        Assert.Contains("HTTP 500", vm.SyncStatusMessage);

        // HTTP 429
        dummyApi.CustomDetailedResult = ServerFetchResult.HttpFailure((System.Net.HttpStatusCode)429, "Too Many Requests");
        await vm.ConnectServerAsync("job-test", isUserInitiated: true);
        Assert.Contains("HTTP 429", vm.SyncStatusMessage);

        // Parse Error
        dummyApi.CustomDetailedResult = ServerFetchResult.ParseFailure("Unexpected token in JSON");
        await vm.ConnectServerAsync("job-test", isUserInitiated: true);
        Assert.Contains("Invalid response format", vm.SyncStatusMessage);
        Assert.Contains("Unexpected token in JSON", vm.SyncStatusMessage);

        // Server not found in populated list
        dummyApi.CustomDetailedResult = null;
        dummyApi.ServersToReturn = new List<ServerInfo>
        {
            new ServerInfo { JobId = "other-job" }
        };
        await vm.ConnectServerAsync("my-missing-job", isUserInitiated: true);
        Assert.Contains("my-missing-job", vm.SyncStatusMessage);
        Assert.Contains("not found in public list", vm.SyncStatusMessage);
    }

    [Fact]
    public async Task UpdateCheck_FiresRequestShowUpdate_WhenUpdateAvailable()
    {
        var dummyApi = new DummyApiClient();
        dummyApi.UpdateInfoToReturn = new UpdateInfo
        {
            IsAvailable = true,
            Version = "9.9.9",
            ReleaseNotes = "Exciting new features",
            DownloadUrl = "https://example.com/update.exe",
            FileName = "update.exe"
        };

        var settingsService = new DummySettingsService(new AppSettings());
        var vm = new MainOverlayViewModel(settingsService, dummyApi, new DummyProcessMonitor());

        UpdateInfo? receivedInfo = null;
        vm.RequestShowUpdate += info => receivedInfo = info;

        await vm.RunUpdateCheckAsync(isManual: true);

        Assert.NotNull(receivedInfo);
        Assert.Equal("9.9.9", receivedInfo.Version);
        Assert.True(vm.IsUpdateAvailable);
    }

    [Fact]
    public async Task UpdateCheck_SuppressesUpdate_WhenVersionSkipped()
    {
        var dummyApi = new DummyApiClient();
        dummyApi.UpdateInfoToReturn = new UpdateInfo
        {
            IsAvailable = true,
            Version = "9.9.9"
        };

        var settings = new AppSettings { SkippedVersion = "9.9.9" };
        var settingsService = new DummySettingsService(settings);
        var vm = new MainOverlayViewModel(settingsService, dummyApi, new DummyProcessMonitor());

        UpdateInfo? receivedInfo = null;
        vm.RequestShowUpdate += info => receivedInfo = info;

        // Startup check (isManual = false) respects SkippedVersion
        await vm.RunUpdateCheckAsync(isManual: false);

        Assert.Null(receivedInfo);
        Assert.False(vm.IsUpdateAvailable);
    }

    [Fact]
    public void UpdateViewModel_SkipVersion_InvokesCallbackAndRequestsClose()
    {
        var dummyApi = new DummyApiClient();
        var updateInfo = new UpdateInfo
        {
            IsAvailable = true,
            Version = "3.0.0",
            ReleaseNotes = "Big changes",
            DownloadUrl = "https://example.com/test.exe",
            FileName = "test.exe"
        };

        string? skippedVer = null;
        bool closeRequested = false;

        var vm = new UpdateViewModel(
            dummyApi,
            updateInfo,
            "2.1.0",
            ver => skippedVer = ver);

        vm.RequestClose += (s, e) => closeRequested = true;

        vm.SkipVersion();

        Assert.Equal("3.0.0", skippedVer);
        Assert.True(closeRequested);
    }

    [Fact]
    public void UpdateViewModel_RemindLater_RequestsClose()
    {
        var dummyApi = new DummyApiClient();
        var updateInfo = new UpdateInfo { Version = "3.0.0" };

        bool closeRequested = false;
        var vm = new UpdateViewModel(dummyApi, updateInfo, "2.1.0", _ => { });
        vm.RequestClose += (s, e) => closeRequested = true;

        vm.RemindLater();

        Assert.True(closeRequested);
        Assert.False(string.IsNullOrWhiteSpace(vm.EffectiveReleaseNotes));
        Assert.False(vm.HasDownloadStatus);
        Assert.False(vm.IsDownloadError);

        vm.DownloadStatus = "Downloading v3.0.0...";
        Assert.True(vm.HasDownloadStatus);
        Assert.False(vm.IsDownloadError);

        vm.DownloadStatus = "Update failed: Network timeout";
        Assert.True(vm.HasDownloadStatus);
        Assert.True(vm.IsDownloadError);

        Assert.NotNull(RbwrOverlay.UI.TooltipCatalog.Get("UpdateNow"));
        Assert.NotNull(RbwrOverlay.UI.TooltipCatalog.Get("UpdateLater"));
        Assert.NotNull(RbwrOverlay.UI.TooltipCatalog.Get("UpdateSkip"));
    }

    private class DummyApiClient : IApiClient
    {
        public List<ServerInfo> ServersToReturn { get; set; } = new();
        public ServerFetchResult? CustomDetailedResult { get; set; }
        public Queue<ServerFetchResult> ResultQueue { get; } = new();
        public int FetchDetailedCalls { get; private set; }
        public UpdateInfo UpdateInfoToReturn { get; set; } = new() { IsAvailable = false };

        public Task<ServerFetchResult> GetLatestServersDetailedAsync(CancellationToken ct = default)
        {
            FetchDetailedCalls++;
            if (ResultQueue.Count > 0)
                return Task.FromResult(ResultQueue.Dequeue());
            if (CustomDetailedResult != null)
                return Task.FromResult(CustomDetailedResult);
            return Task.FromResult(ServerFetchResult.Success(ServersToReturn));
        }

        public Task<List<ServerInfo>> GetLatestServersAsync(CancellationToken ct = default)
            => Task.FromResult(ServersToReturn);

        public ServerInfo? FindServerByIdOrJobId(IEnumerable<ServerInfo> servers, string query)
            => servers.FirstOrDefault(s => s.JobId == query);

        public Task<bool> SubmitSuggestionAsync(string name, string suggestion, bool anonymous, CancellationToken ct = default)
            => Task.FromResult(true);

        public Task<bool> SubmitCrashReportAsync(string version, string traceback, string logData, string osInfo, CancellationToken ct = default)
            => Task.FromResult(true);

        public Task<UpdateInfo> CheckForUpdatesAsync(string currentVersion, string skippedVersion, CancellationToken ct = default)
        {
            if (!string.IsNullOrEmpty(skippedVersion) && UpdateInfoToReturn.Version == skippedVersion)
            {
                return Task.FromResult(new UpdateInfo { IsAvailable = false, Version = currentVersion });
            }
            return Task.FromResult(UpdateInfoToReturn);
        }

        public Task DownloadUpdateAsync(string downloadUrl, string destinationPath, IProgress<double>? progress = null, CancellationToken ct = default)
            => Task.CompletedTask;
    }

    [Fact]
    public void TestDemandSliderValue_SnappingAndClamping()
    {
        var vm = CreateTestVm();

        Assert.Equal(0.0, vm.DemandSliderValue);
        Assert.Equal("0 MW", vm.DemandSliderText);
        Assert.True(vm.IsPreset0Active);
        Assert.False(vm.IsPreset300Active);

        vm.DemandSliderValue = 304;
        Assert.Equal(300.0, vm.DemandSliderValue);
        Assert.Equal("300", vm.DemandInput);
        Assert.Equal("300 MW", vm.DemandSliderText);
        Assert.False(vm.IsPreset0Active);
        Assert.True(vm.IsPreset300Active);

        vm.DemandSliderValue = 306;
        Assert.Equal(310.0, vm.DemandSliderValue);
        Assert.Equal("310", vm.DemandInput);
        Assert.Equal("310 MW", vm.DemandSliderText);
        Assert.False(vm.IsPreset300Active);

        vm.DemandSliderValue = -50;
        Assert.Equal(0.0, vm.DemandSliderValue);
        Assert.Equal("0", vm.DemandInput);
        Assert.True(vm.IsPreset0Active);

        vm.DemandSliderValue = 1300;
        Assert.Equal(1200.0, vm.DemandSliderValue);
        Assert.Equal("1200", vm.DemandInput);
        Assert.True(vm.IsPreset1200Active);
    }

    [Fact]
    public void TestDemandSliderValue_PresetValuesAndSync()
    {
        var vm = CreateTestVm();

        double[] presets = [0, 300, 600, 950, 1100, 1200];
        foreach (var p in presets)
        {
            vm.SetPresetDemand(p);
            Assert.Equal(p, vm.DemandSliderValue);
            Assert.Equal(p.ToString(System.Globalization.CultureInfo.InvariantCulture), vm.DemandInput);
            Assert.Equal($"{p:F0} MW", vm.DemandSliderText);
        }

        Assert.True(vm.IsPreset1200Active);
        Assert.False(vm.IsPreset1100Active);

        vm.DemandInput = "950";
        Assert.Equal(950.0, vm.DemandSliderValue);
        Assert.True(vm.IsPreset950Active);
        Assert.False(vm.IsPreset1200Active);

        vm.DemandInput = "600";
        Assert.Equal(600.0, vm.DemandSliderValue);
        Assert.True(vm.IsPreset600Active);
    }

    [Fact]
    public void TestDemandChangeNotification_Default300sAndMultipleTriggerTimes()
    {
        var settings = new AppSettings();
        Assert.True(settings.EnableDemandChangeNotification);
        Assert.Equal([300], settings.DemandChangeNotificationTimes);

        var vm = CreateTestVm(new DummySettingsService(settings));
        Assert.Equal([300], vm.DemandNotifyTriggerTimes.ToArray());
        Assert.Equal("ENABLED", vm.DemandNotifyStatusText);

        // Add a second trigger time (120s) -> sorted descending [300, 120]
        vm.DemandNotifyNewTimeInput = "120";
        vm.AddDemandNotifyTime();
        Assert.Equal([300, 120], vm.DemandNotifyTriggerTimes.ToArray());
        Assert.Equal([300, 120], settings.DemandChangeNotificationTimes);

        var notifications = new List<(string Title, string Message)>();
        vm.RequestShowMessage += (title, msg, _) => notifications.Add((title, msg));

        // 1. DTL above 300s -> no notification
        vm.OnServerConnected(new ServerInfo
        {
            JobId = "job-notify-1",
            HeartbeatTimestamp = DateTimeOffset.UtcNow,
            Unit1 = new UnitState { Demand = 900, NextDemand = 1100, DemandTimeLeft = 350 }
        });
        Assert.Empty(notifications);

        // 2. DTL drops to <= 300s -> fires once for 300s trigger
        vm.OnServerConnected(new ServerInfo
        {
            JobId = "job-notify-1",
            HeartbeatTimestamp = DateTimeOffset.UtcNow,
            Unit1 = new UnitState { Demand = 900, NextDemand = 1100, DemandTimeLeft = 295 }
        });
        Assert.Single(notifications);
        Assert.Equal("UPCOMING DEMAND CHANGE", notifications[0].Title);
        Assert.Contains("1100 MWe", notifications[0].Message);

        // 3. Subsequent poll at 200s -> does NOT double-fire
        vm.OnServerConnected(new ServerInfo
        {
            JobId = "job-notify-1",
            HeartbeatTimestamp = DateTimeOffset.UtcNow,
            Unit1 = new UnitState { Demand = 900, NextDemand = 1100, DemandTimeLeft = 200 }
        });
        Assert.Single(notifications);

        // 4. DTL drops to <= 120s -> fires a second time for the 120s trigger
        vm.OnServerConnected(new ServerInfo
        {
            JobId = "job-notify-1",
            HeartbeatTimestamp = DateTimeOffset.UtcNow,
            Unit1 = new UnitState { Demand = 900, NextDemand = 1100, DemandTimeLeft = 118 }
        });
        Assert.Equal(2, notifications.Count);

        // 5. DTL drops to <= 60s (unconfigured!) -> does NOT fire a third notification
        vm.OnServerConnected(new ServerInfo
        {
            JobId = "job-notify-1",
            HeartbeatTimestamp = DateTimeOffset.UtcNow,
            Unit1 = new UnitState { Demand = 900, NextDemand = 1100, DemandTimeLeft = 55 }
        });
        Assert.Equal(2, notifications.Count);

        // 5b. Joining/syncing a new server already at 60s with only 300s configured -> must NOT fire 300s notification
        vm.RemoveDemandNotifyTime(120);
        Assert.Equal([300], vm.DemandNotifyTriggerTimes.ToArray());
        vm.OnServerConnected(new ServerInfo
        {
            JobId = "job-notify-2",
            HeartbeatTimestamp = DateTimeOffset.UtcNow,
            Unit1 = new UnitState { Demand = 800, NextDemand = 1000, DemandTimeLeft = 60 }
        });
        Assert.Equal(2, notifications.Count);

        // 6. Disable notification -> persists cleanly
        vm.ToggleDemandNotifySetting();
        Assert.False(settings.EnableDemandChangeNotification);
        Assert.Equal("DISABLED", vm.DemandNotifyStatusText);
    }
}
