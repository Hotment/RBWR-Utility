using System.Globalization;
using System.Security;
using System.Text;
using RbwrThemeCreator.Models;

namespace RbwrThemeCreator.Services;

/// <summary>
/// Turns a <see cref="ThemeState"/> into the theme.axaml format the overlay's ThemeService loads.
/// Generated sections are wrapped in "@creator:" marker comments so the importer can read them back.
/// </summary>
public static class ThemeXamlGenerator
{
    public const string ShapeBegin = "<!-- @creator:shape-begin -->";
    public const string ShapeEnd = "<!-- @creator:shape-end -->";
    public const string AprmBoxBegin = "<!-- @creator:aprm-box-begin -->";
    public const string AprmBoxEnd = "<!-- @creator:aprm-box-end -->";
    public const string AprmBoxBorderKey = "PowerBannerBorder";
    public const string AprmBoxTextKey = "PowerBannerText";
    public const string AprmBoxBarKey = "PowerBannerBar";
    public const string ResourcesBegin = "<!-- @creator:custom-resources-begin -->";
    public const string ResourcesEnd = "<!-- @creator:custom-resources-end -->";
    public const string CustomBegin = "<!-- @creator:custom-begin -->";
    public const string CustomEnd = "<!-- @creator:custom-end -->";
    public const string TokenAnimationsBegin = "<!-- @creator:token-animations-begin -->";
    public const string TokenAnimationsEnd = "<!-- @creator:token-animations-end -->";
    /// <summary>Prefix of the comment that stores the animated tokens as JSON (read back by the importer).</summary>
    public const string TokenAnimationsPrefix = "@creator:token-animations ";
    public const string ElementResourcesBegin = "<!-- @creator:element-resources-begin -->";
    public const string ElementResourcesEnd = "<!-- @creator:element-resources-end -->";
    public const string ElementOverridesBegin = "<!-- @creator:element-overrides-begin -->";
    public const string ElementOverridesEnd = "<!-- @creator:element-overrides-end -->";
    /// <summary>Prefix of the comment that stores per-element overrides as JSON (read back by the importer).</summary>
    public const string ElementOverridesPrefix = "@creator:element-overrides ";
    public static string ElementResourceKey(string elementId, ElementPropertyKind kind) => $"El_{elementId}_{kind}";
    /// <summary>
    /// Section of an earlier development build ("Animated colours" card). No longer written; the importer
    /// still removes it so such themes open cleanly.
    /// </summary>
    public const string AnimationBegin = "<!-- @creator:animation-begin -->";
    public const string AnimationEnd = "<!-- @creator:animation-end -->";

    private const string BackgroundToken = "CyberMainBg";

