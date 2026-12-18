using Avalonia;
using Avalonia.Animation;
using Avalonia.Animation.Easings;
using Avalonia.Controls;
using Avalonia.Media;
using Avalonia.Styling;
using RbwrThemeCreator.Models;

namespace RbwrThemeCreator.Views;

public partial class OverlayPreview : UserControl
{
    public const int ModeMonitor = 0;
    public const int ModeConfig = 1;
    public const int ModeCompact = 2;
    public const int ModeTablet = 3;
    public const int ModeAll = 4;

    private const double Gap = 28;

    private Border? _hoverMarker;
    private Border? _hoverBadge;
    private TextBlock? _hoverBadgeText;

    private Border? _selectionMarker;
    private Border? _selectionBadge;
    private TextBlock? _selectionBadgeText;
    private Control? _selectedTarget;
    private string? _selectedLabel;
    private bool _selectedIsCustomized;

    private Control? _simulatedTarget;
    private ElementVisualState _simulatedState = ElementVisualState.Normal;

    public OverlayPreview()
    {
        InitializeComponent();
        SetMode(ModeMonitor);
    }

    /// <summary>
    /// Applies optional independent APRM power box colours (El_PowerBanner_* or legacy PowerBannerBorder /
    /// PowerBannerText / PowerBannerBar) directly when present. When absent, clears local values so
    /// theme styles (including per-element overrides and PreviewHoverBridgeXaml defaults) take effect.
    /// </summary>
    public void ApplyAprmBoxOverride(Styles? themeStyles)
    {
        ApplyOptionalBrush(themeStyles, PowerBanner, Border.BorderBrushProperty,
            Services.ThemeXamlGenerator.ElementResourceKey("PowerBanner", ElementPropertyKind.BorderBrush),
            Services.ThemeXamlGenerator.AprmBoxBorderKey);

        ApplyOptionalBrush(themeStyles, MainPowerReadout, TextBlock.ForegroundProperty,
            Services.ThemeXamlGenerator.ElementResourceKey("MainPowerReadout", ElementPropertyKind.Foreground),
            Services.ThemeXamlGenerator.AprmBoxTextKey);

        ApplyOptionalBrush(themeStyles, MainPowerBar, ProgressBar.ForegroundProperty,
            Services.ThemeXamlGenerator.ElementResourceKey("MainPowerBar", ElementPropertyKind.Foreground),
            Services.ThemeXamlGenerator.AprmBoxBarKey);
    }

    private static void ApplyOptionalBrush(Styles? themeStyles, Control target, AvaloniaProperty property, string primaryKey, string legacyKey)
    {
        if (themeStyles != null && themeStyles.Resources.TryGetResource(primaryKey, null, out var v1) && v1 is IBrush b1)
            target.SetValue(property, b1);
        else if (themeStyles != null && themeStyles.Resources.TryGetResource(legacyKey, null, out var v2) && v2 is IBrush b2)
            target.SetValue(property, b2);
        else
            target.ClearValue(property);
    }

    /// <summary>Shows one overlay view, or all of them in a fixed 2x2 layout.</summary>
    public void SetMode(int mode)
    {
        DetailedShell.IsVisible = mode is ModeMonitor or ModeAll;
        ConfigShell.IsVisible = mode is ModeConfig or ModeAll;
        CompactGroup.IsVisible = mode is ModeCompact or ModeAll;
        TabletShell.IsVisible = mode is ModeTablet or ModeAll;

        Place(DetailedShell, 0, 0, new Thickness(0));
        if (mode == ModeAll)
        {
            Place(ConfigShell, 0, 1, new Thickness(Gap, 0, 0, 0));
            Place(TabletShell, 1, 0, new Thickness(0, Gap, 0, 0));
            Place(CompactGroup, 1, 1, new Thickness(Gap, Gap, 0, 0));
            Grid.SetColumnSpan(CompactGroup, 1);
            CompactGroup.Orientation = Avalonia.Layout.Orientation.Vertical;
        }
        else
        {
            Place(ConfigShell, 0, 0, new Thickness(0));
            Place(TabletShell, 0, 0, new Thickness(0));
            Place(CompactGroup, 0, 0, new Thickness(0));
            Grid.SetColumnSpan(CompactGroup, 1);
            CompactGroup.Orientation = mode == ModeCompact ? Avalonia.Layout.Orientation.Vertical : Avalonia.Layout.Orientation.Horizontal;
        }

        RefreshSelectionMarker();
    }

