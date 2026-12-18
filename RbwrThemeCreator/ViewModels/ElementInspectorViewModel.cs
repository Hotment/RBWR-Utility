using System.Collections.ObjectModel;
using Avalonia;
using Avalonia.Media;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using RbwrThemeCreator.Models;
using RbwrThemeCreator.Services;

namespace RbwrThemeCreator.ViewModels;

public sealed record ElementBreadcrumbItem(string Id, string Label, bool IsCurrent, IRelayCommand SelectCommand);

/// <summary>One element row in the Left Drawer's LAYERS panel (and Inspector Overview's active overrides list).</summary>
public partial class ElementLayerItemViewModel : ObservableObject
{
    private readonly MainViewModel _main;

    public ElementDefinition Definition { get; }
    public string Id => Definition.Id;
    public string Label => Definition.Label;
    public string Group => Definition.Group;
    public string Category => Definition.Category;
    public int ViewMode => Definition.ViewMode;
    public string Selector => Definition.Selector;

    [ObservableProperty] private bool _isSelected;
    [ObservableProperty] private bool _isCustomized;
    [ObservableProperty] private int _overrideCount;
    [ObservableProperty] private bool _isMatch = true;

    public string OverrideBadgeText => OverrideCount == 1 ? "1 OVERRIDE" : $"{OverrideCount} OVERRIDES";

    public ElementLayerItemViewModel(MainViewModel main, ElementDefinition def)
    {
        _main = main;
        Definition = def;
    }

    partial void OnOverrideCountChanged(int value)
    {
        IsCustomized = value > 0;
        OnPropertyChanged(nameof(OverrideBadgeText));
    }

    [RelayCommand]
    private void Select() => _main.SelectElement(Id, switchViewIfNeeded: true);

    [RelayCommand]
    private void Reset() => _main.ClearElementOverride(Id);
}

/// <summary>One stop inside a per-element gradient brush editor.</summary>
public partial class ElementGradientStopViewModel : ObservableObject
{
    private readonly ElementBrushPropertyViewModel _owner;

    [ObservableProperty] private Color _color;
    [ObservableProperty] private int _number;
    [ObservableProperty] private bool _canRemove;
    [ObservableProperty] private double _position;

    internal bool Silent;

    public string PositionInput
    {
        get => ColorUtil.FormatNumber(Position);
        set
        {
            if (ColorUtil.TryParseUserNumber(value, out var v))
                Position = Math.Clamp(v, 0, 100);
            Avalonia.Threading.Dispatcher.UIThread.Post(() => OnPropertyChanged(nameof(PositionInput)));
        }
    }

    public ElementGradientStopViewModel(ElementBrushPropertyViewModel owner, Color color, double position)
    {
        _owner = owner;
        _color = color;
        _position = position;
    }

    partial void OnColorChanged(Color value)
    {
        if (!Silent) _owner.OnGradientStopChanged();
    }

    partial void OnPositionChanged(double value)
    {
        OnPropertyChanged(nameof(PositionInput));
        if (!Silent) _owner.OnGradientStopChanged();
    }

    [RelayCommand]
    private void Remove() => _owner.RemoveStop(this);
}

/// <summary>
/// One brush property row inside the Element Inspector (e.g. Background, Border, Text Colour, Hover Background).
/// Supports switching seamlessly between SHARED (edits the global TokenViewModel) and ONLY THIS (per-element override).
/// </summary>
public partial class ElementBrushPropertyViewModel : ObservableObject
{
    private readonly MainViewModel _main;
    private readonly string _elementId;
    private readonly TokenViewModel? _sharedToken;
    private bool _loading;

    public ElementPropertySpec Spec { get; }
    public ElementPropertyKind Kind => Spec.Kind;
    public string Label => Spec.Label;
    public ElementVisualState State => Spec.State;
    public string? SharedTokenKey => Spec.SharedTokenKey;
    public string SharedTokenLabel => _sharedToken?.Label ?? (Spec.SharedTokenKey ?? "Base style");
    public bool HasSharedToken => _sharedToken != null;
    public bool IsDynamicStatus => Spec.IsDynamicStatus;
    public string DynamicStatusHint => Spec.DynamicStatusHint ?? string.Empty;
    public bool SupportsOpacity => Spec.SupportsOpacity;
    public bool SupportsGradient => Spec.SupportsGradient;
    public bool SupportsImage => Kind is ElementPropertyKind.Background
        or ElementPropertyKind.HoverBackground
        or ElementPropertyKind.PressedBackground
        or ElementPropertyKind.FocusBackground;

