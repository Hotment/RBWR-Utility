using System.Collections.ObjectModel;
using Avalonia.Media;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using RbwrThemeCreator.Models;
using RbwrThemeCreator.Services;

namespace RbwrThemeCreator.ViewModels;

public partial class MainViewModel
{
    public const int DrawerLayers = 0;
    public const int DrawerPalette = 1;
    public const int DrawerFonts = 2;
    public const int DrawerShape = 3;
    public const int DrawerImages = 4;
    public const int DrawerTheme = 5;
    public const int DrawerAdvanced = 6;
    public const int DrawerCode = 7;
    public const int DrawerOverlay = 8;
    public const int DrawerSettings = 9;
    public const int DrawerGuide = 10;

    private static readonly string[] DrawerTitles =
    [
        "LAYERS", "PALETTE", "FONTS", "SHAPE", "IMAGES",
        "THEME", "ADVANCED", "THEME.AXAML", "OVERLAY", "SETTINGS", "GUIDE",
    ];

    private readonly Dictionary<string, ElementOverride> _elementOverrides = new(StringComparer.Ordinal);
    private readonly Dictionary<string, ElementLayerItemViewModel> _layerById = new(StringComparer.Ordinal);

    public ElementInspectorViewModel Inspector { get; private set; } = null!;
    public ObservableCollection<ElementLayerItemViewModel> LayerItems { get; } = new();
    public ObservableCollection<ElementLayerItemViewModel> CustomizedElements { get; } = new();

    public event EventHandler? SelectionChanged;
    public event Action<string>? RequestJumpToTokenEvent;

    // ---------- Canvas-First Studio workspace state ----------
    [ObservableProperty] private bool _leftDrawerOpen;
    [ObservableProperty] private int _activeDrawerIndex;
    [ObservableProperty] private bool _inspectorOpen = true;
    [ObservableProperty] private double _leftDrawerWidth = 420;
    [ObservableProperty] private bool _isInteractMode;

    // ---------- Layers drawer filters ----------
    [ObservableProperty] private string _layerSearch = string.Empty;
    [ObservableProperty] private bool _layerCustomizedOnly;
    [ObservableProperty] private bool _layerCurrentViewOnly;
    [ObservableProperty] private bool _hasNoLayerResults;
    [ObservableProperty] private int _customizedElementCount;

    public bool HasCustomizedElements => CustomizedElementCount > 0;
    public string CustomizedCountBadge => CustomizedElementCount == 0 ? string.Empty : CustomizedElementCount.ToString();
    public string ActiveDrawerTitle => ActiveDrawerIndex >= 0 && ActiveDrawerIndex < DrawerTitles.Length ? DrawerTitles[ActiveDrawerIndex] : "LAYERS";
    public int CanvasModeIndex
    {
        get => IsInteractMode ? 1 : 0;
        set => IsInteractMode = value == 1;
    }

    public bool IsLayersActive => LeftDrawerOpen && ActiveDrawerIndex == DrawerLayers;
    public bool IsPaletteActive => LeftDrawerOpen && ActiveDrawerIndex == DrawerPalette;
    public bool IsFontsActive => LeftDrawerOpen && ActiveDrawerIndex == DrawerFonts;
    public bool IsShapeActive => LeftDrawerOpen && ActiveDrawerIndex == DrawerShape;
    public bool IsImagesActive => LeftDrawerOpen && ActiveDrawerIndex == DrawerImages;
    public bool IsThemeActive => LeftDrawerOpen && ActiveDrawerIndex == DrawerTheme;
    public bool IsAdvancedActive => LeftDrawerOpen && ActiveDrawerIndex == DrawerAdvanced;
    public bool IsCodeActive => LeftDrawerOpen && ActiveDrawerIndex == DrawerCode;
    public bool IsOverlayActive => LeftDrawerOpen && ActiveDrawerIndex == DrawerOverlay;
    public bool IsSettingsActive => LeftDrawerOpen && ActiveDrawerIndex == DrawerSettings;
    public bool IsGuideActive => LeftDrawerOpen && ActiveDrawerIndex == DrawerGuide;

