using RbwrThemeCreator.Views;

namespace RbwrThemeCreator.Models;

/// <summary>Underlying Avalonia control type for selector and state-rule generation.</summary>
public enum ElementControlKind
{
    Border,
    Button,
    TextBlock,
    TextBox,
    ProgressBar,
    Slider,
    Grid,
}

/// <summary>Describes one editable property on an <see cref="ElementDefinition"/>.</summary>
public sealed record ElementPropertySpec(
    ElementPropertyKind Kind,
    string Label,
    string? SharedTokenKey = null,
    ElementVisualState State = ElementVisualState.Normal,
    bool SupportsOpacity = false,
    bool SupportsGradient = false,
    bool IsDynamicStatus = false,
    string? DynamicStatusHint = null,
    double Min = 0,
    double Max = 30,
    double Step = 1,
    double DefaultNumeric = 0,
    string Unit = "px")
{
    public bool IsBrush => Kind is not (ElementPropertyKind.CornerRadius or ElementPropertyKind.BorderThickness
        or ElementPropertyKind.Opacity or ElementPropertyKind.FontSize or ElementPropertyKind.Glow);
}

/// <summary>
/// Describes one individually styleable overlay element across MONITOR, CONFIG, COMPACT, or TABLET views.
/// </summary>
public sealed record ElementDefinition(
    string Id,
    string Label,
    string Group,
    string Category,
    int ViewMode,
    string Selector,
    IReadOnlyList<string> PreviewControlNames,
    string? ParentId,
    ElementControlKind ControlKind,
    IReadOnlyList<ElementVisualState> SupportedStates,
    IReadOnlyList<ElementPropertySpec> Properties,
    bool SupportsGlow = false,
    bool UsesClassSelector = false,
    bool HasBackgroundImageShortcut = false,
    IReadOnlyList<string>? RelatedTokenKeys = null);

/// <summary>
/// Complete registry of every visible, individually styleable element in the RBWR overlay.
/// Selectors match both RbwrOverlay views and Theme Creator's OverlayPreview.
/// </summary>
public static class ElementCatalog
{
    private const int Monitor = OverlayPreview.ModeMonitor;
    private const int Config = OverlayPreview.ModeConfig;
    private const int Compact = OverlayPreview.ModeCompact;
    private const int Tablet = OverlayPreview.ModeTablet;

    private static readonly ElementVisualState[] StateNormalOnly = [ElementVisualState.Normal];
    private static readonly ElementVisualState[] StateHoverable = [ElementVisualState.Normal, ElementVisualState.Hover];
    private static readonly ElementVisualState[] StateButton = [ElementVisualState.Normal, ElementVisualState.Hover, ElementVisualState.Pressed];
    private static readonly ElementVisualState[] StateInput = [ElementVisualState.Normal, ElementVisualState.Hover, ElementVisualState.Focus];

    // ---------- Reusable property list builders ----------

    private static IReadOnlyList<ElementPropertySpec> ShellProps(string borderToken, double defaultRadius, double defaultBorder = 1) =>
    [
        new(ElementPropertyKind.Background, "Background", "CyberMainBg", SupportsOpacity: true, SupportsGradient: true),
        new(ElementPropertyKind.BorderBrush, "Outer Border", borderToken, SupportsOpacity: true, SupportsGradient: true),
        new(ElementPropertyKind.CornerRadius, "Corner Radius", Min: 0, Max: 30, Step: 1, DefaultNumeric: defaultRadius, Unit: "px"),
        new(ElementPropertyKind.BorderThickness, "Border Thickness", Min: 0, Max: 6, Step: 0.5, DefaultNumeric: defaultBorder, Unit: "px"),
        new(ElementPropertyKind.Opacity, "Element Opacity", Min: 0.1, Max: 1.0, Step: 0.05, DefaultNumeric: 1.0, Unit: "%"),
    ];

    private static IReadOnlyList<ElementPropertySpec> CardProps(
        string bgToken = "CyberCardBg",
        string borderToken = "CyberBorder",
        double defaultRadius = 4,
        bool dynamicBorder = false,
        string? dynamicBorderHint = null,
        bool hoverable = false)
    {
        var list = new List<ElementPropertySpec>
        {
            new(ElementPropertyKind.Background, "Background", bgToken, SupportsOpacity: true, SupportsGradient: true),
            new(ElementPropertyKind.BorderBrush, "Border", borderToken, SupportsOpacity: true, SupportsGradient: true,
                IsDynamicStatus: dynamicBorder, DynamicStatusHint: dynamicBorderHint),
        };
        if (hoverable)
        {
            list.Add(new(ElementPropertyKind.HoverBackground, "Hover Background", "ControlHoverBg", ElementVisualState.Hover, SupportsOpacity: true, SupportsGradient: true));
            list.Add(new(ElementPropertyKind.HoverBorderBrush, "Hover Border", "NeonCyan", ElementVisualState.Hover, SupportsOpacity: true, SupportsGradient: true));
        }
        list.Add(new(ElementPropertyKind.CornerRadius, "Corner Radius", Min: 0, Max: 24, Step: 1, DefaultNumeric: defaultRadius, Unit: "px"));
        list.Add(new(ElementPropertyKind.BorderThickness, "Border Thickness", Min: 0, Max: 6, Step: 0.5, DefaultNumeric: 1, Unit: "px"));
        list.Add(new(ElementPropertyKind.Opacity, "Element Opacity", Min: 0.1, Max: 1.0, Step: 0.05, DefaultNumeric: 1.0, Unit: "%"));
        return list;
    }