    public ObservableCollection<string> AvailableAssets => _main.AssetNames;
    public IReadOnlyList<string> StretchModes => _main.StretchModes;
    public bool HasAssets => _main.AssetNames.Count > 0;

    [ObservableProperty] private bool _isOverridden;
    [ObservableProperty] private Color _color;
    [ObservableProperty] private double _opacity = 1.0;
    [ObservableProperty] private string _hexText = string.Empty;
    [ObservableProperty] private bool _hexInvalid;
    [ObservableProperty] private bool _isGradient;
    [ObservableProperty] private double _angle = 90;
    [ObservableProperty] private bool _isImage;
    [ObservableProperty] private string? _imageFile;
    [ObservableProperty] private string _imageStretch = "UniformToFill";

    public ObservableCollection<ElementGradientStopViewModel> Stops { get; } = new();
    public bool CanAddStop => Stops.Count < GradientSpec.MaxStops;
    public string StopCountText => $"{Stops.Count}/{GradientSpec.MaxStops}";
    public bool ShowGradientEditor => IsOverridden && SupportsGradient && IsGradient && !IsImage;
    public bool ShowImageEditor => IsOverridden && SupportsImage && IsImage;
    public bool ShowColorControls => !ShowImageEditor;
    public bool ShowOpacitySlider => SupportsOpacity || ShowImageEditor;
    public bool ShowFillModeSwitch => IsOverridden && (SupportsGradient || SupportsImage);
    public bool ShowSharedHint => !IsOverridden && (HasSharedToken || IsDynamicStatus);
    public string SharedHintText => IsDynamicStatus
        ? DynamicStatusHint
        : HasSharedToken
            ? $"Shared token: {SharedTokenKey}"
            : "Inherits base style";

    /// <summary>0 = SHARED, 1 = ONLY THIS.</summary>
    public int ModeIndex
    {
        get => IsOverridden ? 1 : 0;
        set
        {
            if (value == ModeIndex) return;
            SetOverridden(value == 1);
        }
    }

    /// <summary>0 = SOLID, 1 = GRADIENT, 2 = IMAGE (when in ONLY THIS mode).</summary>
    public int FillMode
    {
        get => IsImage ? 2 : (IsGradient ? 1 : 0);
        set
        {
            if (value == FillMode) return;
            if (value == 2 && SupportsImage)
            {
                _loading = true;
                IsGradient = false;
                IsImage = true;
                if (string.IsNullOrWhiteSpace(ImageFile) && _main.AssetNames.Count > 0)
                    ImageFile = _main.AssetNames[0];
                _loading = false;
                NotifyModeDependents();
                CommitValue();
            }
            else if (value == 1 && SupportsGradient)
            {
                _loading = true;
                IsImage = false;
                _loading = false;
                IsGradient = true;
            }
            else
            {
                _loading = true;
                IsImage = false;
                IsGradient = false;
                _loading = false;
                NotifyModeDependents();
                CommitValue();
            }
        }
    }

    public string OpacityInput
    {
        get => ColorUtil.FormatNumber(Math.Round(Opacity * 100));
        set
        {
            if (ColorUtil.TryParseUserNumber(value, out var pct))
                Opacity = Math.Clamp(pct / 100.0, 0, 1);
            Avalonia.Threading.Dispatcher.UIThread.Post(() => OnPropertyChanged(nameof(OpacityInput)));
        }
    }

    public string AngleInput
    {
        get => ColorUtil.FormatNumber(Math.Round(Angle));
        set
        {
            if (ColorUtil.TryParseUserNumber(value, out var deg) && double.IsFinite(deg))
                Angle = ((Math.Round(deg) % 360) + 360) % 360;
            Avalonia.Threading.Dispatcher.UIThread.Post(() => OnPropertyChanged(nameof(AngleInput)));
        }
    }