    /// <summary>Finds the first visible preview control matching an <see cref="ElementDefinition"/>.</summary>
    public Control? FindControlForElement(ElementDefinition? def)
    {
        if (def == null) return null;
        Control? fallback = null;
        foreach (string name in def.PreviewControlNames)
        {
            var ctrl = this.FindControl<Control>(name);
            if (ctrl == null) continue;
            if (ctrl.IsEffectivelyVisible) return ctrl;
            fallback ??= ctrl;
        }
        return fallback;
    }

    /// <summary>
    /// Briefly outlines the named elements with a soft glow that fades out, so the user can see
    /// where a colour token is used.
    /// </summary>
    public void Highlight(IEnumerable<string> elementNames) =>
        Highlight(elementNames.Select(n => this.FindControl<Control>(n)).OfType<Control>());

    /// <summary>Same as <see cref="Highlight(IEnumerable{string})"/> for controls found directly.</summary>
    public void Highlight(IEnumerable<Control> targets)
    {
        foreach (var old in HighlightLayer.Children
                     .Where(c => c != _hoverMarker && c != _hoverBadge && c != _selectionMarker && c != _selectionBadge)
                     .ToList())
        {
            HighlightLayer.Children.Remove(old);
        }

        foreach (var target in targets)
        {
            if (!target.IsEffectivelyVisible)
                continue;
            var topLeft = target.TranslatePoint(new Point(0, 0), HighlightLayer);
            if (topLeft == null || target.Bounds.Width < 1)
                continue;

            const double pad = 4;
            var radius = target is Border tb
                ? new CornerRadius(
                    tb.CornerRadius.TopLeft + 2,
                    tb.CornerRadius.TopRight + 2,
                    tb.CornerRadius.BottomRight + 2,
                    tb.CornerRadius.BottomLeft + 2)
                : new CornerRadius(8);
            var marker = new Border
            {
                Width = target.Bounds.Width + pad * 2,
                Height = target.Bounds.Height + pad * 2,
                CornerRadius = radius,
                BorderThickness = new Thickness(2),
                BorderBrush = new SolidColorBrush(Color.Parse("#ffffff")),
                Background = new SolidColorBrush(Color.Parse("#22ffffff")),
                BoxShadow = BoxShadows.Parse("0 0 18 4 #aaffffff"),
                Opacity = 0,
            };
            Canvas.SetLeft(marker, topLeft.Value.X - pad);
            Canvas.SetTop(marker, topLeft.Value.Y - pad);
            HighlightLayer.Children.Add(marker);
            _ = AnimateAndRemove(marker);
        }
    }