    private void InitializeStudio()
    {
        Inspector = new ElementInspectorViewModel(this);
        foreach (var def in ElementCatalog.All)
        {
            var item = new ElementLayerItemViewModel(this, def);
            LayerItems.Add(item);
            _layerById[def.Id] = item;
        }

        var s = CreatorSettings.Current;
#pragma warning disable MVVMTK0034
        _leftDrawerOpen = s.LeftDrawerOpen;
        _activeDrawerIndex = Math.Clamp(s.ActiveDrawerTab, 0, DrawerTitles.Length - 1);
        _inspectorOpen = s.InspectorOpen;
        _leftDrawerWidth = Math.Clamp(s.LeftDrawerWidth, 340, 640);
#pragma warning restore MVVMTK0034
    }

    public TokenViewModel? TryGetToken(string key) => _tokens.TryGetValue(key, out var vm) ? vm : null;

    public ElementOverride? GetElementOverride(string elementId) =>
        _elementOverrides.TryGetValue(elementId, out var ov) && !ov.IsEmpty ? ov : null;

    public IReadOnlyDictionary<string, ElementOverride> GetAllElementOverrides() => _elementOverrides;

    public void SelectElement(string? elementId, bool switchViewIfNeeded = false)
    {
        ElementDefinition? def = !string.IsNullOrEmpty(elementId) && ElementCatalog.ById.TryGetValue(elementId, out var found)
            ? found
            : null;

        if (def != null && switchViewIfNeeded && PreviewMode != Views.OverlayPreview.ModeAll && PreviewMode != def.ViewMode)
            PreviewMode = def.ViewMode;

        foreach (var item in LayerItems)
            item.IsSelected = def != null && item.Id == def.Id;

        Inspector.BindElement(def);
        if (def != null && !InspectorOpen)
            InspectorOpen = true;

        SelectionChanged?.Invoke(this, EventArgs.Empty);
        Refresh();

        if (def != null)
            SetStatus($"Selected {def.Label} ({def.Selector}). Edit shared tokens or switch any property to ONLY THIS.");
        else
            SetStatus("Selection cleared. Click any element on the canvas to style it individually.");
    }

    internal void OnInspectorStateChanged()
    {
        SelectionChanged?.Invoke(this, EventArgs.Empty);
        Refresh();
    }

    internal void RequestJumpToToken(string tokenKey)
    {
        OpenDrawer(DrawerPalette);
        RequestJumpToTokenEvent?.Invoke(tokenKey);
    }

    public void SetElementBrushOverride(string elementId, ElementPropertyKind kind, ElementBrushValue? value)
    {
        if (!ElementCatalog.ById.ContainsKey(elementId)) return;
        if (value == null)
        {
            ClearElementBrushOverride(elementId, kind);
            return;
        }

        if (!_elementOverrides.TryGetValue(elementId, out var ov))
            _elementOverrides[elementId] = ov = new ElementOverride();
        ov.SetBrush(kind, value);
        OnElementOverridesChanged();
    }

    public void ClearElementBrushOverride(string elementId, ElementPropertyKind kind)
    {
        if (_elementOverrides.TryGetValue(elementId, out var ov))
        {
            ov.SetBrush(kind, null);
            if (ov.IsEmpty)
                _elementOverrides.Remove(elementId);
        }

        // Also clear legacy AprmBox if user reverts PowerBanner/MainPowerReadout/MainPowerBar to Shared
        if (AprmBoxEnabled && ((elementId == "PowerBanner" && kind == ElementPropertyKind.BorderBrush)
            || (elementId == "MainPowerReadout" && kind == ElementPropertyKind.Foreground)
            || (elementId == "MainPowerBar" && kind == ElementPropertyKind.Foreground)))
        {
            AprmBoxEnabled = false;
        }

        OnElementOverridesChanged();
    }

    internal void ClearRemovedAssetFromElementOverrides(string fileName)
    {
        bool changed = false;
        var empty = new List<string>();
        foreach (var (elementId, ov) in _elementOverrides)
        {
            foreach (var kind in ElementOverride.AllBrushKinds)
            {
                if (ov.GetBrush(kind) is { IsImage: true } b
                    && string.Equals(b.ImageFile, fileName, StringComparison.OrdinalIgnoreCase))
                {
                    ov.SetBrush(kind, null);
                    changed = true;
                }
            }
            if (ov.IsEmpty)
                empty.Add(elementId);
        }
        foreach (var id in empty)
            _elementOverrides.Remove(id);

        Inspector?.NotifyAssetsChanged();
        if (changed)
            OnElementOverridesChanged();
    }