    public IBrush PreviewBrush
    {
        get
        {
            if (!IsGradient || Stops.Count < 2)
                return new SolidColorBrush(Color, Opacity);
            var g = BuildGradientSpec();
            if (g == null) return new SolidColorBrush(Color, Opacity);
            var (sx, sy, ex, ey) = g.Points();
            var brush = new LinearGradientBrush
            {
                StartPoint = new RelativePoint(sx / 100.0, sy / 100.0, RelativeUnit.Relative),
                EndPoint = new RelativePoint(ex / 100.0, ey / 100.0, RelativeUnit.Relative),
                Opacity = Opacity,
            };
            foreach (var (offset, c) in g.Stops(Color))
                brush.GradientStops.Add(new GradientStop(c, offset));
            return brush;
        }
    }

    public ElementBrushPropertyViewModel(MainViewModel main, string elementId, ElementPropertySpec spec)
    {
        _main = main;
        _elementId = elementId;
        Spec = spec;
        _sharedToken = spec.SharedTokenKey != null ? main.TryGetToken(spec.SharedTokenKey) : null;
        SyncFromModel();
    }

    public void SyncFromModel()
    {
        _loading = true;
        try
        {
            var ov = _main.GetElementOverride(_elementId);
            var customBrush = ov?.GetBrush(Kind);

            // Also reflect legacy AprmBox on PowerBanner / MainPowerReadout / MainPowerBar if no explicit ElementOverride is set
            Color? legacyColor = null;
            if (customBrush == null && _main.AprmBoxEnabled)
            {
                if (_elementId == "PowerBanner" && Kind == ElementPropertyKind.BorderBrush)
                    legacyColor = _main.AprmBoxBorderColor;
                else if (_elementId == "MainPowerReadout" && Kind == ElementPropertyKind.Foreground)
                    legacyColor = _main.AprmBoxTextColor;
                else if (_elementId == "MainPowerBar" && Kind == ElementPropertyKind.Foreground)
                    legacyColor = _main.AprmBoxBarColor;
            }

            if (customBrush != null)
            {
                IsOverridden = true;
                Color = customBrush.Color;
                Opacity = customBrush.Opacity;
                HexText = ColorUtil.ToHex(customBrush.Color);
                HexInvalid = false;
                if (customBrush.IsImage && SupportsImage)
                {
                    IsImage = true;
                    ImageFile = customBrush.ImageFile;
                    ImageStretch = string.IsNullOrWhiteSpace(customBrush.ImageStretch) ? "UniformToFill" : customBrush.ImageStretch;
                    IsGradient = false;
                    Angle = 90;
                    Stops.Clear();
                }
                else if (customBrush.Gradient is { } g)
                {
                    IsImage = false;
                    ImageFile = null;
                    IsGradient = true;
                    Angle = g.SafeAngle;
                    LoadStops(g.Stops(customBrush.Color));
                }
                else
                {
                    IsImage = false;
                    ImageFile = null;
                    IsGradient = false;
                    Angle = 90;
                    Stops.Clear();
                }
            }
            else if (legacyColor is { } lc)
            {
                IsOverridden = true;
                Color = lc;
                Opacity = 1.0;
                HexText = ColorUtil.ToHex(lc);
                HexInvalid = false;
                IsImage = false;
                ImageFile = null;
                IsGradient = false;
                Stops.Clear();
            }
            else
            {
                IsOverridden = false;
                var resolved = ResolveDefaultBrush();
                Color = resolved.Color;
                Opacity = resolved.Opacity;
                HexText = ColorUtil.ToHex(resolved.Color);
                HexInvalid = false;
                IsImage = false;
                ImageFile = null;
                IsGradient = false;
                Stops.Clear();
            }
            NotifyModeDependents();
        }
        finally
        {
            _loading = false;
        }
    }

    private ElementBrushValue ResolveDefaultBrush()
    {
        if (_sharedToken != null)
            return ElementBrushValue.FromToken(_sharedToken.ToValue());
        return new ElementBrushValue(Colors.Transparent, 1.0);
    }

    private void SetOverridden(bool enable)
    {
        if (enable)
        {
            var seed = ResolveDefaultBrush();
            if (seed.Color.A == 0 && !HasSharedToken)
                seed = new ElementBrushValue(Color.Parse("#141f33"), 1.0);
            _main.SetElementBrushOverride(_elementId, Kind, seed);
            SyncFromModel();
        }
        else
        {
            _main.ClearElementBrushOverride(_elementId, Kind);
            SyncFromModel();
        }
    }