    public static string Generate(ThemeState state)
    {
        var sb = new StringBuilder();
        var m = state.Manifest;

        sb.AppendLine("<Styles xmlns=\"https://github.com/avaloniaui\"");
        sb.AppendLine("        xmlns:x=\"http://schemas.microsoft.com/winfx/2006/xaml\">");
        sb.AppendLine();
        sb.AppendLine("    <!--");
        sb.AppendLine($"      {CommentSafe(m.Name)} v{CommentSafe(m.Version)}{(string.IsNullOrWhiteSpace(m.Author) ? "" : " by " + CommentSafe(m.Author))}");
        sb.AppendLine("      Generated with RBWR Theme Creator. You can reopen this folder in the creator,");
        sb.AppendLine("      or edit by hand: keep the @creator markers so the creator can read your changes back.");
        sb.AppendLine("    -->");
        sb.AppendLine();

        // ---------- Resources ----------
        sb.AppendLine("    <Styles.Resources>");
        sb.AppendLine($"        <FontFamily x:Key=\"{TokenCatalog.FontKey}\">{Escape(state.FontFamily)}</FontFamily>");
        sb.AppendLine($"        <FontFamily x:Key=\"{TokenCatalog.MonoFontKey}\">{Escape(state.MonoFontFamily)}</FontFamily>");
        sb.AppendLine();

        foreach (var def in TokenCatalog.Tokens.Where(t => t.MirrorColorKey != null))
        {
            var value = GetToken(state, def.Key);
            sb.AppendLine($"        <Color x:Key=\"{def.MirrorColorKey}\">{ColorUtil.ToHex(value.Representative)}</Color>");
        }
        sb.AppendLine();

        string? currentGroup = null;
        foreach (var def in TokenCatalog.Tokens)
        {
            if (currentGroup != null && currentGroup != def.Group)
                sb.AppendLine();
            currentGroup = def.Group;

            var value = GetToken(state, def.Key);

            if (def.Key == BackgroundToken && state.BackgroundImage is { FileName.Length: > 0 } bg)
            {
                sb.AppendLine($"        <ImageBrush x:Key=\"{BackgroundToken}\" Source=\"assets/{Escape(bg.FileName)}\" Stretch=\"{bg.Stretch}\" Opacity=\"{Num(bg.Opacity)}\" />");
                continue;
            }

            double op = double.IsFinite(value.Opacity) ? Math.Clamp(value.Opacity, 0, 1) : 1;
            string opacity = op < 0.999 ? $" Opacity=\"{Num(op)}\"" : string.Empty;

            if (value.Gradient is { } g && def.SupportsGradient)
            {
                var (sx, sy, ex, ey) = g.Points();
                sb.AppendLine($"        <LinearGradientBrush x:Key=\"{def.Key}\" StartPoint=\"{Num(sx)}%,{Num(sy)}%\" EndPoint=\"{Num(ex)}%,{Num(ey)}%\"{opacity}>");
                foreach (var (offset, color) in g.Stops(value.Color))
                    sb.AppendLine($"            <GradientStop Offset=\"{Num(offset)}\" Color=\"{ColorUtil.ToHex(color)}\" />");
                sb.AppendLine("        </LinearGradientBrush>");
                continue;
            }

            sb.AppendLine($"        <SolidColorBrush x:Key=\"{def.Key}\" Color=\"{ColorUtil.ToHex(value.Color)}\"{opacity} />");
        }

        if (state.AprmBox.Enabled)
        {
            sb.AppendLine();
            sb.AppendLine($"        <SolidColorBrush x:Key=\"{AprmBoxBorderKey}\" Color=\"{ColorUtil.ToHex(state.AprmBox.BorderColor)}\" />");
            sb.AppendLine($"        <SolidColorBrush x:Key=\"{AprmBoxTextKey}\" Color=\"{ColorUtil.ToHex(state.AprmBox.TextColor)}\" />");
            sb.AppendLine($"        <SolidColorBrush x:Key=\"{AprmBoxBarKey}\" Color=\"{ColorUtil.ToHex(state.AprmBox.BarColor)}\" />");
        }

        sb.AppendLine();
        sb.AppendLine("        " + ElementResourcesBegin);
        AppendElementOverrideResources(sb, state);
        sb.AppendLine("        " + ElementResourcesEnd);

        sb.AppendLine();
        sb.AppendLine("        " + ResourcesBegin);
        if (!string.IsNullOrWhiteSpace(state.CustomResources))
            sb.AppendLine(Indent(state.CustomResources.Trim('\r', '\n'), 8));
        sb.AppendLine("        " + ResourcesEnd);
        sb.AppendLine("    </Styles.Resources>");
        sb.AppendLine();

        // ---------- APRM power box independent override ----------
        sb.AppendLine("    " + AprmBoxBegin);
        if (state.AprmBox.Enabled)
        {
            sb.AppendLine("    <Style Selector=\"Border#PowerBanner\">");
            sb.AppendLine($"        <Setter Property=\"BorderBrush\" Value=\"{{DynamicResource {AprmBoxBorderKey}}}\" />");
            sb.AppendLine("    </Style>");
            sb.AppendLine("    <Style Selector=\"TextBlock#MainPowerReadout\">");
            sb.AppendLine($"        <Setter Property=\"Foreground\" Value=\"{{DynamicResource {AprmBoxTextKey}}}\" />");
            sb.AppendLine("    </Style>");
            sb.AppendLine("    <Style Selector=\"ProgressBar#MainPowerBar\">");
            sb.AppendLine($"        <Setter Property=\"Foreground\" Value=\"{{DynamicResource {AprmBoxBarKey}}}\" />");
            sb.AppendLine("    </Style>");
        }
        sb.AppendLine("    " + AprmBoxEnd);
        sb.AppendLine();

        // ---------- Custom styles ----------
        sb.AppendLine("    " + CustomBegin);
        if (!string.IsNullOrWhiteSpace(state.CustomStyles))
            sb.AppendLine(Indent(state.CustomStyles.Trim('\r', '\n'), 4));
        sb.AppendLine("    " + CustomEnd);
        sb.AppendLine();
        // ---------- Shape (last, so the sliders win over custom styles when enabled) ----------
        sb.AppendLine("    " + ShapeBegin);
        if (state.Shape.Enabled)
        {
            var s = state.Shape;
            sb.AppendLine("    <Style Selector=\"Border.overlay-shell\">");
            sb.AppendLine($"        <Setter Property=\"CornerRadius\" Value=\"{Num(s.ShellCornerRadius)}\" />");
            sb.AppendLine($"        <Setter Property=\"BorderThickness\" Value=\"{Num(s.ShellBorderThickness)}\" />");
            if (s.ShellGlow)
            {
                var glow = GetToken(state, "CyberBorderGlow").Representative;
                var glowColor = Avalonia.Media.Color.FromArgb(0x88, glow.R, glow.G, glow.B);
                sb.AppendLine($"        <Setter Property=\"BoxShadow\" Value=\"0 0 {Num(s.ShellGlowBlur)} 0 {ColorUtil.ToHex(glowColor)}\" />");
            }
            sb.AppendLine("    </Style>");
            sb.AppendLine("    <Style Selector=\"Border.compact-shell\">");
            sb.AppendLine($"        <Setter Property=\"CornerRadius\" Value=\"{Num(s.CompactCornerRadius)}\" />");
            sb.AppendLine("    </Style>");
            sb.AppendLine("    <Style Selector=\"Border.hud-card, Border.hud-footer\">");
            sb.AppendLine($"        <Setter Property=\"CornerRadius\" Value=\"{Num(s.CardCornerRadius)}\" />");
            sb.AppendLine("    </Style>");
            sb.AppendLine("    <Style Selector=\"Button.cyber, Button.cyber-blue, Button.cyber-green, Button.cyber-gold, Button.cyber-red, TextBox.cyber, ComboBox.cyber\">");
            sb.AppendLine($"        <Setter Property=\"CornerRadius\" Value=\"{Num(s.ButtonCornerRadius)}\" />");
            sb.AppendLine("    </Style>");
        }
        sb.AppendLine("    " + ShapeEnd);
        sb.AppendLine();

        // ---------- Animated colour tokens (ANIMATE on a colour row) ----------
        sb.AppendLine("    " + TokenAnimationsBegin);
        AppendTokenAnimations(sb, state);
        sb.AppendLine("    " + TokenAnimationsEnd);
        sb.AppendLine();

        // ---------- Per-element overrides (last, so single-element overrides win over tokens, shapes & animations) ----------
        sb.AppendLine("    " + ElementOverridesBegin);
        AppendElementOverrides(sb, state);
        sb.AppendLine("    " + ElementOverridesEnd);
        sb.AppendLine();

        sb.AppendLine("</Styles>");
        return sb.ToString();
    }