    public void SetElementScalarOverride(string elementId, ElementPropertyKind kind, double? value)
    {
        if (!ElementCatalog.ById.ContainsKey(elementId)) return;
        if (value == null)
        {
            if (_elementOverrides.TryGetValue(elementId, out var ov))
            {
                ov.SetScalar(kind, null);
                if (ov.IsEmpty) _elementOverrides.Remove(elementId);
            }
        }
        else
        {
            if (!_elementOverrides.TryGetValue(elementId, out var ov))
                _elementOverrides[elementId] = ov = new ElementOverride();
            ov.SetScalar(kind, value);
        }
        OnElementOverridesChanged();
    }

    public void SetElementGlowOverride(string elementId, bool? enabled, Color? color, double? blur)
    {
        if (!ElementCatalog.ById.ContainsKey(elementId)) return;
        if (enabled == null)
        {
            if (_elementOverrides.TryGetValue(elementId, out var ov))
            {
                ov.GlowEnabled = null;
                ov.GlowColor = null;
                ov.GlowBlur = null;
                if (ov.IsEmpty) _elementOverrides.Remove(elementId);
            }
        }
        else
        {
            if (!_elementOverrides.TryGetValue(elementId, out var ov))
                _elementOverrides[elementId] = ov = new ElementOverride();
            ov.GlowEnabled = enabled;
            ov.GlowColor = color;
            ov.GlowBlur = blur;
        }
        OnElementOverridesChanged();
    }

    public void ClearElementOverride(string elementId)
    {
        bool removed = _elementOverrides.Remove(elementId);
        if (AprmBoxEnabled && elementId is "PowerBanner" or "MainPowerReadout" or "MainPowerBar")
        {
            AprmBoxEnabled = false;
            removed = true;
        }
        if (!removed) return;

        OnElementOverridesChanged();
        if (Inspector.SelectedElementId == elementId)
            Inspector.SyncValuesFromModel();
        SetStatus($"Reset per-element overrides on {elementId}.");
    }

    [RelayCommand]
    public void ResetAllElementOverrides()
    {
        if (_elementOverrides.Count == 0 && !AprmBoxEnabled) return;
        _elementOverrides.Clear();
        AprmBoxEnabled = false;
        OnElementOverridesChanged();
        Inspector.SyncValuesFromModel();
        SetStatus("All per-element overrides cleared.");
    }

    private void OnElementOverridesChanged()
    {
        SyncElementOverrideIndicators();
        EnsureMinOverlayForElementOverrides();
        Inspector.RefreshOverrideStatus();
        SelectionChanged?.Invoke(this, EventArgs.Empty);
        OnEdited();
    }

    private void LoadElementOverridesFromState(Dictionary<string, ElementOverride> overrides)
    {
        _elementOverrides.Clear();
        foreach (var (id, ov) in overrides)
        {
            if (ElementCatalog.ById.ContainsKey(id) && !ov.IsEmpty)
                _elementOverrides[id] = ov.Clone();
        }
        SyncElementOverrideIndicators();
        Inspector.SyncValuesFromModel();
    }

    private void SyncElementOverrideIndicators()
    {
        CustomizedElements.Clear();
        int count = 0;
        foreach (var item in LayerItems)
        {
            int n = _elementOverrides.TryGetValue(item.Id, out var ov) ? ov.ActiveOverrideCount : 0;
            if (n == 0 && AprmBoxEnabled && item.Id is "PowerBanner" or "MainPowerReadout" or "MainPowerBar")
                n = 1;
            item.OverrideCount = n;
            if (n > 0)
            {
                count++;
                CustomizedElements.Add(item);
            }
        }
        CustomizedElementCount = count;
        OnPropertyChanged(nameof(HasCustomizedElements));
        OnPropertyChanged(nameof(CustomizedCountBadge));
        ApplyLayerFilters();
    }