    partial void OnColorChanged(Color value)
    {
        if (_loading) return;
        HexText = ColorUtil.ToHex(value);
        HexInvalid = false;
        if (Stops.Count > 0)
        {
            Stops[0].Silent = true;
            Stops[0].Color = value;
            Stops[0].Silent = false;
        }
        CommitValue();
    }

    partial void OnOpacityChanged(double value)
    {
        OnPropertyChanged(nameof(OpacityInput));
        if (_loading) return;
        CommitValue();
    }

    partial void OnHexTextChanged(string value)
    {
        if (_loading) return;
        if (ColorUtil.TryParse(value, out var parsed))
        {
            HexInvalid = false;
            if (parsed != Color)
                Color = parsed;
        }
        else
        {
            HexInvalid = true;
        }
    }

    private static Color ShiftLightness(Color c, double delta)
    {
        var (h, s, l) = ColorUtil.ToHsl(c);
        return ColorUtil.FromHsl(h, s, Math.Clamp(l + delta, 0.05, 0.95), c.A);
    }

    partial void OnIsGradientChanged(bool value)
    {
        if (!_loading && value && Stops.Count < 2)
        {
            var (_, _, l) = ColorUtil.ToHsl(Color);
            var partner = ShiftLightness(Color, l > 0.45 ? -0.18 : 0.18);
            LoadStops([(0.0, Color), (1.0, partner)]);
        }
        NotifyModeDependents();
        if (!_loading) CommitValue();
    }

    partial void OnAngleChanged(double value)
    {
        OnPropertyChanged(nameof(AngleInput));
        OnPropertyChanged(nameof(PreviewBrush));
        if (!_loading) CommitValue();
    }

    partial void OnImageFileChanged(string? value)
    {
        if (_loading) return;
        if (!string.IsNullOrWhiteSpace(value))
            IsImage = true;
        NotifyModeDependents();
        CommitValue();
    }

    partial void OnImageStretchChanged(string value)
    {
        if (!_loading && IsImage) CommitValue();
    }

    internal void NotifyAssetsChanged()
    {
        OnPropertyChanged(nameof(HasAssets));
    }

    internal void OnGradientStopChanged()
    {
        if (_loading) return;
        if (Stops.Count > 0 && Stops[0].Color != Color)
        {
            _loading = true;
            Color = Stops[0].Color;
            HexText = ColorUtil.ToHex(Color);
            _loading = false;
        }
        OnPropertyChanged(nameof(PreviewBrush));
        CommitValue();
    }

    private void CommitValue()
    {
        OnPropertyChanged(nameof(PreviewBrush));
        if (IsOverridden)
        {
            if (IsImage && SupportsImage && !string.IsNullOrWhiteSpace(ImageFile))
            {
                string stretch = string.IsNullOrWhiteSpace(ImageStretch) ? "UniformToFill" : ImageStretch;
                var brush = new ElementBrushValue(Color, Math.Clamp(Opacity, 0, 1), null, ImageFile, stretch);
                _main.SetElementBrushOverride(_elementId, Kind, brush);
            }
            else
            {
                var grad = IsGradient && SupportsGradient ? BuildGradientSpec() : null;
                var brush = new ElementBrushValue(Color, Math.Clamp(Opacity, 0, 1), grad);
                _main.SetElementBrushOverride(_elementId, Kind, brush);
            }
        }
        else if (_sharedToken != null)
        {
            _sharedToken.Color = Color;
            if (SupportsOpacity)
                _sharedToken.Opacity = Math.Clamp(Opacity, 0, 1);
        }
        else
        {
            // Element property without a shared token (e.g. transparent header button background):
            // editing it automatically creates a per-element override.
            var brush = new ElementBrushValue(Color, Math.Clamp(Opacity, 0, 1));
            _main.SetElementBrushOverride(_elementId, Kind, brush);
            _loading = true;
            IsOverridden = true;
            NotifyModeDependents();
            _loading = false;
        }
    }

    private GradientSpec? BuildGradientSpec()
    {
        if (Stops.Count < 2) return null;
        var ordered = Stops.OrderBy(s => s.Position).ToList();
        var extras = ordered.Skip(1).Select(s => s.Color).Take(GradientSpec.MaxExtraStops).ToList();
        var offsets = ordered.Select(s => Math.Clamp(s.Position / 100.0, 0, 1)).ToList();
        return new GradientSpec(extras, Angle, GradientSpec.IsEven(offsets) ? null : offsets);
    }

