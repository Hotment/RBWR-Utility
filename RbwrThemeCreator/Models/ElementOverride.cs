using Avalonia.Media;

namespace RbwrThemeCreator.Models;

/// <summary>Interactive visual state previewed or overridden on an element.</summary>
public enum ElementVisualState
{
    Normal = 0,
    Hover = 1,
    Pressed = 2,
    Focus = 3,
}

/// <summary>Individual visual properties that can be overridden per element.</summary>
public enum ElementPropertyKind
{
    // Base brushes
    Background,
    BorderBrush,
    Foreground,

    // Interactive state brushes
    HoverBackground,
    HoverBorderBrush,
    HoverForeground,
    PressedBackground,
    PressedBorderBrush,
    PressedForeground,
    FocusBackground,
    FocusBorderBrush,

    // Slider parts
    SliderTrack,
    SliderValueFill,
    SliderThumb,

    // Scalar geometry / typography
    CornerRadius,
    BorderThickness,
    Opacity,
    FontSize,

    // Effects
    Glow,
}

/// <summary>
/// Per-element brush override: solid colour (with optional opacity), a multi-stop linear gradient,
/// or a bundled image asset (<c>assets/&lt;ImageFile&gt;</c>).
/// </summary>
public sealed record ElementBrushValue(
    Color Color,
    double Opacity = 1.0,
    GradientSpec? Gradient = null,
    string? ImageFile = null,
    string ImageStretch = "UniformToFill")
{
    public bool IsImage => !string.IsNullOrWhiteSpace(ImageFile);

    public Color Representative => Gradient == null ? Color : GradientSpec.Average(Color, Gradient);

    public static ElementBrushValue FromToken(TokenValue token) =>
        new(token.Color, token.Opacity, token.Gradient);

    public static ElementBrushValue FromImage(string fileName, double opacity = 1.0, string stretch = "UniformToFill", Color? fallbackColor = null) =>
        new(fallbackColor ?? Color.Parse("#141f33"), opacity, null, fileName, string.IsNullOrWhiteSpace(stretch) ? "UniformToFill" : stretch);
}

/// <summary>
/// Per-element style overrides for a single element in <see cref="ElementCatalog"/>.
/// Null properties inherit from the shared theme token / base overlay style.
/// </summary>
public sealed class ElementOverride
{
    public ElementBrushValue? Background { get; set; }
    public ElementBrushValue? BorderBrush { get; set; }
    public ElementBrushValue? Foreground { get; set; }

    public ElementBrushValue? HoverBackground { get; set; }
    public ElementBrushValue? HoverBorderBrush { get; set; }
    public ElementBrushValue? HoverForeground { get; set; }

    public ElementBrushValue? PressedBackground { get; set; }
    public ElementBrushValue? PressedBorderBrush { get; set; }
    public ElementBrushValue? PressedForeground { get; set; }

    public ElementBrushValue? FocusBackground { get; set; }
    public ElementBrushValue? FocusBorderBrush { get; set; }

    public ElementBrushValue? SliderTrack { get; set; }
    public ElementBrushValue? SliderValueFill { get; set; }
    public ElementBrushValue? SliderThumb { get; set; }

    public double? CornerRadius { get; set; }
    public double? BorderThickness { get; set; }
    public double? Opacity { get; set; }
    public double? FontSize { get; set; }

    public bool? GlowEnabled { get; set; }
    public Color? GlowColor { get; set; }
    public double? GlowBlur { get; set; }

    public static readonly IReadOnlyList<ElementPropertyKind> AllBrushKinds =
    [
        ElementPropertyKind.Background,
        ElementPropertyKind.BorderBrush,
        ElementPropertyKind.Foreground,
        ElementPropertyKind.HoverBackground,
        ElementPropertyKind.HoverBorderBrush,
        ElementPropertyKind.HoverForeground,
        ElementPropertyKind.PressedBackground,
        ElementPropertyKind.PressedBorderBrush,
        ElementPropertyKind.PressedForeground,
        ElementPropertyKind.FocusBackground,
        ElementPropertyKind.FocusBorderBrush,
        ElementPropertyKind.SliderTrack,
        ElementPropertyKind.SliderValueFill,
        ElementPropertyKind.SliderThumb,
    ];