    public sealed record ElementBrushJson(
        string Color,
        double Opacity = 1.0,
        string[]? Gradient = null,
        double Angle = 90,
        double[]? Offsets = null,
        string? ImageFile = null,
        string? ImageStretch = null);

    public sealed class ElementOverrideJson
    {
        public Dictionary<string, ElementBrushJson>? Brushes { get; set; }
        public double? CornerRadius { get; set; }
        public double? BorderThickness { get; set; }
        public double? Opacity { get; set; }
        public double? FontSize { get; set; }
        public bool? GlowEnabled { get; set; }
        public string? GlowColor { get; set; }
        public double? GlowBlur { get; set; }
    }

    private static IEnumerable<(ElementDefinition Def, ElementOverride Override)> OrderedElementOverrides(ThemeState state)
    {
        if (state.ElementOverrides.Count == 0) yield break;
        foreach (var def in ElementCatalog.All)
        {
            if (state.ElementOverrides.TryGetValue(def.Id, out var ov) && !ov.IsEmpty)
                yield return (def, ov);
        }
    }

    private static void AppendBrushResource(StringBuilder sb, string indent, string key, ElementBrushValue value)
    {
        double op = double.IsFinite(value.Opacity) ? Math.Clamp(value.Opacity, 0, 1) : 1;
        string opacity = op < 0.999 ? $" Opacity=\"{Num(op)}\"" : string.Empty;

        if (value.IsImage)
        {
            string stretch = string.IsNullOrWhiteSpace(value.ImageStretch) ? "UniformToFill" : value.ImageStretch;
            sb.AppendLine($"{indent}<ImageBrush x:Key=\"{key}\" Source=\"assets/{Escape(value.ImageFile)}\" Stretch=\"{Escape(stretch)}\"{opacity} />");
        }
        else if (value.Gradient is { } g)
        {
            var (sx, sy, ex, ey) = g.Points();
            sb.AppendLine($"{indent}<LinearGradientBrush x:Key=\"{key}\" StartPoint=\"{Num(sx)}%,{Num(sy)}%\" EndPoint=\"{Num(ex)}%,{Num(ey)}%\"{opacity}>");
            foreach (var (offset, color) in g.Stops(value.Color))
                sb.AppendLine($"{indent}    <GradientStop Offset=\"{Num(offset)}\" Color=\"{ColorUtil.ToHex(color)}\" />");
            sb.AppendLine($"{indent}</LinearGradientBrush>");
        }
        else
        {
            sb.AppendLine($"{indent}<SolidColorBrush x:Key=\"{key}\" Color=\"{ColorUtil.ToHex(value.Color)}\"{opacity} />");
        }
    }