    private void LoadStops(IReadOnlyList<(double Offset, Color Color)> stops)
    {
        Stops.Clear();
        int idx = 1;
        foreach (var (off, c) in stops)
        {
            var vm = new ElementGradientStopViewModel(this, c, Math.Round(off * 100))
            {
                Number = idx++,
                CanRemove = stops.Count > 2,
            };
            Stops.Add(vm);
        }
        OnPropertyChanged(nameof(CanAddStop));
        OnPropertyChanged(nameof(StopCountText));
    }

    private void UpdateStopNumbers()
    {
        for (int i = 0; i < Stops.Count; i++)
        {
            Stops[i].Number = i + 1;
            Stops[i].CanRemove = Stops.Count > 2;
        }
        OnPropertyChanged(nameof(CanAddStop));
        OnPropertyChanged(nameof(StopCountText));
    }

    private void NotifyModeDependents()
    {
        OnPropertyChanged(nameof(ModeIndex));
        OnPropertyChanged(nameof(FillMode));
        OnPropertyChanged(nameof(ShowGradientEditor));
        OnPropertyChanged(nameof(ShowImageEditor));
        OnPropertyChanged(nameof(ShowColorControls));
        OnPropertyChanged(nameof(ShowOpacitySlider));
        OnPropertyChanged(nameof(ShowFillModeSwitch));
        OnPropertyChanged(nameof(ShowSharedHint));
        OnPropertyChanged(nameof(SharedHintText));
        OnPropertyChanged(nameof(HasAssets));
        OnPropertyChanged(nameof(PreviewBrush));
    }

    [RelayCommand]
    private async Task AddImageAssetAsync()
    {
        string? added = await _main.PickAndAddSingleImageAssetAsync();
        if (string.IsNullOrWhiteSpace(added)) return;
        _loading = true;
        IsOverridden = true;
        IsGradient = false;
        IsImage = true;
        ImageFile = added;
        _loading = false;
        NotifyModeDependents();
        CommitValue();
    }

    [RelayCommand]
    private void ResetToShared() => SetOverridden(false);

    [RelayCommand]
    private void JumpToSharedToken()
    {
        if (!string.IsNullOrEmpty(SharedTokenKey))
            _main.RequestJumpToToken(SharedTokenKey);
    }

    [RelayCommand]
    private void AddStop()
    {
        if (Stops.Count >= GradientSpec.MaxStops) return;
        var last = Stops.Count > 0 ? Stops[^1].Color : Color;
        var nextColor = ShiftLightness(last, 0.12);
        Stops.Add(new ElementGradientStopViewModel(this, nextColor, 100));
        double[] even = GradientSpec.EvenOffsets(Stops.Count);
        for (int i = 0; i < Stops.Count; i++)
        {
            Stops[i].Silent = true;
            Stops[i].Position = Math.Round(even[i] * 100);
            Stops[i].Silent = false;
        }
        UpdateStopNumbers();
        OnGradientStopChanged();
    }

    internal void RemoveStop(ElementGradientStopViewModel stop)
    {
        if (Stops.Count <= 2) return;
        Stops.Remove(stop);
        UpdateStopNumbers();
        OnGradientStopChanged();
    }

    [RelayCommand]
    private void SwapStops()
    {
        if (Stops.Count < 2) return;
        var colors = Stops.Select(s => s.Color).Reverse().ToList();
        for (int i = 0; i < Stops.Count; i++)
        {
            Stops[i].Silent = true;
            Stops[i].Color = colors[i];
            Stops[i].Silent = false;
        }
        OnGradientStopChanged();
    }

    [RelayCommand]
    private void SetDirection(string? degrees)
    {
        if (double.TryParse(degrees, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out var d))
            Angle = d;
    }
}

/// <summary>One numeric geometry/typography property row (CornerRadius, BorderThickness, FontSize, Opacity).</summary>
public partial class ElementScalarPropertyViewModel : ObservableObject
{
    private readonly MainViewModel _main;
    private readonly string _elementId;
    private bool _loading;