    /// <summary>Shows a crisp hover outline and label pill around <paramref name="target"/>, or hides it when null.</summary>
    public void SetHoverTarget(Control? target, string? label = null)
    {
        if (target == null || target == _selectedTarget || !target.IsEffectivelyVisible)
        {
            if (_hoverMarker != null) _hoverMarker.IsVisible = false;
            if (_hoverBadge != null) _hoverBadge.IsVisible = false;
            return;
        }

        var topLeft = target.TranslatePoint(new Point(0, 0), HighlightLayer);
        if (topLeft == null || target.Bounds.Width < 1)
        {
            if (_hoverMarker != null) _hoverMarker.IsVisible = false;
            if (_hoverBadge != null) _hoverBadge.IsVisible = false;
            return;
        }

        if (_hoverMarker == null)
        {
            _hoverMarker = new Border
            {
                BorderThickness = new Thickness(1.5),
                BorderBrush = new SolidColorBrush(Color.Parse("#00f0ff")),
                Background = new SolidColorBrush(Color.Parse("#1400f0ff")),
                CornerRadius = new CornerRadius(5),
            };
            HighlightLayer.Children.Add(_hoverMarker);
        }

        const double pad = 2;
        _hoverMarker.Width = target.Bounds.Width + pad * 2;
        _hoverMarker.Height = target.Bounds.Height + pad * 2;
        Canvas.SetLeft(_hoverMarker, topLeft.Value.X - pad);
        Canvas.SetTop(_hoverMarker, topLeft.Value.Y - pad);
        _hoverMarker.IsVisible = true;

        if (!string.IsNullOrWhiteSpace(label))
        {
            if (_hoverBadge == null)
            {
                _hoverBadgeText = new TextBlock
                {
                    FontSize = 9,
                    FontWeight = FontWeight.Bold,
                    Foreground = new SolidColorBrush(Color.Parse("#060911")),
                };
                _hoverBadge = new Border
                {
                    Background = new SolidColorBrush(Color.Parse("#00f0ff")),
                    CornerRadius = new CornerRadius(4),
                    Padding = new Thickness(6, 1.5),
                    Child = _hoverBadgeText,
                };
                HighlightLayer.Children.Add(_hoverBadge);
            }
            _hoverBadgeText!.Text = label;
            double badgeY = topLeft.Value.Y - 21;
            if (badgeY < 2) badgeY = topLeft.Value.Y + target.Bounds.Height + 4;
            Canvas.SetLeft(_hoverBadge, Math.Max(2, topLeft.Value.X - pad));
            Canvas.SetTop(_hoverBadge, badgeY);
            _hoverBadge.IsVisible = true;
        }
        else if (_hoverBadge != null)
        {
            _hoverBadge.IsVisible = false;
        }
    }

    /// <summary>Shows a persistent Figma-style selection frame and badge around the selected element.</summary>
    public void SetSelectedTarget(Control? target, string? label, bool isCustomized)
    {
        _selectedTarget = target;
        _selectedLabel = label;
        _selectedIsCustomized = isCustomized;
        RefreshSelectionMarker();
    }

    /// <summary>Repositions the persistent selection frame after zoom, layout, or preview-mode changes.</summary>
    public void RefreshSelectionMarker()
    {
        if (_selectedTarget == null || !_selectedTarget.IsEffectivelyVisible)
        {
            if (_selectionMarker != null) _selectionMarker.IsVisible = false;
            if (_selectionBadge != null) _selectionBadge.IsVisible = false;
            return;
        }

        var topLeft = _selectedTarget.TranslatePoint(new Point(0, 0), HighlightLayer);
        if (topLeft == null || _selectedTarget.Bounds.Width < 1)
        {
            if (_selectionMarker != null) _selectionMarker.IsVisible = false;
            if (_selectionBadge != null) _selectionBadge.IsVisible = false;
            return;
        }

        var accentHex = _selectedIsCustomized ? "#c084fc" : "#00f0ff";
        var accentBrush = new SolidColorBrush(Color.Parse(accentHex));

        if (_selectionMarker == null)
        {
            _selectionMarker = new Border
            {
                BorderThickness = new Thickness(2),
                Background = Brushes.Transparent,
                CornerRadius = new CornerRadius(5),
            };
            HighlightLayer.Children.Add(_selectionMarker);
        }

        const double pad = 3;
        _selectionMarker.BorderBrush = accentBrush;
        _selectionMarker.BoxShadow = BoxShadows.Parse(_selectedIsCustomized ? "0 0 12 1 #77c084fc" : "0 0 12 1 #6600f0ff");
        _selectionMarker.Width = _selectedTarget.Bounds.Width + pad * 2;
        _selectionMarker.Height = _selectedTarget.Bounds.Height + pad * 2;
        Canvas.SetLeft(_selectionMarker, topLeft.Value.X - pad);
        Canvas.SetTop(_selectionMarker, topLeft.Value.Y - pad);
        _selectionMarker.IsVisible = true;

        if (!string.IsNullOrWhiteSpace(_selectedLabel))
        {
            if (_selectionBadge == null)
            {
                _selectionBadgeText = new TextBlock
                {
                    FontSize = 9.5,
                    FontWeight = FontWeight.Bold,
                    Foreground = new SolidColorBrush(Color.Parse("#060911")),
                };
                _selectionBadge = new Border
                {
                    CornerRadius = new CornerRadius(4),
                    Padding = new Thickness(7, 2),
                    Child = _selectionBadgeText,
                };
                HighlightLayer.Children.Add(_selectionBadge);
            }
            _selectionBadge.Background = accentBrush;
            _selectionBadgeText!.Text = _selectedIsCustomized ? $"{_selectedLabel}  [CUSTOM]" : _selectedLabel;
            double badgeY = topLeft.Value.Y - 23;
            if (badgeY < 2) badgeY = topLeft.Value.Y + _selectedTarget.Bounds.Height + 5;
            Canvas.SetLeft(_selectionBadge, Math.Max(2, topLeft.Value.X - pad));
            Canvas.SetTop(_selectionBadge, badgeY);
            _selectionBadge.IsVisible = true;
        }
        else if (_selectionBadge != null)
        {
            _selectionBadge.IsVisible = false;
        }
    }