    private static void AppendElementOverrideResources(StringBuilder sb, ThemeState state)
    {
        foreach (var (def, ov) in OrderedElementOverrides(state))
        {
            foreach (var kind in ElementOverride.AllBrushKinds)
            {
                if (ov.GetBrush(kind) is { } brush)
                    AppendBrushResource(sb, "        ", ElementResourceKey(def.Id, kind), brush);
            }
        }
    }

    private static void AppendElementOverrides(StringBuilder sb, ThemeState state)
    {
        var items = OrderedElementOverrides(state).ToList();
        if (items.Count == 0) return;

        var jsonMap = new Dictionary<string, ElementOverrideJson>(StringComparer.Ordinal);
        foreach (var (def, ov) in items)
        {
            var brushes = new Dictionary<string, ElementBrushJson>(StringComparer.Ordinal);
            foreach (var kind in ElementOverride.AllBrushKinds)
            {
                if (ov.GetBrush(kind) is not { } b) continue;
                brushes[kind.ToString()] = new ElementBrushJson(
                    ColorUtil.ToHex(b.Color),
                    Math.Round(Math.Clamp(b.Opacity, 0, 1), 3),
                    b.IsImage ? null : b.Gradient?.SafeColors(b.Color).Select(ColorUtil.ToHex).ToArray(),
                    b.IsImage ? 90 : (b.Gradient?.SafeAngle ?? 90),
                    b.IsImage ? null : b.Gradient?.Offsets?.ToArray(),
                    b.IsImage ? b.ImageFile : null,
                    b.IsImage ? b.ImageStretch : null);
            }

            jsonMap[def.Id] = new ElementOverrideJson
            {
                Brushes = brushes.Count > 0 ? brushes : null,
                CornerRadius = ov.CornerRadius,
                BorderThickness = ov.BorderThickness,
                Opacity = ov.Opacity,
                FontSize = ov.FontSize,
                GlowEnabled = ov.GlowEnabled,
                GlowColor = ov.GlowColor is { } gc ? ColorUtil.ToHex(gc) : null,
                GlowBlur = ov.GlowBlur,
            };
        }

        var jsonOpts = new System.Text.Json.JsonSerializerOptions { DefaultIgnoreCondition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull };
        sb.AppendLine($"    <!-- {ElementOverridesPrefix}{CommentSafe(System.Text.Json.JsonSerializer.Serialize(jsonMap, jsonOpts))} -->");

        foreach (var (def, ov) in items)
        {
            string baseSel = def.UsesClassSelector ? SkipThemeCards(def.Selector) : RewriteHashToNameAttr(def.Selector);
            AppendElementOverrideStyles(sb, def, ov, baseSel);
        }
    }

    private static string RewriteHashToNameAttr(string selector)
    {
        int hash = selector.IndexOf('#');
        if (hash <= 0) return selector;
        int end = hash + 1;
        while (end < selector.Length && (char.IsLetterOrDigit(selector[end]) || selector[end] == '_'))
            end++;
        string name = selector[(hash + 1)..end];
        return $"{selector[..hash]}[Name={name}]{selector[end..]}";
    }