    public ElementPropertySpec Spec { get; }
    public ElementPropertyKind Kind => Spec.Kind;
    public string Label => Spec.Label;
    public string Unit => Spec.Unit;
    public double Min => Spec.Kind == ElementPropertyKind.Opacity ? Spec.Min * 100 : Spec.Min;
    public double Max => Spec.Kind == ElementPropertyKind.Opacity ? Spec.Max * 100 : Spec.Max;
    public double Step => Spec.Kind == ElementPropertyKind.Opacity ? Spec.Step * 100 : Spec.Step;

    [ObservableProperty] private bool _isOverridden;
    [ObservableProperty] private double _value;

    public string StatusBadge => IsOverridden ? "CUSTOM" : "INHERIT";

    public string ValueInput
    {
        get => ColorUtil.FormatNumber(Value);
        set
        {
            if (ColorUtil.TryParseUserNumber(value, out var v))
                Value = Math.Clamp(v, Min, Max);
            Avalonia.Threading.Dispatcher.UIThread.Post(() => OnPropertyChanged(nameof(ValueInput)));
        }
    }

    public ElementScalarPropertyViewModel(MainViewModel main, string elementId, ElementPropertySpec spec)
    {
        _main = main;
        _elementId = elementId;
        Spec = spec;
        SyncFromModel();
    }

    public void SyncFromModel()
    {
        _loading = true;
        try
        {
            var ov = _main.GetElementOverride(_elementId);
            double? raw = ov?.GetScalar(Kind);
            IsOverridden = raw.HasValue;
            double v = raw ?? Spec.DefaultNumeric;
            Value = Kind == ElementPropertyKind.Opacity ? Math.Round(v * 100) : v;
            OnPropertyChanged(nameof(StatusBadge));
            OnPropertyChanged(nameof(ValueInput));
        }
        finally
        {
            _loading = false;
        }
    }

    partial void OnValueChanged(double value)
    {
        OnPropertyChanged(nameof(ValueInput));
        if (_loading) return;
        double stored = Kind == ElementPropertyKind.Opacity ? Math.Clamp(value / 100.0, 0.05, 1.0) : Math.Clamp(value, Spec.Min, Spec.Max);
        IsOverridden = true;
        OnPropertyChanged(nameof(StatusBadge));
        _main.SetElementScalarOverride(_elementId, Kind, stored);
    }

    [RelayCommand]
    private void Reset()
    {
        _main.SetElementScalarOverride(_elementId, Kind, null);
        SyncFromModel();
    }
}

/// <summary>Per-element glow (BoxShadow) controls for shells and cards.</summary>
public partial class ElementGlowViewModel : ObservableObject
{
    private readonly MainViewModel _main;
    private readonly string _elementId;
    private bool _loading;

    /// <summary>0 = Inherit, 1 = On, 2 = Off.</summary>
    [ObservableProperty] private int _modeIndex;
    [ObservableProperty] private Color _glowColor = Color.Parse("#00f0ff");
    [ObservableProperty] private double _glowBlur = 14;

    public bool IsOverridden => ModeIndex != 0;
    public bool ShowGlowControls => ModeIndex == 1;
    public string BlurText => $"{Math.Round(GlowBlur)} px";

    public ElementGlowViewModel(MainViewModel main, string elementId)
    {
        _main = main;
        _elementId = elementId;
        SyncFromModel();
    }

    public void SyncFromModel()
    {
        _loading = true;
        try
        {
            var ov = _main.GetElementOverride(_elementId);
            ModeIndex = ov?.GlowEnabled switch
            {
                true => 1,
                false => 2,
                null => 0,
            };
            GlowColor = ov?.GlowColor ?? _main.TryGetToken("CyberBorderGlow")?.Color ?? Color.Parse("#00f0ff");
            GlowBlur = ov?.GlowBlur ?? 14;
            OnPropertyChanged(nameof(IsOverridden));
            OnPropertyChanged(nameof(ShowGlowControls));
            OnPropertyChanged(nameof(BlurText));
        }
        finally
        {
            _loading = false;
        }
    }

    partial void OnModeIndexChanged(int value)
    {
        OnPropertyChanged(nameof(IsOverridden));
        OnPropertyChanged(nameof(ShowGlowControls));
        if (_loading) return;
        Commit();
    }

    partial void OnGlowColorChanged(Color value)
    {
        if (!_loading && ModeIndex == 1) Commit();
    }

