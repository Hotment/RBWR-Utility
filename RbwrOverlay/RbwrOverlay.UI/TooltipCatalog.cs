namespace RbwrOverlay.UI;

public sealed record TooltipItem(string Title, string Description);

/// <summary>
/// Central catalog for all hover tooltips across the RBWR Overlay UI.
/// Modify any Title or Description string in <see cref="Items"/> below to customize hover notes.
/// </summary>
public static class TooltipCatalog
{
    public static bool IsEnabled { get; private set; } = true;

    public static event Action? EnabledChanged;

    public static void SetEnabled(bool enabled)
    {
        if (IsEnabled == enabled) return;
        IsEnabled = enabled;
        EnabledChanged?.Invoke();
    }

    // =========================================================================
    // EDIT TOOLTIP TITLES AND DESCRIPTIONS BELOW
    // =========================================================================
    public static readonly Dictionary<string, TooltipItem> Items = new(StringComparer.OrdinalIgnoreCase)
    {
        // --- Window & Header Controls ---
        ["DragHandle"] = new(
            Title: "MOVE & TOGGLE HUD",
            Description: "Click and drag to move the overlay window. Double-click empty background space to toggle between Full HUD and Compact HUD."
        ),
        ["SyncBadge"] = new(
            Title: "SERVER SYNC STATUS",
            Description: "Shows whether the overlay is receiving live demand and countdown updates from an active RBWR server. Open the SERVER SYNC tab to connect."
        ),
        ["RecircBadge"] = new(
            Title: "RECIRCULATION OVERRIDE ACTIVE",
            Description: "Manual recirculation pump speed override is currently active and affecting auxiliary power calculations. Click OVR in Compact mode or Reset in CONFIG to return to auto."
        ),
        ["PinButton"] = new(
            Title: "ALWAYS ON TOP",
            Description: "Click to pin or unpin the overlay window above other applications. Can also be automated when Roblox is focused via CONFIG."
        ),
        ["CompactButton"] = new(
            Title: "COMPACT PILL HUD",
            Description: "Minimizes the window into a compact floating bar for minimal screen footprint while operating."
        ),
        ["ExpandButton"] = new(
            Title: "EXPAND FULL HUD",
            Description: "Restores the full overlay interface with demand presets, server sync controls, and configuration settings."
        ),
        ["QuitButton"] = new(
            Title: "EXIT APPLICATION",
            Description: "Closes RBWR Overlay and saves your current configuration."
        ),

        // --- Navigation Tabs ---
        ["TabMonitor"] = new(
            Title: "REACTOR, TCR & FWP MONITOR",
            Description: "Main operational calculator for Unit 1 (APRM), Unit 2 (RTP), Unit 2 Turbine Control Room (MSS & OCL), and Unit 2 Feedwater Pump Bay (OCV & MCV)."
        ),
        ["TabSync"] = new(
            Title: "LIVE SERVER SYNC",
            Description: "Connect to an active public RBWR server to automatically track grid demand, upcoming demand countdowns (DTL), and turbine health."
        ),
        ["TabSettings"] = new(
            Title: "HUD CONFIGURATION",
            Description: "Customize window opacity, UI scaling, hover tooltips, recirculation speed overrides, DTL pre-load timing, and alarms."
        ),
        ["TabFeedback"] = new(
            Title: "COMMUNITY & UPDATES",
            Description: "Open the bug/feature tickets portal, linking to the Discord community, and allowing you to check for software updates."
        ),

        // --- Unit & Section Selectors ---
        ["Unit1"] = new(
            Title: "UNIT 01 (APRM MODE)",
            Description: "Switches calculations and live server sync to Unit 1 using Unit 1 quadratic regression models (APRM %, Gross MWe, and Feedwater Flow)."
        ),
        ["Unit2"] = new(
            Title: "UNIT 02 (RTP MODE)",
            Description: "Switches calculations and live server sync to Unit 2 using Unit 2 cubic regression models (RTP %, Gross MWe, and Feedwater Flow)."
        ),
        ["Tcr"] = new(
            Title: "TURBINE CONTROL ROOM (TCR)",
            Description: "Switches to Unit 2 TCR view showing Main Steam Sealing (MSS %) and Oil Cooling (OCL %) setpoints alongside Steam Flow and Gross MWe."
        ),
        ["Fwp"] = new(
            Title: "FEEDWATER PUMP BAY (FWP)",
            Description: "Switches to Unit 2 FWP Bay view showing Oil Cooler Valve (OCV %) and Motor Coolant Valve (MCV %) setpoints for FWP 1 and FWP 2 alongside pump speeds and flow."
        ),

        // --- Monitor Inputs & Presets ---
        ["DemandInput"] = new(
            Title: "NET GRID DEMAND (MWe)",
            Description: "Enter the target net electrical demand in MWe. The overlay automatically accounts for station auxiliary usage to compute exact setpoints."
        ),
        ["DemandAdjustMinus50"] = new(
            Title: "DECREASE DEMAND (-50 MW)",
            Description: "Click to step the target grid demand down by 50 MWe."
        ),
        ["DemandAdjustMinus10"] = new(
            Title: "DECREASE DEMAND (-10 MW)",
            Description: "Click to step the target grid demand down by 10 MWe."
        ),
        ["DemandAdjustPlus10"] = new(
            Title: "INCREASE DEMAND (+10 MW)",
            Description: "Click to step the target grid demand up by 10 MWe."
        ),
        ["DemandAdjustPlus50"] = new(
            Title: "INCREASE DEMAND (+50 MW)",
            Description: "Click to step the target grid demand up by 50 MWe."
        ),
        ["DemandSlider"] = new(
            Title: "DEMAND SETPOINT SLIDER",
            Description: "Drag to adjust net generator demand in 10 MW increments, or click the quick-snap MW buttons below."
        ),
        ["DemandPresetTick"] = new(
            Title: "QUICK DEMAND PRESET",
            Description: "Click to immediately snap the demand calculator to this MWe setpoint."
        ),
        ["RtpInput"] = new(
            Title: "CORE THERMAL POWER (%)",
            Description: "Bidirectional solver: type any APRM / RTP percentage here to reverse-calculate the resulting Net Demand, Gross MWe, Flow, MSS, and OCL."
        ),

        // --- Mode-Aware Monitor Readouts (Detailed & Compact) ---
        ["MainBannerReactor"] = new(
            Title: "TARGET CORE THERMAL POWER",
            Description: "Required reactor thermal power (APRM / RTP %) to satisfy net grid demand plus auxiliary station load. Turns red above 108% overpower SCRAM limit."
        ),
        ["MainBannerTcr"] = new(
            Title: "MAIN STEAM SEALING (MSS) & OIL COOLING (OCL)",
            Description: "MSS: Negative = Supply Valve, Positive = Leak-Off Valve. OCL: Required difference (Cold Water - Hot Water %, e.g. -40% means Hot Water open to 40% and Cold Water at 0%)."
        ),
        ["MainBannerFwp"] = new(
            Title: "FEEDWATER PUMP BAY LOAD",
            Description: "Combined Unit 2 feedwater flow (kg/s) and total pump speed capacity (% out of 200% across both pumps). Turns gold near high load (>=170%) and red near max capacity (>195%)."
        ),
        ["FwpSplitMode"] = new(
            Title: "FWP SPLIT MODE",
            Description: "LEAD (default) runs FWP 1 up to 100% before adding FWP 2. 50/50 splits flow equally. AUTO uses live synced pump speeds (or preserves the active pump pattern on upcoming demand). MAN lets you set speeds manually or toggle one pump to AUTO to follow demand."
        ),
        ["FwpManualAutoToggle"] = new(
            Title: "AUTO-ADJUST PUMP TO DEMAND",
            Description: "Toggle AUTO on an individual pump in MAN mode so it automatically adjusts its speed to meet the remaining demand flow based on the other pump's manual speed."
        ),
        ["Fwp1Card"] = new(
            Title: "FWP 1 COOLING VALVES",
            Description: "Oil Cooler Valve (OCV %) and Motor Coolant Valve (MCV %) calculated from FWP 1 pump speed (%) and mass flow (kg/s)."
        ),
        ["Fwp2Card"] = new(
            Title: "FWP 2 COOLING VALVES",
            Description: "Oil Cooler Valve (OCV %) and Motor Coolant Valve (MCV %) calculated from FWP 2 pump speed (%) and mass flow (kg/s)."
        ),
        ["DetailedLoadReactor"] = new(
            Title: "GROSS GENERATOR LOAD",
            Description: "Required gross electrical output (MWe) at the generator terminals (Net Grid Demand + Station Auxiliary Usage)."
        ),
        ["DetailedLoadTcr"] = new(
            Title: "OIL COOLING (OCL %)",
            Description: "Required difference between Cold Water and Hot Water valves (Cold Water - Hot Water). Positive values mean opening Cold Water; negative values mean opening Hot Water (e.g. -40% means Hot Water open to 40% and Cold Water at 0%)."
        ),
        ["DetailedFlowReactor"] = new(
            Title: "FEEDWATER FLOW",
            Description: "Required feedwater mass flow rate (kg/s) to match steam generation and keep reactor vessel water level steady."
        ),
        ["DetailedFlowTcr"] = new(
            Title: "MAIN STEAM FLOW",
            Description: "Estimated mass flow rate (kg/s) of steam/feedwater at the current Unit 2 thermal power level."
        ),
        ["DeaeratorInletValve"] = new(
            Title: "DEAERATOR INLET VALVE (DIO)",
            Description: "Estimated Deaerator Intake (DIO) valve opening percentage for the active unit and target thermal power."
        ),
        ["TurbineControlValve"] = new(
            Title: "TURBINE CONTROL VALVE (TCV)",
            Description: "Estimated Turbine Control Valve (TCV) opening percentage for the active unit and target thermal power."
        ),
        ["UpcomingDemand"] = new(
            Title: "UPCOMING GRID DEMAND",
            Description: "Displays the next scheduled grid demand or special event (Maint, LOOP, RST, Evac) reported by live server sync."
        ),
        ["DetailedBottomReactor"] = new(
            Title: "STATION AUXILIARY USAGE",
            Description: "Estimated internal plant power consumption (MWe) drawn by feedwater, condenser, and core recirculation pumps."
        ),
        ["DetailedBottomTcr"] = new(
            Title: "LIVE TURBINE HEALTH",
            Description: "Displays live turbine health (%) from the synced RBWR server. Turns red when at or below your alert threshold."
        ),
        ["CompactPrimaryReactor"] = new(
            Title: "CORE POWER & FLOW",
            Description: "Top: Target reactor thermal power (APRM / RTP %). Bottom: Target feedwater / steam mass flow rate in kg/s."
        ),
        ["CompactPrimaryTcr"] = new(
            Title: "MSS & STEAM FLOW",
            Description: "Top: Main Steam Sealing (negative = Supply Valve %, positive = Leak-Off Valve %). Bottom: Steam / feedwater mass flow rate in kg/s."
        ),
        ["CompactSecondaryReactor"] = new(
            Title: "GROSS MWe & TCV",
            Description: "Top: Required gross generator load (MWe). Bottom: Estimated Turbine Control Valve (TCV) opening percentage."
        ),
        ["CompactSecondaryTcr"] = new(
            Title: "OCL & TURBINE HEALTH",
            Description: "Top: Oil Cooling difference (Cold Water - Hot Water %, e.g. -40% = Hot Water at 40%). Bottom: Live synced turbine health (%)."
        ),
        ["CompactPrimaryFwp"] = new(
            Title: "FWP 1 — OCV & MCV",
            Description: "Top: FWP 1 Oil Cooler (O) and Motor Coolant (M) valve percentages, or OFF. Bottom: Pump speed (%) and flow (kg/s)."
        ),
        ["CompactSecondaryFwp"] = new(
            Title: "FWP 2 — OCV & MCV",
            Description: "Top: FWP 2 Oil Cooler (O) and Motor Coolant (M) valve percentages, or OFF. Bottom: Pump speed (%) and flow (kg/s)."
        ),

        // --- Compact Sync Counter States ---
        ["CompactCounterCountdown"] = new(
            Title: "DEMAND TIME LEFT (DTL)",
            Description: "Live countdown until the next grid demand change. Click to toggle this readout to show the Upcoming Demand MW target."
        ),
        ["CompactCounterNextDemand"] = new(
            Title: "UPCOMING DEMAND TARGET",
            Description: "Next scheduled demand setpoint or plant event. Click to switch back to the Demand Time Left (DTL) countdown."
        ),
        ["CompactCounterUnsynced"] = new(
            Title: "NOT SYNCED TO SERVER",
            Description: "No live server connected. Expand Full HUD and open SERVER SYNC to connect via Job ID, or click to toggle display mode."
        ),
        ["CompactCounterRetrying"] = new(
            Title: "RECONNECTING TO SERVER",
            Description: "Connection to the server API was interrupted. Automatically retrying..."
        ),
        ["CompactCounterError"] = new(
            Title: "SERVER SYNC WARNING",
            Description: "Unable to sync with the selected server. Open the SERVER SYNC tab in Full HUD for details."
        ),

        // --- Server Sync Tab ---
        ["SyncNowButton"] = new(
            Title: "SYNC WITH SERVER",
            Description: "Connects to the entered Roblox Job ID or short server code and pulls live demand, upcoming demand, and turbine health."
        ),
        ["JobIdInput"] = new(
            Title: "SERVER JOB ID / SHORT CODE",
            Description: "Type or select an active Roblox Job ID or short ID (e.g. 77f6-4b2f) from the dropdown list, then click Sync Now."
        ),
        ["DtlPanel"] = new(
            Title: "DEMAND TIME LEFT (DTL)",
            Description: "Tracks seconds remaining until the next demand change. Automatically pre-loads upcoming demand when reaching your configured switch timer."
        ),
        ["CalibStepButton"] = new(
            Title: "CALIBRATE DTL TIMER",
            Description: "Nudges the local countdown clock forward or backward to compensate for network delay and match the in-game board."
        ),
        ["CalibCustomInput"] = new(
            Title: "EXACT DTL CALIBRATION",
            Description: "Enter the exact seconds currently shown on the in-game demand timer and click Set to synchronize immediately."
        ),
        ["TurbineHealthPanel"] = new(
            Title: "TURBINE HEALTH MONITOR",
            Description: "Displays live turbine health condition (%) from synced server state. Configure low-health alerts in the CONFIG tab."
        ),

        // --- Config Tab ---
        ["HudOpacity"] = new(
            Title: "WINDOW OPACITY",
            Description: "Drag to adjust overall HUD transparency between 20% and 100%."
        ),
        ["FullHudScale"] = new(
            Title: "FULL HUD UI SCALE",
            Description: "Resizes the expanded Full HUD window. Drag the slider and release, or click a preset percentage button."
        ),
        ["CompactHudScale"] = new(
            Title: "COMPACT MODE UI SCALE",
            Description: "Independently resizes the Compact Pill HUD without changing the Full HUD size."
        ),
        ["HoverTooltipsToggle"] = new(
            Title: "HOVER HELP TOOLTIPS",
            Description: "Click to enable or disable popup help notes when hovering over controls and readouts."
        ),
        ["DiscordPresenceToggle"] = new(
            Title: "DISCORD RICH PRESENCE",
            Description: "Shows your current unit, power level and sync status on your Discord profile while the overlay is running. Requires the Discord desktop app."
        ),
        ["RobloxTopmostToggle"] = new(
            Title: "AUTO-TOPMOST ON ROBLOX",
            Description: "When enabled, automatically keeps the overlay on top while Roblox is in the foreground and lets other windows cover it when you tab out. (May be a bit buggy)"
        ),
        ["AutoSyncOnJoinToggle"] = new(
            Title: "AUTO-SYNC ON ROBLOX JOIN",
            Description: "When enabled, automatically detects the server Job ID when you join an RBWR server and synchronizes the overlay."
        ),
        ["RecircOverrideConfig"] = new(
            Title: "MANUAL RECIRCULATION OVERRIDE",
            Description: "Enter a fixed recirculation pump speed (0-100%) if not following the standard APRM curve (e.g. When running the reacotr in Self-Circ mode), or click Reset for automatic speed."
        ),
        ["NextDemandTimerConfig"] = new(
            Title: "NEXT DEMAND PRE-LOAD TIMER",
            Description: "Number of seconds left on DTL when the overlay automatically switches its calculator to the upcoming demand setpoint."
        ),
        ["DemandNotifyConfig"] = new(
            Title: "DEMAND CHANGE NOTIFICATION",
            Description: "Alerts you with a popup and chime at each configured trigger time (in seconds before the next demand change, default 300s). Add multiple times or click a chip to remove it."
        ),
        ["TurbineAlarmConfig"] = new(
            Title: "TURBINE HEALTH ALARM",
            Description: "Triggers a warning popup when synced turbine health drops at or below the specified threshold percentage."
        ),
        ["OpenLogButton"] = new(
            Title: "DIAGNOSTIC LOG FILE",
            Description: "Opens the local application log file to inspect sync events and troubleshooting details."
        ),
        ["ThemeSelectorConfig"] = new(
            Title: "CUSTOM THEMES (AXAML)",
            Description: "Customize fonts, colors, spacing, scale, and element placement using Level 2 AXAML theme packs."
        ),
        ["ThemeDropdown"] = new(
            Title: "ACTIVE THEME SELECTOR",
            Description: "Choose between the built-in themes or any installed custom themes. Applies live with no restart."
        ),
        ["ThemeInstallButton"] = new(
            Title: "INSTALL CUSTOM THEME",
            Description: "Opens a file picker to import a .zip theme pack, theme.json manifest folder, or standalone .axaml stylesheet."
        ),
        ["ThemeReloadButton"] = new(
            Title: "RELOAD THEMES FROM DISK",
            Description: "Rescans the themes directory and re-applies the active theme from disk so you can preview edits immediately."
        ),
        ["ThemeTemplateButton"] = new(
            Title: "CREATE STARTER TEMPLATE",
            Description: "Generates an editable Arctic Slate starter theme inside themes/custom-template/ and activates it."
        ),
        ["ThemeFolderButton"] = new(
            Title: "OPEN THEMES FOLDER",
            Description: "Opens the local themes/ directory where theme packs, theme.axaml files, and custom fonts are stored."
        ),
        ["ThemeManageButton"] = new(
            Title: "OPEN THEME MANAGER",
            Description: "Opens the dedicated Theme Manager window showing every theme's author, version, expandable description, and per-theme actions."
        ),
        ["ThemeManagerSearch"] = new(
            Title: "FILTER THEMES",
            Description: "Type to filter installed themes by name, author, ID, or description."
        ),
        ["ThemeManagerClose"] = new(
            Title: "CLOSE THEME MANAGER",
            Description: "Closes the Theme Manager window (or press Escape)."
        ),
        ["ThemeEntryApply"] = new(
            Title: "APPLY THEME",
            Description: "Activates this theme live across the overlay and saves your selection."
        ),
        ["ThemeEntryDetails"] = new(
            Title: "EXPAND THEME DETAILS",
            Description: "Click this theme card to expand or collapse its description, ID, compatibility metadata, and file management buttons."
        ),
        ["ThemeEntryEdit"] = new(
            Title: "EDIT THEME STYLESHEET",
            Description: "Opens this theme's entry .axaml file in your default editor."
        ),
        ["ThemeEntryFolder"] = new(
            Title: "OPEN THEME FOLDER",
            Description: "Opens this specific theme's directory containing its manifest, assets, and fonts."
        ),
        ["ThemeEntryDelete"] = new(
            Title: "DELETE CUSTOM THEME",
            Description: "Removes this custom theme directory from disk. Reverts to Cyberpunk (Built-in) if currently active."
        ),

        // --- Feedback & Updates Tab ---
        ["OpenTicketsButton"] = new(
            Title: "ONLINE TICKETS PORTAL",
            Description: "Opens rbwr.hotment.dev/tickets in your web browser to submit bug reports or feature requests."
        ),
        ["JoinDiscordButton"] = new(
            Title: "DISCORD COMMUNITY",
            Description: "Opens the RBWR Utility Discord invite in your browser for support, updates, and discussion."
        ),
#if MANAGED
        ["CheckUpdatesButton"] = new(
            Title: "CHECK FOR UPDATES",
            Description: "Checks if a new RBWR Overlay version is available."
        ),
#else
        ["CheckUpdatesButton"] = new(
            Title: "CHECK FOR UPDATES",
            Description: "Queries for the latest RBWR Overlay release and offers one-click download and installation if a newer build exists."
        ),
#endif

        // --- Update & Notification Popups ---
#if MANAGED
        ["UpdateNow"] = new(
            Title: "INSTALL UPDATE NOW",
            Description: "Automatic update is unavailable for package-managed builds. Update RBWR Overlay through your package manager."
        ),
#else
        ["UpdateNow"] = new(
            Title: "INSTALL UPDATE NOW",
            Description: "Downloads the new release automatically and restarts RBWR Overlay into the updated build."
        ),
#endif
        ["UpdateLater"] = new(
            Title: "REMIND ME LATER",
            Description: "Dismisses this prompt for the current session. You can install the update later from the FEEDBACK tab."
        ),
        ["UpdateSkip"] = new(
            Title: "SKIP THIS RELEASE",
            Description: "Mutes automatic startup notifications for this specific version until a newer release is published."
        ),
        ["DismissAlert"] = new(
            Title: "DISMISS NOTIFICATION",
            Description: "Closes this notification window."
        ),
    };

    public static TooltipItem? Get(string? key)
    {
        if (!IsEnabled || string.IsNullOrWhiteSpace(key))
        {
            return null;
        }

        return Items.TryGetValue(key, out var item) ? item : null;
    }

    public static TooltipItem? Custom(string title, string description)
    {
        if (!IsEnabled)
        {
            return null;
        }

        return new TooltipItem(title, description);
    }
}