    private static IReadOnlyList<ElementPropertySpec> ButtonProps(
        string? bgToken = "CyberCardBg",
        string? borderToken = "CyberBorder",
        string fgToken = "NeonCyan",
        string hoverBgToken = "ControlHoverBg",
        string? hoverBorderToken = "NeonCyan",
        string hoverFgToken = "TextLight",
        string pressedBgToken = "ControlPressedBg",
        double defaultRadius = 4,
        double defaultFontSize = 11,
        bool dynamicFg = false,
        string? dynamicFgHint = null) =>
    [
        new(ElementPropertyKind.Background, "Background", bgToken, SupportsOpacity: true, SupportsGradient: true),
        new(ElementPropertyKind.BorderBrush, "Border", borderToken, SupportsOpacity: true, SupportsGradient: true),
        new(ElementPropertyKind.Foreground, "Text Colour", fgToken, IsDynamicStatus: dynamicFg, DynamicStatusHint: dynamicFgHint),
        new(ElementPropertyKind.HoverBackground, "Hover Background", hoverBgToken, ElementVisualState.Hover, SupportsOpacity: true, SupportsGradient: true),
        new(ElementPropertyKind.HoverBorderBrush, "Hover Border", hoverBorderToken, ElementVisualState.Hover, SupportsOpacity: true, SupportsGradient: true),
        new(ElementPropertyKind.HoverForeground, "Hover Text", hoverFgToken, ElementVisualState.Hover),
        new(ElementPropertyKind.PressedBackground, "Pressed Background", pressedBgToken, ElementVisualState.Pressed, SupportsOpacity: true, SupportsGradient: true),
        new(ElementPropertyKind.PressedBorderBrush, "Pressed Border", hoverBorderToken, ElementVisualState.Pressed, SupportsOpacity: true, SupportsGradient: true),
        new(ElementPropertyKind.PressedForeground, "Pressed Text", fgToken, ElementVisualState.Pressed),
        new(ElementPropertyKind.CornerRadius, "Corner Radius", Min: 0, Max: 20, Step: 1, DefaultNumeric: defaultRadius, Unit: "px"),
        new(ElementPropertyKind.BorderThickness, "Border Thickness", Min: 0, Max: 4, Step: 0.5, DefaultNumeric: 1, Unit: "px"),
        new(ElementPropertyKind.FontSize, "Font Size", Min: 7, Max: 24, Step: 0.5, DefaultNumeric: defaultFontSize, Unit: "pt"),
        new(ElementPropertyKind.Opacity, "Element Opacity", Min: 0.1, Max: 1.0, Step: 0.05, DefaultNumeric: 1.0, Unit: "%"),
    ];

    private static IReadOnlyList<ElementPropertySpec> TextProps(
        string fgToken,
        double defaultFontSize,
        bool dynamicFg = false,
        string? dynamicFgHint = null) =>
    [
        new(ElementPropertyKind.Foreground, "Text Colour", fgToken, IsDynamicStatus: dynamicFg, DynamicStatusHint: dynamicFgHint),
        new(ElementPropertyKind.FontSize, "Font Size", Min: 7, Max: 36, Step: 0.5, DefaultNumeric: defaultFontSize, Unit: "pt"),
        new(ElementPropertyKind.Opacity, "Element Opacity", Min: 0.1, Max: 1.0, Step: 0.05, DefaultNumeric: 1.0, Unit: "%"),
    ];

    private static IReadOnlyList<ElementPropertySpec> InputProps(double defaultFontSize = 12, string bgToken = "CyberCardBg") =>
    [
        new(ElementPropertyKind.Background, "Background", bgToken, SupportsOpacity: true, SupportsGradient: true),
        new(ElementPropertyKind.BorderBrush, "Border", "CyberBorder", SupportsOpacity: true, SupportsGradient: true),
        new(ElementPropertyKind.Foreground, "Text Colour", "TextLight"),
        new(ElementPropertyKind.HoverBackground, "Hover Background", bgToken, ElementVisualState.Hover, SupportsOpacity: true),
        new(ElementPropertyKind.HoverBorderBrush, "Hover Border", "NeonCyan", ElementVisualState.Hover, SupportsOpacity: true),
        new(ElementPropertyKind.FocusBackground, "Focus Background", "TextBoxFocusBg", ElementVisualState.Focus, SupportsOpacity: true),
        new(ElementPropertyKind.FocusBorderBrush, "Focus Border", "NeonCyan", ElementVisualState.Focus, SupportsOpacity: true),
        new(ElementPropertyKind.CornerRadius, "Corner Radius", Min: 0, Max: 20, Step: 1, DefaultNumeric: 4, Unit: "px"),
        new(ElementPropertyKind.BorderThickness, "Border Thickness", Min: 0, Max: 4, Step: 0.5, DefaultNumeric: 1, Unit: "px"),
        new(ElementPropertyKind.FontSize, "Font Size", Min: 8, Max: 24, Step: 0.5, DefaultNumeric: defaultFontSize, Unit: "pt"),
        new(ElementPropertyKind.Opacity, "Element Opacity", Min: 0.1, Max: 1.0, Step: 0.05, DefaultNumeric: 1.0, Unit: "%"),
    ];

    private static IReadOnlyList<ElementPropertySpec> ProgressBarProps(
        string fgToken,
        bool dynamicFg = false,
        string? dynamicFgHint = null) =>
    [
        new(ElementPropertyKind.Foreground, "Bar Fill", fgToken, SupportsOpacity: true, SupportsGradient: true,
            IsDynamicStatus: dynamicFg, DynamicStatusHint: dynamicFgHint),
        new(ElementPropertyKind.Background, "Track Background", "DarkPanelBg", SupportsOpacity: true, SupportsGradient: true),
        new(ElementPropertyKind.BorderBrush, "Border", "CyberBorder", SupportsOpacity: true, SupportsGradient: true),
        new(ElementPropertyKind.CornerRadius, "Corner Radius", Min: 0, Max: 12, Step: 1, DefaultNumeric: 3, Unit: "px"),
        new(ElementPropertyKind.BorderThickness, "Border Thickness", Min: 0, Max: 4, Step: 0.5, DefaultNumeric: 1, Unit: "px"),
        new(ElementPropertyKind.Opacity, "Element Opacity", Min: 0.1, Max: 1.0, Step: 0.05, DefaultNumeric: 1.0, Unit: "%"),
    ];

    private static IReadOnlyList<ElementPropertySpec> SliderProps() =>
    [
        new(ElementPropertyKind.SliderValueFill, "Value Fill", "SliderTrackValueFill", SupportsOpacity: true, SupportsGradient: true),
        new(ElementPropertyKind.SliderTrack, "Track", "SliderTrackFill", SupportsOpacity: true),
        new(ElementPropertyKind.SliderThumb, "Thumb", "SliderThumbBackground", SupportsOpacity: true),
        new(ElementPropertyKind.HoverBackground, "Track (Hover)", "SliderTrackFillPointerOver", ElementVisualState.Hover),
        new(ElementPropertyKind.HoverForeground, "Value Fill (Hover)", "SliderTrackValueFillPointerOver", ElementVisualState.Hover),
        new(ElementPropertyKind.HoverBorderBrush, "Thumb (Hover)", "SliderThumbBackgroundPointerOver", ElementVisualState.Hover),
        new(ElementPropertyKind.PressedBackground, "Track (Pressed)", "SliderTrackFillPressed", ElementVisualState.Pressed),
        new(ElementPropertyKind.PressedForeground, "Value Fill (Pressed)", "SliderTrackValueFillPressed", ElementVisualState.Pressed),
        new(ElementPropertyKind.PressedBorderBrush, "Thumb (Pressed)", "SliderThumbBackgroundPressed", ElementVisualState.Pressed),
        new(ElementPropertyKind.Opacity, "Element Opacity", Min: 0.1, Max: 1.0, Step: 0.05, DefaultNumeric: 1.0, Unit: "%"),
    ];