    partial void OnGlowBlurChanged(double value)
    {
        OnPropertyChanged(nameof(BlurText));
        if (!_loading && ModeIndex == 1) Commit();
    }

    private void Commit()
    {
        bool? enabled = ModeIndex switch { 1 => true, 2 => false, _ => null };
        _main.SetElementGlowOverride(_elementId, enabled, enabled == true ? GlowColor : null, enabled == true ? GlowBlur : null);
    }

    [RelayCommand]
    private void Reset()
    {
        ModeIndex = 0;
    }
}

/// <summary>
/// ViewModel for the Right-Hand Element Inspector in Theme Creator v2.0.
/// Shows Theme Overview when no element is selected, or focused per-element controls when an element is selected.
/// </summary>
public partial class ElementInspectorViewModel : ObservableObject
{
    public MainViewModel Main { get; }

    public ElementDefinition? SelectedDefinition { get; private set; }
    public string? SelectedElementId => SelectedDefinition?.Id;
    public bool HasSelection => SelectedDefinition != null;
    public string SelectedLabel => SelectedDefinition?.Label ?? "No element selected";
    public string SelectedSelector => SelectedDefinition?.Selector ?? string.Empty;
    public string SelectedCategory => SelectedDefinition?.Category ?? string.Empty;
    public bool HasParent => SelectedDefinition?.ParentId != null;
    public string ParentLabel => SelectedDefinition?.ParentId is { } pid && ElementCatalog.ById.TryGetValue(pid, out var p) ? p.Label : string.Empty;
    public bool HasBackgroundImageShortcut => SelectedDefinition?.HasBackgroundImageShortcut == true;

    [ObservableProperty] private bool _isSelectedCustomized;
    [ObservableProperty] private int _selectedOverrideCount;
    [ObservableProperty] private int _previewStateIndex;

    public bool SupportsStates => SelectedDefinition is { SupportedStates.Count: > 1 };
    public bool ShowHoverState => SelectedDefinition?.SupportedStates.Contains(ElementVisualState.Hover) == true;
    public bool ShowPressedState => SelectedDefinition?.SupportedStates.Contains(ElementVisualState.Pressed) == true;
    public bool ShowFocusState => SelectedDefinition?.SupportedStates.Contains(ElementVisualState.Focus) == true;

    public ElementVisualState ActiveVisualState => PreviewStateIndex switch
    {
        1 => ElementVisualState.Hover,
        2 => ElementVisualState.Pressed,
        3 => ElementVisualState.Focus,
        _ => ElementVisualState.Normal,
    };

    public ObservableCollection<ElementBreadcrumbItem> Breadcrumbs { get; } = new();
    public ObservableCollection<ElementBrushPropertyViewModel> VisibleBrushProperties { get; } = new();
    public ObservableCollection<ElementScalarPropertyViewModel> ScalarProperties { get; } = new();

    public bool HasBrushProperties => VisibleBrushProperties.Count > 0;
    public bool HasScalarProperties => ScalarProperties.Count > 0;
    public bool SupportsGlow => SelectedDefinition?.SupportsGlow == true;
    public ElementGlowViewModel? Glow { get; private set; }

    private readonly List<ElementBrushPropertyViewModel> _allBrushProps = new();

    public ElementInspectorViewModel(MainViewModel main)
    {
        Main = main;
    }

    public void BindElement(ElementDefinition? def)
    {
        SelectedDefinition = def;
        PreviewStateIndex = 0;

        Breadcrumbs.Clear();
        _allBrushProps.Clear();
        VisibleBrushProperties.Clear();
        ScalarProperties.Clear();
        Glow = null;

        if (def != null)
        {
            var ancestors = ElementCatalog.GetAncestors(def.Id);
            for (int i = 0; i < ancestors.Count; i++)
            {
                string ancestorId = ancestors[i].Id;
                Breadcrumbs.Add(new ElementBreadcrumbItem(
                    ancestorId,
                    ancestors[i].Label,
                    i == ancestors.Count - 1,
                    new RelayCommand(() => Main.SelectElement(ancestorId, switchViewIfNeeded: true))));
            }

            foreach (var spec in def.Properties)
            {
                if (spec.IsBrush)
                    _allBrushProps.Add(new ElementBrushPropertyViewModel(Main, def.Id, spec));
                else
                    ScalarProperties.Add(new ElementScalarPropertyViewModel(Main, def.Id, spec));
            }

            if (def.SupportsGlow)
                Glow = new ElementGlowViewModel(Main, def.Id);

            RebuildVisibleBrushProperties();
        }

        RefreshOverrideStatus();
        NotifyAllSelectionProperties();
    }