    private void ApplyLayerFilters()
    {
        string q = (LayerSearch ?? string.Empty).Trim();
        int visible = 0;
        foreach (var item in LayerItems)
        {
            bool match = true;
            if (LayerCustomizedOnly && !item.IsCustomized)
                match = false;
            if (match && LayerCurrentViewOnly && PreviewMode != Views.OverlayPreview.ModeAll && item.ViewMode != PreviewMode)
                match = false;
            if (match && q.Length > 0)
            {
                match = item.Label.Contains(q, StringComparison.OrdinalIgnoreCase)
                    || item.Id.Contains(q, StringComparison.OrdinalIgnoreCase)
                    || item.Group.Contains(q, StringComparison.OrdinalIgnoreCase)
                    || item.Category.Contains(q, StringComparison.OrdinalIgnoreCase)
                    || item.Selector.Contains(q, StringComparison.OrdinalIgnoreCase);
            }
            item.IsMatch = match;
            if (match) visible++;
        }
        HasNoLayerResults = visible == 0;
    }

    partial void OnLayerSearchChanged(string value) => ApplyLayerFilters();
    partial void OnLayerCustomizedOnlyChanged(bool value) => ApplyLayerFilters();
    partial void OnLayerCurrentViewOnlyChanged(bool value) => ApplyLayerFilters();

    [RelayCommand]
    private void ClearLayerSearch() => LayerSearch = string.Empty;

    partial void OnLeftDrawerOpenChanged(bool value)
    {
        CreatorSettings.Current.LeftDrawerOpen = value;
        CreatorSettings.Current.Save();
        NotifyDrawerNavState();
    }

    partial void OnActiveDrawerIndexChanged(int value)
    {
        CreatorSettings.Current.ActiveDrawerTab = value;
        CreatorSettings.Current.Save();
        OnPropertyChanged(nameof(ActiveDrawerTitle));
        NotifyDrawerNavState();
    }

    partial void OnInspectorOpenChanged(bool value)
    {
        CreatorSettings.Current.InspectorOpen = value;
        CreatorSettings.Current.Save();
    }

    partial void OnLeftDrawerWidthChanged(double value)
    {
        if (value is >= 340 and <= 640)
        {
            CreatorSettings.Current.LeftDrawerWidth = Math.Round(value);
            CreatorSettings.Current.Save();
        }
    }

    partial void OnIsInteractModeChanged(bool value)
    {
        OnPropertyChanged(nameof(CanvasModeIndex));
        SetStatus(value
            ? "INTERACT mode: test buttons, sliders and text inputs directly. Hold Ctrl+click to select an element."
            : "SELECT mode: click any element on the canvas to inspect and style it individually.");
    }

    private void NotifyDrawerNavState()
    {
        OnPropertyChanged(nameof(IsLayersActive));
        OnPropertyChanged(nameof(IsPaletteActive));
        OnPropertyChanged(nameof(IsFontsActive));
        OnPropertyChanged(nameof(IsShapeActive));
        OnPropertyChanged(nameof(IsImagesActive));
        OnPropertyChanged(nameof(IsThemeActive));
        OnPropertyChanged(nameof(IsAdvancedActive));
        OnPropertyChanged(nameof(IsCodeActive));
        OnPropertyChanged(nameof(IsOverlayActive));
        OnPropertyChanged(nameof(IsSettingsActive));
        OnPropertyChanged(nameof(IsGuideActive));
    }

    public void OpenDrawer(int tabIndex)
    {
        ActiveDrawerIndex = Math.Clamp(tabIndex, 0, DrawerTitles.Length - 1);
        LeftDrawerOpen = true;
    }

    [RelayCommand]
    private void ToggleDrawerTab(string? indexText)
    {
        if (!int.TryParse(indexText, out int idx)) return;
        idx = Math.Clamp(idx, 0, DrawerTitles.Length - 1);
        if (LeftDrawerOpen && ActiveDrawerIndex == idx)
            LeftDrawerOpen = false;
        else
        {
            ActiveDrawerIndex = idx;
            LeftDrawerOpen = true;
        }
    }

    [RelayCommand]
    private void ToggleLeftDrawer() => LeftDrawerOpen = !LeftDrawerOpen;

    [RelayCommand]
    private void ToggleInspector() => InspectorOpen = !InspectorOpen;

    [RelayCommand]
    private void ToggleInteractMode() => IsInteractMode = !IsInteractMode;
}