    public ElementBrushValue? GetBrush(ElementPropertyKind kind) => kind switch
    {
        ElementPropertyKind.Background => Background,
        ElementPropertyKind.BorderBrush => BorderBrush,
        ElementPropertyKind.Foreground => Foreground,
        ElementPropertyKind.HoverBackground => HoverBackground,
        ElementPropertyKind.HoverBorderBrush => HoverBorderBrush,
        ElementPropertyKind.HoverForeground => HoverForeground,
        ElementPropertyKind.PressedBackground => PressedBackground,
        ElementPropertyKind.PressedBorderBrush => PressedBorderBrush,
        ElementPropertyKind.PressedForeground => PressedForeground,
        ElementPropertyKind.FocusBackground => FocusBackground,
        ElementPropertyKind.FocusBorderBrush => FocusBorderBrush,
        ElementPropertyKind.SliderTrack => SliderTrack,
        ElementPropertyKind.SliderValueFill => SliderValueFill,
        ElementPropertyKind.SliderThumb => SliderThumb,
        _ => null,
    };

    public void SetBrush(ElementPropertyKind kind, ElementBrushValue? value)
    {
        switch (kind)
        {
            case ElementPropertyKind.Background: Background = value; break;
            case ElementPropertyKind.BorderBrush: BorderBrush = value; break;
            case ElementPropertyKind.Foreground: Foreground = value; break;
            case ElementPropertyKind.HoverBackground: HoverBackground = value; break;
            case ElementPropertyKind.HoverBorderBrush: HoverBorderBrush = value; break;
            case ElementPropertyKind.HoverForeground: HoverForeground = value; break;
            case ElementPropertyKind.PressedBackground: PressedBackground = value; break;
            case ElementPropertyKind.PressedBorderBrush: PressedBorderBrush = value; break;
            case ElementPropertyKind.PressedForeground: PressedForeground = value; break;
            case ElementPropertyKind.FocusBackground: FocusBackground = value; break;
            case ElementPropertyKind.FocusBorderBrush: FocusBorderBrush = value; break;
            case ElementPropertyKind.SliderTrack: SliderTrack = value; break;
            case ElementPropertyKind.SliderValueFill: SliderValueFill = value; break;
            case ElementPropertyKind.SliderThumb: SliderThumb = value; break;
        }
    }

    public double? GetScalar(ElementPropertyKind kind) => kind switch
    {
        ElementPropertyKind.CornerRadius => CornerRadius,
        ElementPropertyKind.BorderThickness => BorderThickness,
        ElementPropertyKind.Opacity => Opacity,
        ElementPropertyKind.FontSize => FontSize,
        _ => null,
    };

    public void SetScalar(ElementPropertyKind kind, double? value)
    {
        switch (kind)
        {
            case ElementPropertyKind.CornerRadius: CornerRadius = value; break;
            case ElementPropertyKind.BorderThickness: BorderThickness = value; break;
            case ElementPropertyKind.Opacity: Opacity = value; break;
            case ElementPropertyKind.FontSize: FontSize = value; break;
        }
    }

    public bool HasGlowOverride => GlowEnabled.HasValue;

    public int ActiveOverrideCount
    {
        get
        {
            int count = 0;
            foreach (var kind in AllBrushKinds)
            {
                if (GetBrush(kind) != null) count++;
            }
            if (CornerRadius.HasValue) count++;
            if (BorderThickness.HasValue) count++;
            if (Opacity.HasValue) count++;
            if (FontSize.HasValue) count++;
            if (GlowEnabled.HasValue) count++;
            return count;
        }
    }

    public bool IsEmpty => ActiveOverrideCount == 0;

    public ElementOverride Clone() => (ElementOverride)MemberwiseClone();
}