    public void SyncValuesFromModel()
    {
        foreach (var b in _allBrushProps) b.SyncFromModel();
        foreach (var s in ScalarProperties) s.SyncFromModel();
        Glow?.SyncFromModel();
        RefreshOverrideStatus();
    }

    public void NotifyAssetsChanged()
    {
        foreach (var b in _allBrushProps) b.NotifyAssetsChanged();
    }

    public void RefreshOverrideStatus()
    {
        if (SelectedDefinition == null)
        {
            SelectedOverrideCount = 0;
            IsSelectedCustomized = false;
            return;
        }
        int count = Main.GetElementOverride(SelectedDefinition.Id)?.ActiveOverrideCount ?? 0;
        if (count == 0 && Main.AprmBoxEnabled && SelectedDefinition.Id is "PowerBanner" or "MainPowerReadout" or "MainPowerBar")
            count = 1;
        SelectedOverrideCount = count;
        IsSelectedCustomized = count > 0;
    }

    partial void OnPreviewStateIndexChanged(int value)
    {
        OnPropertyChanged(nameof(ActiveVisualState));
        RebuildVisibleBrushProperties();
        Main.OnInspectorStateChanged();
    }

    private void RebuildVisibleBrushProperties()
    {
        VisibleBrushProperties.Clear();
        var state = ActiveVisualState;
        foreach (var b in _allBrushProps)
        {
            if (b.State == state)
                VisibleBrushProperties.Add(b);
        }
        OnPropertyChanged(nameof(HasBrushProperties));
    }

    private void NotifyAllSelectionProperties()
    {
        OnPropertyChanged(nameof(SelectedDefinition));
        OnPropertyChanged(nameof(SelectedElementId));
        OnPropertyChanged(nameof(HasSelection));
        OnPropertyChanged(nameof(SelectedLabel));
        OnPropertyChanged(nameof(SelectedSelector));
        OnPropertyChanged(nameof(SelectedCategory));
        OnPropertyChanged(nameof(HasParent));
        OnPropertyChanged(nameof(ParentLabel));
        OnPropertyChanged(nameof(HasBackgroundImageShortcut));
        OnPropertyChanged(nameof(SupportsStates));
        OnPropertyChanged(nameof(ShowHoverState));
        OnPropertyChanged(nameof(ShowPressedState));
        OnPropertyChanged(nameof(ShowFocusState));
        OnPropertyChanged(nameof(ActiveVisualState));
        OnPropertyChanged(nameof(HasBrushProperties));
        OnPropertyChanged(nameof(HasScalarProperties));
        OnPropertyChanged(nameof(SupportsGlow));
        OnPropertyChanged(nameof(Glow));
    }

    [RelayCommand]
    private void SetPreviewState(string? indexText)
    {
        if (int.TryParse(indexText, out int idx))
            PreviewStateIndex = Math.Clamp(idx, 0, 3);
    }

    [RelayCommand]
    private void SelectElement(string? id)
    {
        if (!string.IsNullOrEmpty(id))
            Main.SelectElement(id, switchViewIfNeeded: true);
    }

    [RelayCommand]
    private void SelectParent()
    {
        if (SelectedDefinition?.ParentId is { } pid)
            Main.SelectElement(pid, switchViewIfNeeded: false);
    }

    [RelayCommand]
    private void Deselect() => Main.SelectElement(null);

    [RelayCommand]
    private void ResetSelectedElement()
    {
        if (SelectedElementId != null)
            Main.ClearElementOverride(SelectedElementId);
    }

    [RelayCommand]
    private void OpenImagesDrawer() => Main.OpenDrawer(MainViewModel.DrawerImages);

    [RelayCommand]
    private void OpenPaletteDrawer() => Main.OpenDrawer(MainViewModel.DrawerPalette);

    [RelayCommand]
    private void OpenLayersDrawer() => Main.OpenDrawer(MainViewModel.DrawerLayers);
}