    public static readonly IReadOnlyList<ElementDefinition> All =
    [
        // ==================== WINDOW & HEADER ====================
        new("DetailedShell", "Main Overlay Shell", "WINDOW & HEADER", "SHELL", Monitor,
            "Border#DetailedShell", ["DetailedShell", "ConfigShell"], null, ElementControlKind.Border, StateNormalOnly,
            ShellProps("CyberBorderGlow", 8, 1), SupportsGlow: true, HasBackgroundImageShortcut: true,
            RelatedTokenKeys: ["CyberMainBg", "CyberBorderGlow"]),

        new("HeaderBar", "Header Strip", "WINDOW & HEADER", "HEADER", Monitor,
            "Grid#HeaderBar", ["HeaderBar"], "DetailedShell", ElementControlKind.Grid, StateNormalOnly,
            [
                new(ElementPropertyKind.Background, "Background", "CyberHeaderBg", SupportsOpacity: true, SupportsGradient: true),
                new(ElementPropertyKind.Opacity, "Element Opacity", Min: 0.1, Max: 1.0, Step: 0.05, DefaultNumeric: 1.0, Unit: "%"),
            ]),

        new("OverlayTitle", "Overlay Title", "WINDOW & HEADER", "TEXT", Monitor,
            "TextBlock#OverlayTitle", ["OverlayTitle"], "HeaderBar", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("NeonCyan", 12)),

        new("SyncBadge", "Sync Status Pill", "WINDOW & HEADER", "BADGE", Monitor,
            "Border#SyncBadge", ["SyncBadge"], "HeaderBar", ElementControlKind.Border, StateNormalOnly,
            CardProps("DarkPanelBg", "NeonGreen", defaultRadius: 10, dynamicBorder: true,
                dynamicBorderHint: "Follows connection state (green/gold/red) unless overridden")),

        new("SyncBadgeText", "Sync Status Text", "WINDOW & HEADER", "TEXT", Monitor,
            "TextBlock#SyncBadgeText", ["SyncBadgeText"], "SyncBadge", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("NeonGreen", 9, dynamicFg: true, dynamicFgHint: "Follows connection state unless overridden")),

        new("PinButton", "Pin / Unpin Button", "WINDOW & HEADER", "BUTTON", Monitor,
            "Button#PinButton", ["PinButton"], "HeaderBar", ElementControlKind.Button, StateButton,
            ButtonProps(bgToken: null, borderToken: null, fgToken: "TextMuted", hoverFgToken: "NeonCyan", defaultRadius: 3, defaultFontSize: 11)),

        new("CompactToggleButton", "Compact Mode Button", "WINDOW & HEADER", "BUTTON", Monitor,
            "Button#CompactToggleButton", ["CompactToggleButton"], "HeaderBar", ElementControlKind.Button, StateButton,
            ButtonProps(bgToken: null, borderToken: null, fgToken: "TextMuted", hoverFgToken: "NeonCyan", defaultRadius: 3, defaultFontSize: 11)),

        new("CloseButton", "Close Button", "WINDOW & HEADER", "BUTTON", Monitor,
            "Button#CloseButton", ["CloseButton"], "HeaderBar", ElementControlKind.Button, StateButton,
            ButtonProps(bgToken: null, borderToken: null, fgToken: "TextMuted", hoverBgToken: "NeonRed", hoverBorderToken: "NeonRed", hoverFgToken: "TextLight", defaultRadius: 3, defaultFontSize: 11)),

        // ==================== NAVIGATION & UNITS ====================
        new("NavBar", "Navigation Bar", "NAVIGATION & UNITS", "CARD", Monitor,
            "Border#NavBar", ["NavBar", "ConfigNavBar"], "DetailedShell", ElementControlKind.Border, StateNormalOnly,
            CardProps("CyberCardBg", "CyberBorder", 4), SupportsGlow: true),

        new("NavMonitorTab", "Monitor Tab", "NAVIGATION & UNITS", "BUTTON", Monitor,
            "Button#NavMonitorTab", ["NavMonitorTab"], "NavBar", ElementControlKind.Button, StateButton,
            ButtonProps("ControlActiveBg", "NeonCyan", "NeonCyan", "ControlHoverBg", "NeonCyan", "TextLight", "ControlPressedBg", 0, 10)),

        new("NavSyncTab", "Server Sync Tab", "NAVIGATION & UNITS", "BUTTON", Monitor,
            "Button#NavSyncTab", ["NavSyncTab"], "NavBar", ElementControlKind.Button, StateButton,
            ButtonProps(null, null, "TextMuted", "ControlHoverBg", "NeonCyan", "TextLight", "ControlPressedBg", 0, 10)),

        new("NavConfigTab", "Config Tab", "NAVIGATION & UNITS", "BUTTON", Monitor,
            "Button#NavConfigTab", ["NavConfigTab"], "NavBar", ElementControlKind.Button, StateButton,
            ButtonProps(null, null, "TextMuted", "ControlHoverBg", "NeonCyan", "TextLight", "ControlPressedBg", 0, 10)),

        new("NavFeedbackTab", "Feedback Tab", "NAVIGATION & UNITS", "BUTTON", Monitor,
            "Button#NavFeedbackTab", ["NavFeedbackTab"], "NavBar", ElementControlKind.Button, StateButton,
            ButtonProps(null, null, "TextMuted", "ControlHoverBg", "NeonCyan", "TextLight", "ControlPressedBg", 0, 10)),

        new("Unit1Button", "Unit 1 (APRM) Button", "NAVIGATION & UNITS", "BUTTON", Monitor,
            "Button#Unit1Button", ["Unit1Button"], "DetailedShell", ElementControlKind.Button, StateButton,
            ButtonProps("ControlActiveBg", "NeonCyan", "NeonCyan", defaultFontSize: 9.5)),

        new("Unit2Button", "Unit 2 (RTP) Button", "NAVIGATION & UNITS", "BUTTON", Monitor,
            "Button#Unit2Button", ["Unit2Button"], "DetailedShell", ElementControlKind.Button, StateButton,
            ButtonProps("CyberCardBg", "CyberBorder", "NeonCyan", defaultFontSize: 9.5)),

        new("UnitTcrButton", "TCR Button", "NAVIGATION & UNITS", "BUTTON", Monitor,
            "Button#UnitTcrButton", ["UnitTcrButton"], "DetailedShell", ElementControlKind.Button, StateButton,
            ButtonProps("CyberCardBg", "CyberBorder", "NeonCyan", defaultFontSize: 9.5)),

        new("UnitFwpButton", "FWP Button", "NAVIGATION & UNITS", "BUTTON", Monitor,
            "Button#UnitFwpButton", ["UnitFwpButton"], "DetailedShell", ElementControlKind.Button, StateButton,
            ButtonProps("CyberCardBg", "CyberBorder", "NeonCyan", defaultFontSize: 9.5)),

        // ==================== POWER BANNER ====================
        new("PowerBanner", "APRM Power Banner", "POWER BANNER", "CARD", Monitor,
            "Border#PowerBanner", ["PowerBanner"], "DetailedShell", ElementControlKind.Border, StateNormalOnly,
            CardProps("CyberCardBg", "NeonCyan", defaultRadius: 6, dynamicBorder: true,
                dynamicBorderHint: "Follows dynamic reactor power status (cyan/gold/red) unless overridden"),
            SupportsGlow: true),

        new("MainPowerReadout", "Power Readout Text", "POWER BANNER", "TEXT", Monitor,
            "TextBlock#MainPowerReadout", ["MainPowerReadout"], "PowerBanner", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("NeonCyan", 24, dynamicFg: true, dynamicFgHint: "Follows dynamic reactor power status unless overridden")),

        new("MainPowerBar", "Power Progress Bar", "POWER BANNER", "BAR", Monitor,
            "ProgressBar#MainPowerBar", ["MainPowerBar"], "PowerBanner", ElementControlKind.ProgressBar, StateNormalOnly,
            ProgressBarProps("NeonCyan", dynamicFg: true, dynamicFgHint: "Follows dynamic reactor power status unless overridden")),

        new("MainPowerSubtext", "Power Status Subtext", "POWER BANNER", "TEXT", Monitor,
            "TextBlock#MainPowerSubtext", ["MainPowerSubtext"], "PowerBanner", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("TextMuted", 9)),

        // ==================== DEMAND PRESET ====================
        new("DemandPresetCard", "Demand Preset Card", "DEMAND PRESET", "CARD", Monitor,
            "Border#DemandPresetCard", ["DemandPresetCard"], "DetailedShell", ElementControlKind.Border, StateNormalOnly,
            CardProps(), SupportsGlow: true),

        new("DemandPresetLabel", "Demand Preset Label", "DEMAND PRESET", "TEXT", Monitor,
            "TextBlock#DemandPresetLabel", ["DemandPresetLabel"], "DemandPresetCard", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("TextMuted", 9)),

        new("DemandPresetValue", "Demand Preset Value", "DEMAND PRESET", "TEXT", Monitor,
            "TextBlock#DemandPresetValue", ["DemandPresetValue"], "DemandPresetCard", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("NeonCyan", 10)),

        new("DemandPresetSlider", "Demand Preset Slider", "DEMAND PRESET", "SLIDER", Monitor,
            "Slider#DemandPresetSlider", ["DemandPresetSlider"], "DemandPresetCard", ElementControlKind.Slider, StateButton,
            SliderProps()),

        new("PresetTick0", "Preset Tick (0)", "DEMAND PRESET", "BUTTON", Monitor,
            "Button#PresetTick0", ["PresetTick0"], "DemandPresetCard", ElementControlKind.Button, StateButton,
            ButtonProps(null, null, "TextMuted", "ControlHoverBg", null, "NeonCyan", "ControlPressedBg", 3, 8)),

        new("PresetTick300", "Preset Tick (300)", "DEMAND PRESET", "BUTTON", Monitor,
            "Button#PresetTick300", ["PresetTick300"], "DemandPresetCard", ElementControlKind.Button, StateButton,
            ButtonProps(null, null, "TextMuted", "ControlHoverBg", null, "NeonCyan", "ControlPressedBg", 3, 8)),

        new("PresetTick600", "Preset Tick (600)", "DEMAND PRESET", "BUTTON", Monitor,
            "Button#PresetTick600", ["PresetTick600"], "DemandPresetCard", ElementControlKind.Button, StateButton,
            ButtonProps(null, null, "TextMuted", "ControlHoverBg", null, "NeonCyan", "ControlPressedBg", 3, 8)),

        new("PresetTick950", "Preset Tick (950 Active)", "DEMAND PRESET", "BUTTON", Monitor,
            "Button#PresetTick950", ["PresetTick950"], "DemandPresetCard", ElementControlKind.Button, StateButton,
            ButtonProps(null, null, "NeonCyan", "ControlHoverBg", null, "NeonCyan", "ControlPressedBg", 3, 8)),

        new("PresetTick1100", "Preset Tick (1100)", "DEMAND PRESET", "BUTTON", Monitor,
            "Button#PresetTick1100", ["PresetTick1100"], "DemandPresetCard", ElementControlKind.Button, StateButton,
            ButtonProps(null, null, "TextMuted", "ControlHoverBg", null, "NeonCyan", "ControlPressedBg", 3, 8)),

        new("PresetTick1200", "Preset Tick (1200)", "DEMAND PRESET", "BUTTON", Monitor,
            "Button#PresetTick1200", ["PresetTick1200"], "DemandPresetCard", ElementControlKind.Button, StateButton,
            ButtonProps(null, null, "TextMuted", "ControlHoverBg", null, "NeonCyan", "ControlPressedBg", 3, 8)),

        // ==================== METRIC CARDS ====================
        new("DemandInputCard", "Demand Load Card", "METRIC CARDS", "CARD", Monitor,
            "Border#DemandInputCard", ["DemandInputCard"], "DetailedShell", ElementControlKind.Border, StateNormalOnly,
            CardProps(), SupportsGlow: true),

        new("DemandInputLabel", "Demand Load Label", "METRIC CARDS", "TEXT", Monitor,
            "TextBlock#DemandInputLabel", ["DemandInputLabel"], "DemandInputCard", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("TextMuted", 9)),

        new("DemandTextBox", "Demand Input Box", "METRIC CARDS", "INPUT", Monitor,
            "TextBox#DemandTextBox", ["DemandTextBox"], "DemandInputCard", ElementControlKind.TextBox, StateInput,
            InputProps(12)),

        new("DemandMinus50Button", "Demand -50 Button", "METRIC CARDS", "BUTTON", Monitor,
            "Button#DemandMinus50Button", ["DemandMinus50Button"], "DemandInputCard", ElementControlKind.Button, StateButton,
            ButtonProps(defaultFontSize: 9)),

        new("DemandMinus10Button", "Demand -10 Button", "METRIC CARDS", "BUTTON", Monitor,
            "Button#DemandMinus10Button", ["DemandMinus10Button"], "DemandInputCard", ElementControlKind.Button, StateButton,
            ButtonProps(defaultFontSize: 9)),

        new("DemandPlus10Button", "Demand +10 Button", "METRIC CARDS", "BUTTON", Monitor,
            "Button#DemandPlus10Button", ["DemandPlus10Button"], "DemandInputCard", ElementControlKind.Button, StateButton,
            ButtonProps(defaultFontSize: 9)),

        new("DemandPlus50Button", "Demand +50 Button", "METRIC CARDS", "BUTTON", Monitor,
            "Button#DemandPlus50Button", ["DemandPlus50Button"], "DemandInputCard", ElementControlKind.Button, StateButton,
            ButtonProps(defaultFontSize: 9)),

        new("CorePowerCard", "Core Power Card", "METRIC CARDS", "CARD", Monitor,
            "Border#CorePowerCard", ["CorePowerCard"], "DetailedShell", ElementControlKind.Border, StateNormalOnly,
            CardProps(), SupportsGlow: true),

        new("CorePowerLabel", "Core Power Label", "METRIC CARDS", "TEXT", Monitor,
            "TextBlock#CorePowerLabel", ["CorePowerLabel"], "CorePowerCard", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("TextMuted", 9)),

        new("CorePowerTextBox", "Core Power Input Box", "METRIC CARDS", "INPUT", Monitor,
            "TextBox#CorePowerTextBox", ["CorePowerTextBox"], "CorePowerCard", ElementControlKind.TextBox, StateInput,
            InputProps(12)),

        new("CorePowerUnitText", "Core Power % Suffix", "METRIC CARDS", "TEXT", Monitor,
            "TextBlock#CorePowerUnitText", ["CorePowerUnitText"], "CorePowerCard", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("TextMuted", 11)),

        new("GenLoadCard", "Generator Load Card", "METRIC CARDS", "CARD", Monitor,
            "Border#GenLoadCard", ["GenLoadCard"], "DetailedShell", ElementControlKind.Border, StateNormalOnly,
            CardProps(), SupportsGlow: true),

        new("GenLoadLabel", "Generator Load Label", "METRIC CARDS", "TEXT", Monitor,
            "TextBlock#GenLoadLabel", ["GenLoadLabel"], "GenLoadCard", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("TextMuted", 9)),

        new("GenLoadValue", "Generator Load Value", "METRIC CARDS", "TEXT", Monitor,
            "TextBlock#GenLoadValue", ["GenLoadValue"], "GenLoadCard", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("NeonCyan", 13)),

        new("FlowCard", "Feedwater Flow Card", "METRIC CARDS", "CARD", Monitor,
            "Border#FlowCard", ["FlowCard"], "DetailedShell", ElementControlKind.Border, StateNormalOnly,
            CardProps(), SupportsGlow: true),

        new("FlowLabel", "Feedwater Flow Label", "METRIC CARDS", "TEXT", Monitor,
            "TextBlock#FlowLabel", ["FlowLabel"], "FlowCard", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("TextMuted", 9)),

        new("FlowValue", "Feedwater Flow Value", "METRIC CARDS", "TEXT", Monitor,
            "TextBlock#FlowValue", ["FlowValue"], "FlowCard", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("NeonGold", 13)),

        new("DeaeratorValveCard", "Deaerator Valve Card", "METRIC CARDS", "CARD", Monitor,
            "Border#DeaeratorValveCard", ["DeaeratorValveCard"], "DetailedShell", ElementControlKind.Border, StateNormalOnly,
            CardProps(), SupportsGlow: true),

        new("DeaeratorValveLabel", "Deaerator Valve Label", "METRIC CARDS", "TEXT", Monitor,
            "TextBlock#DeaeratorValveLabel", ["DeaeratorValveLabel"], "DeaeratorValveCard", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("TextMuted", 8.5)),

        new("DeaeratorValveValue", "Deaerator Valve Value", "METRIC CARDS", "TEXT", Monitor,
            "TextBlock#DeaeratorValveValue", ["DeaeratorValveValue"], "DeaeratorValveCard", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("NeonGreen", 11.5, dynamicFg: true, dynamicFgHint: "Follows valve / health status unless overridden")),

        new("DeaeratorValveBar", "Deaerator Valve Bar", "METRIC CARDS", "BAR", Monitor,
            "ProgressBar#DeaeratorValveBar", ["DeaeratorValveBar"], "DeaeratorValveCard", ElementControlKind.ProgressBar, StateNormalOnly,
            ProgressBarProps("NeonGreen", dynamicFg: true, dynamicFgHint: "Follows valve / health status unless overridden")),

        new("TurbineValveCard", "Turbine Valve Card", "METRIC CARDS", "CARD", Monitor,
            "Border#TurbineValveCard", ["TurbineValveCard"], "DetailedShell", ElementControlKind.Border, StateNormalOnly,
            CardProps(), SupportsGlow: true),

        new("TurbineValveLabel", "Turbine Valve Label", "METRIC CARDS", "TEXT", Monitor,
            "TextBlock#TurbineValveLabel", ["TurbineValveLabel"], "TurbineValveCard", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("TextMuted", 8.5)),

        new("TurbineValveValue", "Turbine Valve Value", "METRIC CARDS", "TEXT", Monitor,
            "TextBlock#TurbineValveValue", ["TurbineValveValue"], "TurbineValveCard", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("NeonPurple", 11.5)),

        new("TurbineValveBar", "Turbine Valve Bar", "METRIC CARDS", "BAR", Monitor,
            "ProgressBar#TurbineValveBar", ["TurbineValveBar"], "TurbineValveCard", ElementControlKind.ProgressBar, StateNormalOnly,
            ProgressBarProps("NeonPurple")),

        // ==================== STATUS FOOTER ====================
        new("StatusFooterBar", "Status Footer Bar", "STATUS FOOTER", "CARD", Monitor,
            "Border#StatusFooterBar", ["StatusFooterBar"], "DetailedShell", ElementControlKind.Border, StateNormalOnly,
            CardProps("DarkPanelBg", "CyberBorder", 4), SupportsGlow: true),

        new("UpcomingDemandLabel", "Upcoming Demand Label", "STATUS FOOTER", "TEXT", Monitor,
            "TextBlock#UpcomingDemandLabel", ["UpcomingDemandLabel"], "StatusFooterBar", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("TextMuted", 9)),

        new("DtlText", "DTL Countdown Text", "STATUS FOOTER", "TEXT", Monitor,
            "TextBlock#DtlText", ["DtlText"], "StatusFooterBar", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("NeonGold", 11, dynamicFg: true, dynamicFgHint: "Follows server DTL countdown state unless overridden")),

        new("OpenTabletButton", "Open Tablet Button", "STATUS FOOTER", "BUTTON", Monitor,
            "Button#OpenTabletButton", ["OpenTabletButton"], "StatusFooterBar", ElementControlKind.Button, StateButton,
            ButtonProps(defaultFontSize: 9)),

        new("AuxUsageText", "Aux Usage Readout", "STATUS FOOTER", "TEXT", Monitor,
            "TextBlock#AuxUsageText", ["AuxUsageText"], "StatusFooterBar", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("TextMuted", 9, dynamicFg: true, dynamicFgHint: "Follows bottom-right readout colour unless overridden")),

        // ==================== CONFIG & SYNC ====================
        new("ThemeConfigCard", "Theme Selector Card", "CONFIG & SYNC", "CARD", Config,
            "Border#ThemeConfigCard", ["ThemeConfigCard"], "DetailedShell", ElementControlKind.Border, StateNormalOnly,
            CardProps(), SupportsGlow: true),

        new("ThemeManageButton", "Theme Manage Button", "CONFIG & SYNC", "BUTTON", Config,
            "Button#ThemeManageButton", ["ThemeManageButton"], "ThemeConfigCard", ElementControlKind.Button, StateButton,
            ButtonProps("CyberCardBg", "NeonCyan", "NeonCyan", "ControlActiveBg", "NeonCyan", "TextLight", "ControlPressedBg", 4, 10)),

        new("ThemeCombo", "Theme Dropdown Box", "CONFIG & SYNC", "INPUT", Config,
            "ComboBox#ThemeCombo, Border#ThemeCombo", ["ThemeCombo"], "ThemeConfigCard", ElementControlKind.Border, StateNormalOnly,
            CardProps("DarkPanelBg", "CyberBorder", 4)),

        new("ThemeInstallButton", "Theme Install Button", "CONFIG & SYNC", "BUTTON", Config,
            "Button#ThemeInstallButton", ["ThemeInstallButton"], "ThemeConfigCard", ElementControlKind.Button, StateButton,
            ButtonProps(defaultFontSize: 10)),

        new("ThemeReloadButton", "Theme Reload Button", "CONFIG & SYNC", "BUTTON", Config,
            "Button#ThemeReloadButton", ["ThemeReloadButton"], "ThemeConfigCard", ElementControlKind.Button, StateButton,
            ButtonProps(defaultFontSize: 10)),

        new("ThemeTemplateButton", "Theme Template Button", "CONFIG & SYNC", "BUTTON", Config,
            "Button#ThemeTemplateButton", ["ThemeTemplateButton"], "ThemeConfigCard", ElementControlKind.Button, StateButton,
            ButtonProps(defaultFontSize: 10)),

        new("ThemeFolderButton", "Theme Folder Button", "CONFIG & SYNC", "BUTTON", Config,
            "Button#ThemeFolderButton", ["ThemeFolderButton"], "ThemeConfigCard", ElementControlKind.Button, StateButton,
            ButtonProps(defaultFontSize: 10)),

        new("UiScaleCard", "UI Scale Card", "CONFIG & SYNC", "CARD", Config,
            "Border#UiScaleCard", ["UiScaleCard"], "DetailedShell", ElementControlKind.Border, StateNormalOnly,
            CardProps(), SupportsGlow: true),

        new("UiScaleSlider", "UI Scale Slider", "CONFIG & SYNC", "SLIDER", Config,
            "Slider#UiScaleSlider", ["UiScaleSlider"], "UiScaleCard", ElementControlKind.Slider, StateButton,
            SliderProps()),

        new("TooltipsConfigCard", "Tooltips Setting Card", "CONFIG & SYNC", "CARD", Config,
            "Border#TooltipsConfigCard", ["TooltipsConfigCard"], "DetailedShell", ElementControlKind.Border, StateNormalOnly,
            CardProps(), SupportsGlow: true),

        new("TooltipsToggleButton", "Tooltips Toggle Button", "CONFIG & SYNC", "BUTTON", Config,
            "Button#TooltipsToggleButton", ["TooltipsToggleButton"], "TooltipsConfigCard", ElementControlKind.Button, StateButton,
            ButtonProps(fgToken: "NeonGreen", dynamicFg: true, dynamicFgHint: "Follows ON/OFF status colour unless overridden")),

        new("SyncCard", "Server Sync Card", "CONFIG & SYNC", "CARD", Config,
            "Border#SyncConnectionCard, Border#DtlSyncCard, Border#SyncCard", ["SyncCard"], "DetailedShell", ElementControlKind.Border, StateNormalOnly,
            CardProps(), SupportsGlow: true),

        new("SyncConnectButton", "Connect / Sync Button", "CONFIG & SYNC", "BUTTON", Config,
            "Button#SyncConnectButton", ["SyncConnectButton"], "SyncCard", ElementControlKind.Button, StateButton,
            ButtonProps("CyberCardBg", "CyberBorder", "NeonGreen", "ControlHoverBg", "NeonGreen", "TextLight", "ControlPressedBg", 4, 11)),

        new("DtlProgressBar", "Sync DTL Progress Bar", "CONFIG & SYNC", "BAR", Config,
            "ProgressBar#DtlProgressBar", ["DtlProgressBar"], "SyncCard", ElementControlKind.ProgressBar, StateNormalOnly,
            ProgressBarProps("NeonGold")),

        new("CalibrateButton", "Calibrate Button (Gold)", "CONFIG & SYNC", "BUTTON", Config,
            "Button.cyber-gold", ["CalibrateButton"], "SyncCard", ElementControlKind.Button, StateButton,
            ButtonProps("CyberCardBg", "CyberBorder", "NeonGold", "ControlHoverBg", "NeonGold", "TextLight", "ControlPressedBg", 4, 11),
            UsesClassSelector: true),

        new("ResetButton", "Danger / Reset Button (Red)", "CONFIG & SYNC", "BUTTON", Config,
            "Button.cyber-red", ["ResetButton"], "SyncCard", ElementControlKind.Button, StateButton,
            ButtonProps("CyberCardBg", "CyberBorder", "NeonRed", "ControlHoverBg", "NeonRed", "TextLight", "ControlPressedBg", 4, 11),
            UsesClassSelector: true),

        new("SyncErrorButton", "Error State Button", "CONFIG & SYNC", "BUTTON", Config,
            "Button.cyber.error", ["SyncErrorButton"], "SyncCard", ElementControlKind.Button, StateButton,
            ButtonProps("CyberCardBg", "NeonGold", "NeonCyan", "ControlHoverBg", "NeonRed", "NeonRed", "ControlPressedBg", 4, 11),
            UsesClassSelector: true),

        new("SubPanel", "Sub Panels (Global)", "CONFIG & SYNC", "CARD", Config,
            "Border.hud-card.sub-panel", ["SubPanel"], "DetailedShell", ElementControlKind.Border, StateNormalOnly,
            CardProps("DarkPanelBg", "CyberBorder", 4), SupportsGlow: true, UsesClassSelector: true),

        new("MainTextSample", "Body Text Sample", "CONFIG & SYNC", "TEXT", Config,
            "TextBlock#MainTextSample", ["MainTextSample"], "SubPanel", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("TextLight", 11)),

        new("SpecialText", "Special Accent Text", "CONFIG & SYNC", "TEXT", Config,
            "TextBlock#SpecialText", ["SpecialText"], "SubPanel", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("NeonPurple", 11)),

        // ==================== COMPACT OVERLAY ====================
        new("CompactShell", "Compact Pill Shell", "COMPACT OVERLAY", "SHELL", Compact,
            "Border#CompactShell", ["CompactShell"], null, ElementControlKind.Border, StateNormalOnly,
            ShellProps("NeonCyan", 18, 1), SupportsGlow: true, HasBackgroundImageShortcut: true),

        new("CompactDragHandle", "Compact Drag Handle", "COMPACT OVERLAY", "TEXT", Compact,
            "TextBlock#CompactDragHandle", ["CompactDragHandle"], "CompactShell", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("TextMuted", 13)),

        new("CompactUnit1Button", "Compact U1 Button", "COMPACT OVERLAY", "BUTTON", Compact,
            "Button#CompactUnit1Button", ["CompactUnit1Button"], "CompactShell", ElementControlKind.Button, StateButton,
            ButtonProps("ControlActiveBg", "NeonCyan", "NeonCyan", defaultRadius: 3, defaultFontSize: 9.5)),

        new("CompactUnit2Button", "Compact U2 Button", "COMPACT OVERLAY", "BUTTON", Compact,
            "Button#CompactUnit2Button", ["CompactUnit2Button"], "CompactShell", ElementControlKind.Button, StateButton,
            ButtonProps("DarkPanelBg", "CyberBorder", "TextMuted", "ControlHoverBg", "NeonCyan", "NeonCyan", "ControlPressedBg", 3, 9.5)),

        new("CompactTcrButton", "Compact TCR Button", "COMPACT OVERLAY", "BUTTON", Compact,
            "Button#CompactTcrButton", ["CompactTcrButton"], "CompactShell", ElementControlKind.Button, StateButton,
            ButtonProps("DarkPanelBg", "CyberBorder", "TextMuted", "ControlHoverBg", "NeonCyan", "NeonCyan", "ControlPressedBg", 3, 9.5)),

        new("CompactFwpButton", "Compact FWP Button", "COMPACT OVERLAY", "BUTTON", Compact,
            "Button#CompactFwpButton", ["CompactFwpButton"], "CompactShell", ElementControlKind.Button, StateButton,
            ButtonProps("DarkPanelBg", "CyberBorder", "TextMuted", "ControlHoverBg", "NeonCyan", "NeonCyan", "ControlPressedBg", 3, 9.5)),

        new("CompactDemandInput", "Compact Demand Input", "COMPACT OVERLAY", "INPUT", Compact,
            "TextBox#CompactDemandInput", ["CompactDemandInput"], "CompactShell", ElementControlKind.TextBox, StateInput,
            InputProps(11)),

        new("CompactPrimaryValue", "Compact Power Readout", "COMPACT OVERLAY", "TEXT", Compact,
            "TextBlock#CompactPrimaryValue", ["CompactPrimaryValue"], "CompactShell", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("NeonGreen", 10, dynamicFg: true, dynamicFgHint: "Follows compact power status colour unless overridden")),

        new("CompactFlowValue", "Compact Flow Readout", "COMPACT OVERLAY", "TEXT", Compact,
            "TextBlock#CompactFlowValue", ["CompactFlowValue"], "CompactShell", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("TextMuted", 8, dynamicFg: true, dynamicFgHint: "Follows compact flow colour unless overridden")),

        new("CompactLoadValue", "Compact Load Readout", "COMPACT OVERLAY", "TEXT", Compact,
            "TextBlock#CompactLoadValue", ["CompactLoadValue"], "CompactShell", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("NeonCyan", 10, dynamicFg: true, dynamicFgHint: "Follows compact load colour unless overridden")),

        new("CompactSubLoadValue", "Compact Aux Readout", "COMPACT OVERLAY", "TEXT", Compact,
            "TextBlock#CompactSubLoadValue", ["CompactSubLoadValue"], "CompactShell", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("TextMuted", 8, dynamicFg: true, dynamicFgHint: "Follows compact aux colour unless overridden")),

        new("CompactCounterButton", "Compact Counter Button", "COMPACT OVERLAY", "BUTTON", Compact,
            "Button#CompactCounterButton", ["CompactCounterButton"], "CompactShell", ElementControlKind.Button, StateButton,
            ButtonProps("CyberCardBg", "CyberBorder", "NeonGold", defaultFontSize: 10)),

        new("CompactCounterText", "Compact Counter Text", "COMPACT OVERLAY", "TEXT", Compact,
            "TextBlock#CompactCounterText", ["CompactCounterText"], "CompactCounterButton", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("NeonGold", 10, dynamicFg: true, dynamicFgHint: "Follows DTL countdown state unless overridden")),

        new("CompactExpandButton", "Compact Expand Button", "COMPACT OVERLAY", "BUTTON", Compact,
            "Button#CompactExpandButton", ["CompactExpandButton"], "CompactShell", ElementControlKind.Button, StateButton,
            ButtonProps(null, null, "TextMuted", "ControlHoverBg", null, "NeonCyan", "ControlPressedBg", 3, 11)),

        new("CompactCloseButton", "Compact Close Button", "COMPACT OVERLAY", "BUTTON", Compact,
            "Button#CompactCloseButton", ["CompactCloseButton"], "CompactShell", ElementControlKind.Button, StateButton,
            ButtonProps(null, null, "TextMuted", "NeonRed", "NeonRed", "TextLight", "ControlPressedBg", 3, 10)),

        new("TooltipSample", "Hover Tooltip Box", "COMPACT OVERLAY", "TOOLTIP", Compact,
            "ToolTip, Border#TooltipSample", ["TooltipSample"], null, ElementControlKind.Border, StateNormalOnly,
            CardProps("TooltipBg", "TooltipBorder", 6), SupportsGlow: true, UsesClassSelector: true),

        new("TooltipTitle", "Tooltip Heading", "COMPACT OVERLAY", "TEXT", Compact,
            "TextBlock#TooltipTitle", ["TooltipTitle"], "TooltipSample", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("NeonCyan", 10)),

        new("TooltipBody", "Tooltip Body Text", "COMPACT OVERLAY", "TEXT", Compact,
            "ToolTip TextBlock, TextBlock#TooltipBody", ["TooltipBody"], "TooltipSample", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("TooltipBodyBrush", 9.5), UsesClassSelector: true),

        // ==================== OPERATOR TABLET ====================
        new("TabletShell", "Operator Tablet Shell", "OPERATOR TABLET", "SHELL", Tablet,
            "Border.tablet-shell", ["TabletShell"], null, ElementControlKind.Border, StateNormalOnly,
            ShellProps("CyberBorderGlow", 8, 1), SupportsGlow: true, UsesClassSelector: true, HasBackgroundImageShortcut: true),

        new("TabletHeaderBar", "Tablet Header Bar", "OPERATOR TABLET", "HEADER", Tablet,
            "Border#TabletHeaderBar", ["TabletHeaderBar"], "TabletShell", ElementControlKind.Border, StateNormalOnly,
            CardProps("CyberHeaderBg", "CyberBorder", 0)),

        new("TabletTitle", "Tablet Title", "OPERATOR TABLET", "TEXT", Tablet,
            "TextBlock#TabletTitle", ["TabletTitle"], "TabletHeaderBar", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("NeonCyan", 11)),

        new("TabletNavBar", "Tablet Navigation Bar", "OPERATOR TABLET", "CARD", Tablet,
            "Border#TabletNavBar", ["TabletNavBar"], "TabletShell", ElementControlKind.Border, StateNormalOnly,
            CardProps(), SupportsGlow: true),

        new("TabletNavU1", "Tablet Unit 01 Tab", "OPERATOR TABLET", "BUTTON", Tablet,
            "Button#TabletNavU1", ["TabletNavU1"], "TabletNavBar", ElementControlKind.Button, StateButton,
            ButtonProps("ControlActiveBg", "NeonCyan", "NeonCyan", "ControlHoverBg", "NeonCyan", "TextLight", "ControlPressedBg", 0, 10)),

        new("TabletNavU2", "Tablet Unit 02 Tab", "OPERATOR TABLET", "BUTTON", Tablet,
            "Button#TabletNavU2", ["TabletNavU2"], "TabletNavBar", ElementControlKind.Button, StateButton,
            ButtonProps(null, null, "TextMuted", "ControlHoverBg", "NeonCyan", "TextLight", "ControlPressedBg", 0, 10)),

        new("TabletNavMisc", "Tablet Misc Tab", "OPERATOR TABLET", "BUTTON", Tablet,
            "Button#TabletNavMisc", ["TabletNavMisc"], "TabletNavBar", ElementControlKind.Button, StateButton,
            ButtonProps(null, null, "TextMuted", "ControlHoverBg", "NeonCyan", "TextLight", "ControlPressedBg", 0, 10)),

        new("TabletNavConfig", "Tablet Config Tab", "OPERATOR TABLET", "BUTTON", Tablet,
            "Button#TabletNavConfig", ["TabletNavConfig"], "TabletNavBar", ElementControlKind.Button, StateButton,
            ButtonProps(null, null, "TextMuted", "ControlHoverBg", "NeonCyan", "TextLight", "ControlPressedBg", 0, 10)),

        new("TabletSearchBox", "Tablet Search Input", "OPERATOR TABLET", "INPUT", Tablet,
            "TextBox#TabletSearchBox", ["TabletSearchBox"], "TabletShell", ElementControlKind.TextBox, StateInput,
            InputProps(11, "DarkPanelBg")),

        new("TabletSectionHeader", "Tablet Section Header", "OPERATOR TABLET", "TEXT", Tablet,
            "TextBlock.cyber-head", ["TabletSectionHeader"], "TabletShell", ElementControlKind.TextBlock, StateNormalOnly,
            TextProps("TextMuted", 10), UsesClassSelector: true),

        new("TabletDataRow", "Tablet Data Rows", "OPERATOR TABLET", "CARD", Tablet,
            "Border.cyber-data-row", ["TabletDataRow1", "TabletDataRow2", "TabletDataRow3", "TabletDataRow4"],
            "TabletShell", ElementControlKind.Border, StateHoverable,
            CardProps("CyberCardBg", "CyberBorder", 4, hoverable: true), SupportsGlow: true, UsesClassSelector: true),

        new("TabletStatusPill", "Status Pills (Global)", "OPERATOR TABLET", "BADGE", Tablet,
            "Border.status-pill", ["TabletSyncPill", "TabletDtlPill"], "TabletShell", ElementControlKind.Border, StateNormalOnly,
            CardProps("DarkPanelBg", "CyberBorder", 3), UsesClassSelector: true),
    ];