    /// <summary>Toggles preview-only interactive state classes (.preview-hover / .preview-pressed / .preview-focus).</summary>
    public void SetSimulatedState(Control? target, ElementVisualState state)
    {
        if (_simulatedTarget != null)
        {
            _simulatedTarget.Classes.Remove("preview-hover");
            _simulatedTarget.Classes.Remove("preview-pressed");
            _simulatedTarget.Classes.Remove("preview-focus");
        }

        _simulatedTarget = target;
        _simulatedState = state;

        if (_simulatedTarget == null || state == ElementVisualState.Normal)
            return;

        switch (state)
        {
            case ElementVisualState.Hover:
                _simulatedTarget.Classes.Add("preview-hover");
                break;
            case ElementVisualState.Pressed:
                _simulatedTarget.Classes.Add("preview-pressed");
                break;
            case ElementVisualState.Focus:
                _simulatedTarget.Classes.Add("preview-focus");
                break;
        }
    }

    /// <summary>Temporarily hides hover/selection overlays during PNG screenshot export.</summary>
    public void HideOverlaysForCapture()
    {
        if (_hoverMarker != null) _hoverMarker.IsVisible = false;
        if (_hoverBadge != null) _hoverBadge.IsVisible = false;
        if (_selectionMarker != null) _selectionMarker.IsVisible = false;
        if (_selectionBadge != null) _selectionBadge.IsVisible = false;
    }

    private async Task AnimateAndRemove(Border marker)
    {
        var animation = new Animation
        {
            Duration = TimeSpan.FromMilliseconds(1900),
            Easing = new SineEaseInOut(),
            FillMode = FillMode.Forward,
            Children =
            {
                new KeyFrame { Cue = new Cue(0.0), Setters = { new Setter(OpacityProperty, 0d) } },
                new KeyFrame { Cue = new Cue(0.10), Setters = { new Setter(OpacityProperty, 1d) } },
                new KeyFrame { Cue = new Cue(0.28), Setters = { new Setter(OpacityProperty, 0.45d) } },
                new KeyFrame { Cue = new Cue(0.42), Setters = { new Setter(OpacityProperty, 1d) } },
                new KeyFrame { Cue = new Cue(1.0), Setters = { new Setter(OpacityProperty, 0d) } },
            },
        };
        await animation.RunAsync(marker);
        HighlightLayer.Children.Remove(marker);
    }

    private static void Place(Control c, int row, int column, Thickness margin)
    {
        Grid.SetRow(c, row);
        Grid.SetColumn(c, column);
        c.Margin = margin;
    }
}