    private static void AppendElementOverrideStyles(StringBuilder sb, ElementDefinition def, ElementOverride ov, string baseSel)
    {
        // 1. Base / Normal state setters
        var baseSetters = new List<(string Prop, string Val)>();
        if (ov.Background != null) baseSetters.Add(("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.Background)}}}"));
        if (ov.BorderBrush != null) baseSetters.Add(("BorderBrush", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.BorderBrush)}}}"));
        if (ov.Foreground != null) baseSetters.Add(("Foreground", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.Foreground)}}}"));
        if (def.ControlKind == ElementControlKind.Slider)
        {
            if (ov.SliderTrack != null) baseSetters.Add(("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.SliderTrack)}}}"));
            if (ov.SliderValueFill != null) baseSetters.Add(("Foreground", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.SliderValueFill)}}}"));
        }
        if (ov.CornerRadius is { } cr) baseSetters.Add(("CornerRadius", Num(cr)));
        if (ov.BorderThickness is { } bt) baseSetters.Add(("BorderThickness", Num(bt)));
        if (ov.Opacity is { } op) baseSetters.Add(("Opacity", Num(Math.Clamp(op, 0.05, 1.0))));
        if (ov.FontSize is { } fs) baseSetters.Add(("FontSize", Num(Math.Clamp(fs, 6, 48))));
        if (ov.GlowEnabled is { } glowOn)
        {
            if (glowOn)
            {
                var gc = ov.GlowColor ?? Avalonia.Media.Color.Parse("#00f0ff");
                var shadowColor = Avalonia.Media.Color.FromArgb(gc.A == 255 ? (byte)0x88 : gc.A, gc.R, gc.G, gc.B);
                double blur = Math.Clamp(ov.GlowBlur ?? 14, 1, 60);
                baseSetters.Add(("BoxShadow", $"0 0 {Num(blur)} 0 {ColorUtil.ToHex(shadowColor)}"));
            }
            else
            {
                baseSetters.Add(("BoxShadow", "0 0 0 0 #00000000"));
            }
        }

        if (baseSetters.Count > 0)
            AppendStyleBlock(sb, baseSel, baseSetters);

        // 2. Slider template parts
        if (def.ControlKind == ElementControlKind.Slider)
        {
            if (ov.SliderTrack != null)
                AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, " /template/ RepeatButton#PART_IncreaseButton"),
                    [("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.SliderTrack)}}}")]);
            if (ov.SliderValueFill != null)
                AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, " /template/ RepeatButton#PART_DecreaseButton"),
                    [("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.SliderValueFill)}}}")]);
            if (ov.SliderThumb != null)
                AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, " /template/ Thumb"),
                    [("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.SliderThumb)}}}")]);
            if (ov.HoverBackground != null)
                AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ":pointerover /template/ RepeatButton#PART_IncreaseButton"),
                    [("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.HoverBackground)}}}")]);
            if (ov.HoverForeground != null)
                AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ":pointerover /template/ RepeatButton#PART_DecreaseButton"),
                    [("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.HoverForeground)}}}")]);
            if (ov.HoverBorderBrush != null)
                AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ":pointerover /template/ Thumb"),
                    [("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.HoverBorderBrush)}}}")]);
            if (ov.PressedBackground != null)
                AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ":pressed /template/ RepeatButton#PART_IncreaseButton"),
                    [("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.PressedBackground)}}}")]);
            if (ov.PressedForeground != null)
                AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ":pressed /template/ RepeatButton#PART_DecreaseButton"),
                    [("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.PressedForeground)}}}")]);
            if (ov.PressedBorderBrush != null)
                AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ":pressed /template/ Thumb"),
                    [("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.PressedBorderBrush)}}}")]);
            return;
        }

        // 3. Hover state
        var hoverSetters = new List<(string Prop, string Val)>();
        if (ov.HoverBackground != null) hoverSetters.Add(("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.HoverBackground)}}}"));
        if (ov.HoverBorderBrush != null) hoverSetters.Add(("BorderBrush", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.HoverBorderBrush)}}}"));
        if (ov.HoverForeground != null) hoverSetters.Add(("Foreground", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.HoverForeground)}}}"));
        if (hoverSetters.Count > 0)
        {
            AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ":pointerover"), hoverSetters);
            if (def.ControlKind == ElementControlKind.Button)
                AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ":pointerover /template/ ContentPresenter#PART_ContentPresenter"), hoverSetters);
            else if (def.ControlKind == ElementControlKind.TextBox)
                AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ":pointerover /template/ Border#PART_BorderElement"),
                    hoverSetters.Where(s => s.Prop is "Background" or "BorderBrush").ToList());
        }

        // 4. Pressed state
        var pressedSetters = new List<(string Prop, string Val)>();
        if (ov.PressedBackground != null) pressedSetters.Add(("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.PressedBackground)}}}"));
        if (ov.PressedBorderBrush != null) pressedSetters.Add(("BorderBrush", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.PressedBorderBrush)}}}"));
        if (ov.PressedForeground != null) pressedSetters.Add(("Foreground", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.PressedForeground)}}}"));
        if (pressedSetters.Count > 0)
        {
            AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ":pressed"), pressedSetters);
            if (def.ControlKind == ElementControlKind.Button)
                AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ":pressed /template/ ContentPresenter#PART_ContentPresenter"), pressedSetters);
        }

        // 5. Focus state (TextBox)
        var focusSetters = new List<(string Prop, string Val)>();
        if (ov.FocusBackground != null) focusSetters.Add(("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.FocusBackground)}}}"));
        if (ov.FocusBorderBrush != null) focusSetters.Add(("BorderBrush", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.FocusBorderBrush)}}}"));
        if (focusSetters.Count > 0)
        {
            AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ":focus"), focusSetters);
            if (def.ControlKind == ElementControlKind.TextBox)
                AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ":focus /template/ Border#PART_BorderElement"), focusSetters);
        }
    }

    private static void AppendStyleBlock(StringBuilder sb, string selector, IReadOnlyList<(string Prop, string Val)> setters)
    {
        if (setters.Count == 0) return;
        sb.AppendLine($"    <Style Selector=\"{Escape(selector)}\">");
        foreach (var (prop, val) in setters)
            sb.AppendLine($"        <Setter Property=\"{prop}\" Value=\"{val}\" />");
        sb.AppendLine("    </Style>");
    }

    public static string AppendSelectorSuffix(string selector, string suffix) =>
        string.Join(", ", selector.Split(',').Select(part => part.Trim() + suffix));

    /// <summary>
    /// Preview-only Avalonia styles (never exported to theme.axaml):
    /// 1. Mirrors DetailedShell / NavBar overrides onto ConfigShell / ConfigNavBar in the preview.
    /// 2. Mirrors per-element interactive state overrides onto .preview-hover / .preview-pressed / .preview-focus
    ///    when the user toggles the Inspector's Interactive State Preview.
    /// </summary>
    public static string GeneratePreviewHelperXaml(ThemeState state, string? selectedElementId, ElementVisualState simulatedState)
    {
        var sb = new StringBuilder();
        sb.AppendLine("<Styles xmlns=\"https://github.com/avaloniaui\" xmlns:x=\"http://schemas.microsoft.com/winfx/2006/xaml\">");

        // Mirror DetailedShell -> ConfigShell and NavBar -> ConfigNavBar in preview
        if (state.ElementOverrides.TryGetValue("DetailedShell", out var shellOv) && !shellOv.IsEmpty
            && ElementCatalog.ById.TryGetValue("DetailedShell", out var shellDef))
        {
            AppendElementOverrideStyles(sb, shellDef, shellOv, "Border[Name=ConfigShell]");
        }
        if (state.ElementOverrides.TryGetValue("NavBar", out var navOv) && !navOv.IsEmpty
            && ElementCatalog.ById.TryGetValue("NavBar", out var navDef))
        {
            AppendElementOverrideStyles(sb, navDef, navOv, "Border[Name=ConfigNavBar]");
        }

        // Simulated interactive state for the selected element (reflecting custom state overrides if present)
        if (!string.IsNullOrEmpty(selectedElementId)
            && simulatedState != ElementVisualState.Normal
            && ElementCatalog.ById.TryGetValue(selectedElementId, out var def)
            && state.ElementOverrides.TryGetValue(selectedElementId, out var ov)
            && !ov.IsEmpty)
        {
            string baseSel = def.UsesClassSelector ? def.Selector : RewriteHashToNameAttr(def.Selector);
            if (simulatedState == ElementVisualState.Hover)
            {
                if (def.ControlKind == ElementControlKind.Slider)
                {
                    if (ov.HoverBackground != null)
                        AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ".preview-hover /template/ RepeatButton#PART_IncreaseButton"),
                            [("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.HoverBackground)}}}")]);
                    if (ov.HoverForeground != null)
                        AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ".preview-hover /template/ RepeatButton#PART_DecreaseButton"),
                            [("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.HoverForeground)}}}")]);
                    if (ov.HoverBorderBrush != null)
                        AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ".preview-hover /template/ Thumb"),
                            [("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.HoverBorderBrush)}}}")]);
                }
                else
                {
                    var setters = new List<(string Prop, string Val)>();
                    if (ov.HoverBackground != null) setters.Add(("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.HoverBackground)}}}"));
                    if (ov.HoverBorderBrush != null) setters.Add(("BorderBrush", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.HoverBorderBrush)}}}"));
                    if (ov.HoverForeground != null) setters.Add(("Foreground", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.HoverForeground)}}}"));
                    if (setters.Count > 0)
                    {
                        AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ".preview-hover"), setters);
                        if (def.ControlKind == ElementControlKind.Button)
                            AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ".preview-hover /template/ ContentPresenter#PART_ContentPresenter"), setters);
                        else if (def.ControlKind == ElementControlKind.TextBox)
                            AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ".preview-hover /template/ Border#PART_BorderElement"),
                                setters.Where(s => s.Prop is "Background" or "BorderBrush").ToList());
                    }
                }
            }
            else if (simulatedState == ElementVisualState.Pressed)
            {
                if (def.ControlKind == ElementControlKind.Slider)
                {
                    if (ov.PressedBackground != null)
                        AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ".preview-pressed /template/ RepeatButton#PART_IncreaseButton"),
                            [("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.PressedBackground)}}}")]);
                    if (ov.PressedForeground != null)
                        AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ".preview-pressed /template/ RepeatButton#PART_DecreaseButton"),
                            [("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.PressedForeground)}}}")]);
                    if (ov.PressedBorderBrush != null)
                        AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ".preview-pressed /template/ Thumb"),
                            [("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.PressedBorderBrush)}}}")]);
                }
                else
                {
                    var setters = new List<(string Prop, string Val)>();
                    if (ov.PressedBackground != null) setters.Add(("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.PressedBackground)}}}"));
                    if (ov.PressedBorderBrush != null) setters.Add(("BorderBrush", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.PressedBorderBrush)}}}"));
                    if (ov.PressedForeground != null) setters.Add(("Foreground", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.PressedForeground)}}}"));
                    if (setters.Count > 0)
                    {
                        AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ".preview-pressed"), setters);
                        if (def.ControlKind == ElementControlKind.Button)
                            AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ".preview-pressed /template/ ContentPresenter#PART_ContentPresenter"), setters);
                    }
                }
            }
            else if (simulatedState == ElementVisualState.Focus)
            {
                var setters = new List<(string Prop, string Val)>();
                if (ov.FocusBackground != null) setters.Add(("Background", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.FocusBackground)}}}"));
                if (ov.FocusBorderBrush != null) setters.Add(("BorderBrush", $"{{DynamicResource {ElementResourceKey(def.Id, ElementPropertyKind.FocusBorderBrush)}}}"));
                if (setters.Count > 0)
                {
                    AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ".preview-focus"), setters);
                    if (def.ControlKind == ElementControlKind.TextBox)
                        AppendStyleBlock(sb, AppendSelectorSuffix(baseSel, ".preview-focus /template/ Border#PART_BorderElement"), setters);
                }
            }
        }

        sb.AppendLine("</Styles>");
        return sb.ToString();
    }

    /// <summary>JSON stored in the theme for one animated token.</summary>
    public sealed record TokenAnimationJson(string[] Colors, bool Flow, double Seconds, double Angle = 0);

    private static void AppendTokenAnimations(StringBuilder sb, ThemeState state)
    {
        var animated = TokenCatalog.Tokens
            .Where(d => d.SupportsGradient && state.Tokens.TryGetValue(d.Key, out var v) && v.Animation is { Colors.Count: >= 2 })
            .Select(d => (d.Key, Value: state.Tokens[d.Key], Anim: state.Tokens[d.Key].Animation!))
            .ToList();
        if (animated.Count == 0) return;

        var json = animated.ToDictionary(t => t.Key, t => new TokenAnimationJson(
            t.Anim.Colors.Take(TokenAnimation.MaxColors).Select(ColorUtil.ToHex).ToArray(), t.Anim.Flow, Math.Clamp(t.Anim.Seconds, 1, 60), t.Anim.Angle));
        sb.AppendLine($"    <!-- {TokenAnimationsPrefix}{CommentSafe(System.Text.Json.JsonSerializer.Serialize(json))} -->");

        foreach (var (key, value, anim) in animated)
        {
            var usages = TokenUsages.For(key);
            if (usages.Count == 0) continue;
            string duration = TimeSpan.FromSeconds(Math.Clamp(anim.Seconds, 1, 60)).ToString("c", CultureInfo.InvariantCulture);
            var frames = TokenFrames(value, anim);

            sb.AppendLine($"    <!-- {CommentSafe(key)} -->");
            foreach (var group in usages.GroupBy(u => u.Selector))
            {
                string selector = SkipThemeCards(group.Key);
                if (state.AprmBox.Enabled
                    && string.Equals(key, "CyberBorder", StringComparison.Ordinal)
                    && string.Equals(group.Key, "Border.hud-card", StringComparison.Ordinal))
                {
                    selector += ":not(.power-banner)";
                }
                selector = ExcludeOverriddenElements(selector, group.Select(u => u.Property).ToList(), state);
                sb.AppendLine($"    <Style Selector=\"{Escape(selector)}\">");
                // Base value of the same kind as the frames (solid or gradient): older overlays without
                // the safe brush animator would otherwise crash when a solid colour animates into a gradient.
                foreach (var usage in group)
                    AppendSetter(sb, "        ", usage.Property, frames[0]);
                sb.AppendLine("        <Style.Animations>");
                sb.AppendLine($"            <Animation Duration=\"{duration}\" IterationCount=\"Infinite\">");
                for (int i = 0; i < frames.Count; i++)
                {
                    double cue = 100.0 * i / (frames.Count - 1);
                    sb.AppendLine($"                <KeyFrame Cue=\"{Num(cue)}%\">");
                    foreach (var usage in group)
                        AppendSetter(sb, "                    ", usage.Property, frames[i]);
                    sb.AppendLine("                </KeyFrame>");
                }
                sb.AppendLine("            </Animation>");
                sb.AppendLine("        </Style.Animations>");
                sb.AppendLine("    </Style>");
            }
        }
    }

    /// <summary>Class the overlay puts on the Theme Manager's theme cards (and the buttons on them).</summary>
    public const string ThemeCardClass = "theme-card";

    /// <summary>
    /// Adds :not(.theme-card) to every part of a selector, so the active theme's animations leave the
    /// Theme Manager's cards alone (each card shows its own theme). For "/template/" selectors the
    /// check goes on the control before "/template/".
    /// </summary>
    public static string SkipThemeCards(string selector)
    {
        string not = $":not(.{ThemeCardClass})";
        return string.Join(", ", selector.Split(',').Select(part =>
        {
            string p = part.Trim();
            int t = p.IndexOf(" /template/", StringComparison.Ordinal);
            return t >= 0 ? p[..t] + not + p[t..] : p + not;
        }));
    }

    /// <summary>
    /// Appends :not(#ElementId) to animated token selectors for any element that defines a static
    /// per-element override for one of the animated properties, so global animations do not clobber it.
    /// </summary>
    private static string ExcludeOverriddenElements(string selector, IReadOnlyList<string> animatedProps, ThemeState state)
    {
        if (state.ElementOverrides.Count == 0) return selector;
        var excludedIds = new List<string>();
        foreach (var (def, ov) in OrderedElementOverrides(state))
        {
            if (def.UsesClassSelector || !def.Selector.Contains('#')) continue;
            bool conflicts = animatedProps.Any(p => p switch
            {
                "Background" => ov.Background != null,
                "BorderBrush" => ov.BorderBrush != null,
                "Foreground" => ov.Foreground != null,
                _ => false,
            });
            if (conflicts)
                excludedIds.Add(def.Id);
        }
        if (excludedIds.Count == 0) return selector;

        string suffix = string.Concat(excludedIds.Select(id => $":not(#{id})"));
        return string.Join(", ", selector.Split(',').Select(part =>
        {
            string p = part.Trim();
            int t = p.IndexOf(" /template/", StringComparison.Ordinal);
            return t >= 0 ? p[..t] + suffix + p[t..] : p + suffix;
        }));
    }

    /// <summary>A setter whose value is a colour ("#rrggbb") or a brush element ("&lt;LinearGradientBrush …").</summary>
    private static void AppendSetter(StringBuilder sb, string indent, string property, string value)
    {
        if (value.StartsWith('<'))
        {
            sb.AppendLine($"{indent}<Setter Property=\"{property}\">");
            sb.AppendLine($"{indent}    {value}");
            sb.AppendLine($"{indent}</Setter>");
        }
        else
        {
            sb.AppendLine($"{indent}<Setter Property=\"{property}\" Value=\"{value}\" />");
        }
    }

    /// <summary>
    /// Key frames of one animated token. All at once: solid colours and back to the first. Flow: the same
    /// gradient with its colours shifted one place per frame, so they travel along it and loop seamlessly.
    /// </summary>
    public static IReadOnlyList<string> TokenFrames(TokenValue value, TokenAnimation anim)
    {
        var colours = anim.Colors.Take(TokenAnimation.MaxColors).ToList();
        double opacity = Math.Clamp(value.Opacity, 0, 1);
        var frames = new List<string>();
        if (!anim.Flow)
        {
            foreach (var c in colours.Append(colours[0]))
                frames.Add(ColorUtil.ToHex(Avalonia.Media.Color.FromArgb((byte)Math.Round(c.A * opacity), c.R, c.G, c.B)));
            return frames;
        }

        double angle = anim.Angle;
        var (sx, sy, ex, ey) = new GradientSpec([colours[0]], angle).Points();
        string opacityAttr = opacity < 0.999 ? $" Opacity=\"{Num(opacity)}\"" : string.Empty;
        int n = colours.Count;
        for (int shift = 0; shift <= n; shift++)
        {
            var rb = new StringBuilder();
            rb.Append($"<LinearGradientBrush StartPoint=\"{Num(sx)}%,{Num(sy)}%\" EndPoint=\"{Num(ex)}%,{Num(ey)}%\"{opacityAttr}>");
            for (int k = 0; k <= n; k++) // n + 1 stops: the last repeats the first so the loop has no seam
            {
                var c = colours[(k + shift) % n];
                rb.Append($"<GradientStop Offset=\"{Num((double)k / n)}\" Color=\"{ColorUtil.ToHex(c)}\" />");
            }
            rb.Append("</LinearGradientBrush>");
            frames.Add(rb.ToString());
        }
        return frames;
    }

    private static TokenValue GetToken(ThemeState state, string key) =>
        state.Tokens.TryGetValue(key, out var v) ? v : new TokenValue(Avalonia.Media.Colors.Magenta);

    private static string Num(double value) => Math.Round(value, 3).ToString(CultureInfo.InvariantCulture);

    private static string Escape(string? value) => SecurityElement.Escape(value ?? string.Empty) ?? string.Empty;

    private static string CommentSafe(string? value) => (value ?? string.Empty).Replace("--", "-").Replace("\r", " ").Replace("\n", " ");

    /// <summary>Re-indents a user snippet so its least-indented line sits at <paramref name="indent"/> spaces.</summary>
    private static string Indent(string text, int indent)
    {
        var lines = text.Replace("\r\n", "\n").Split('\n');
        int common = lines.Where(l => l.Trim().Length > 0)
            .Select(l => l.Length - l.TrimStart(' ').Length)
            .DefaultIfEmpty(0)
            .Min();
        string pad = new(' ', indent);
        return string.Join(Environment.NewLine, lines.Select(l =>
            l.Trim().Length == 0 ? string.Empty : pad + (l.Length >= common ? l[common..] : l.TrimStart())));
    }
}
