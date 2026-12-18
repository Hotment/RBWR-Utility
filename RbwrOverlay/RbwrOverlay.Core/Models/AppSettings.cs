using System.Text.Json.Serialization;

namespace RbwrOverlay.Core.Models;

public class AppSettings
{
    [JsonPropertyName("usage")]
    public double Usage { get; set; } = 61.32;

    [JsonPropertyName("opacity")]
    public double Opacity { get; set; } = 0.90;

    [JsonPropertyName("ui_scale")]
    public double UiScale { get; set; } = 1.0;

    [JsonPropertyName("compact_ui_scale")]
    public double CompactUiScale { get; set; } = 1.0;

    [JsonPropertyName("selected_unit")]
    public int SelectedUnit { get; set; } = 1;

    [JsonPropertyName("is_compact")]
    public bool IsCompact { get; set; } = false;

    [JsonPropertyName("is_topmost")]
    public bool IsTopmost { get; set; } = true;

    [JsonPropertyName("topmost_on_roblox")]
    public bool TopmostOnRoblox { get; set; } = true;

    [JsonPropertyName("tablet_topmost")]
    public bool TabletTopmost { get; set; } = false;

    [JsonPropertyName("tablet_topmost_on_roblox")]
    public bool TabletTopmostOnRoblox { get; set; } = true;

    [JsonPropertyName("tablet_hud_style")]
    public bool TabletHudStyle { get; set; } = false;

    [JsonPropertyName("tablet_ui_scale")]
    public double TabletUiScale { get; set; } = 1.0;

    [JsonPropertyName("auto_sync_on_join")]
    public bool AutoSyncOnJoin { get; set; } = true;

    [JsonPropertyName("skipped_version")]
    public string SkippedVersion { get; set; } = string.Empty;

    [JsonPropertyName("next_demand_threshold_seconds")]
    public int NextDemandThresholdSeconds { get; set; } = 60;

    [JsonPropertyName("last_job_id")]
    public string LastJobId { get; set; } = string.Empty;

    [JsonPropertyName("dtl_calibration_offset")]
    public double DtlCalibrationOffset { get; set; } = 0.0;

    [JsonPropertyName("enable_turbine_health_alert")]
    public bool EnableTurbineHealthAlert { get; set; } = false;

    [JsonPropertyName("turbine_health_threshold")]
    public double TurbineHealthThreshold { get; set; } = 65.0;

    [JsonPropertyName("enable_demand_change_notification")]
    public bool EnableDemandChangeNotification { get; set; } = true;

    [JsonPropertyName("demand_change_notification_times")]
    public List<int> DemandChangeNotificationTimes { get; set; } = new() { 300 };

    [JsonPropertyName("show_tooltips")]
    public bool ShowTooltips { get; set; } = true;

    [JsonPropertyName("enable_discord_presence")]
    public bool EnableDiscordPresence { get; set; } = true;

    [JsonPropertyName("selected_theme_id")]
    public string SelectedThemeId { get; set; } = "default";

    [JsonPropertyName("fwp_split_mode")]
    public string FwpSplitMode { get; set; } = "LeadLag";

    [JsonPropertyName("manual_fwp1_speed")]
    public double ManualFwp1Speed { get; set; } = 50.0;

    [JsonPropertyName("manual_fwp2_speed")]
    public double ManualFwp2Speed { get; set; } = 50.0;

    [JsonPropertyName("manual_fwp1_auto")]
    public bool ManualFwp1Auto { get; set; } = false;

    [JsonPropertyName("manual_fwp2_auto")]
    public bool ManualFwp2Auto { get; set; } = false;

    public static AppSettings CreateDefault() => new();
}