    public static readonly IReadOnlyDictionary<string, ElementDefinition> ById =
        All.ToDictionary(e => e.Id, StringComparer.Ordinal);

    public static readonly IReadOnlyDictionary<string, ElementDefinition> ByPreviewControlName =
        All.SelectMany(e => e.PreviewControlNames.Select(n => (Name: n, Def: e)))
            .ToDictionary(x => x.Name, x => x.Def, StringComparer.Ordinal);

    public static bool TryGetByPreviewControlName(string? name, out ElementDefinition def)
    {
        if (!string.IsNullOrEmpty(name) && ByPreviewControlName.TryGetValue(name, out var found))
        {
            def = found;
            return true;
        }
        def = null!;
        return false;
    }

    /// <summary>Returns the ancestor chain from root down to <paramref name="elementId"/> (inclusive).</summary>
    public static IReadOnlyList<ElementDefinition> GetAncestors(string elementId)
    {
        var chain = new List<ElementDefinition>();
        var visited = new HashSet<string>(StringComparer.Ordinal);
        string? cursor = elementId;
        while (cursor != null && visited.Add(cursor) && ById.TryGetValue(cursor, out var def))
        {
            chain.Add(def);
            cursor = def.ParentId;
        }
        chain.Reverse();
        return chain;
    }
}
