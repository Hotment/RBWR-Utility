using Avalonia;
using Avalonia.Controls;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.Styling;
using Avalonia.Threading;
using RbwrThemeCreator.Models;
using RbwrThemeCreator.Services;

namespace RbwrThemeCreator.Views;

/// <summary>
/// Theme thumbnails (preview.png): the overlay's Theme Manager shows them next to each theme name.
///  - Save / Export / Install write one for the edited theme.
///  - When a theme without one is opened, it is created right away.
///  - On start-up, installed overlay themes without one get one (older themes made before thumbnails).
/// Each thumbnail is rendered off screen with the theme's own styles, so the live preview never flickers.
/// A toast in the bottom-right corner says when thumbnails were created.
/// </summary>
public partial class MainWindow
{
    private const double ThumbnailScale = 1.5;
    private int _toastVersion;

    /// <summary>preview.png bytes for <paramref name="state"/> (MONITOR view, overlay window only), or null.</summary>
    private byte[]? RenderThemeThumbnail(ThemeState state) =>
        RenderPreviewPng(state, OverlayPreview.ModeMonitor, ThumbnailScale, backdrop: null)?.PngBytes;

    /// <summary>
    /// Renders any preview mode (0=MONITOR, 1=CONFIG, 2=COMPACT, 3=TABLET, 4=ALL) off-screen
    /// using the theme's own styles without disturbing the live preview viewport.
    /// </summary>
    public PreviewRenderResult? RenderPreviewPng(ThemeState state, int mode, double scale = 1.5, int? backdrop = null)
    {
        List<Bitmap>? bitmaps = null;
        var host = new Border();
        var zoomHost = new LayoutTransformControl();
        double safeScale = Math.Clamp(double.IsFinite(scale) ? scale : 1.5, 0.5, 2.5);
        int safeMode = Math.Clamp(mode, OverlayPreview.ModeMonitor, OverlayPreview.ModeAll);
        bool hasBackdrop = backdrop is >= 0 and <= 3;

        try
        {
            string xaml = ThemeXamlGenerator.Generate(state);
            (Styles styles, bitmaps) = ThemeValidator.Load(xaml, rel => ResolveStateFile(state, rel));

            var preview = new OverlayPreview();
            preview.SetMode(safeMode);
            if (!hasBackdrop && preview.FindControl<Grid>("PreviewRoot") is { } previewRoot)
                previewRoot.Margin = new Thickness(0);

            host.Child = preview;
            if (hasBackdrop)
            {
                host.Background = CreateBackdropBrush(backdrop!.Value);
                host.Padding = new Thickness(18);
            }

            // Same stack as the live preview: overlay base styles, theme styles, then preview-only shell mirror.
            if (_baseStyles != null)
                host.Styles.Add(BuiltInThemes.LoadPreviewBaseStyles());
            host.Styles.Add(styles);
            try
            {
                string helperXaml = ThemeXamlGenerator.GeneratePreviewHelperXaml(state, null, ElementVisualState.Normal);
                host.Styles.Add(Avalonia.Markup.Xaml.AvaloniaRuntimeXamlLoader.Parse<Styles>(helperXaml));
            }
            catch
            {
                // optional preview helper
            }
            preview.ApplyAprmBoxOverride(styles);

            // Scale via LayoutTransformControl and render at 96 DPI: passing a non-96 DPI to
            // RenderTargetBitmap causes Avalonia 11 to double-scale BoxShadow child layers when
            // ShellGlow is enabled.
            zoomHost.LayoutTransform = Math.Abs(safeScale - 1.0) > 0.001
                ? new ScaleTransform(safeScale, safeScale)
                : null;
            zoomHost.Child = host;

            ThumbRenderHost.Children.Add(zoomHost);
            UpdateLayout();

            var size = zoomHost.Bounds.Size;
            if (size.Width < 1 || size.Height < 1)
                size = zoomHost.DesiredSize;
            if (size.Width < 1 || size.Height < 1)
                return null;

            int pxW = Math.Max(1, (int)Math.Ceiling(size.Width));
            int pxH = Math.Max(1, (int)Math.Ceiling(size.Height));

            using var rtb = new RenderTargetBitmap(new PixelSize(pxW, pxH), new Vector(96, 96));
            rtb.Render(zoomHost);
            using var ms = new MemoryStream();
            rtb.Save(ms, new PngBitmapEncoderOptions());
            return new PreviewRenderResult(ms.ToArray(), pxW, pxH);
        }
        catch
        {
            return null;
        }
        finally
        {
            ThumbRenderHost.Children.Remove(zoomHost);
            zoomHost.Child = null;
            host.Child = null;
            if (bitmaps != null)
            {
                foreach (var b in bitmaps)
                {
                    try { b.Dispose(); } catch { /* already drawn */ }
                }
            }
        }
    }

    /// <summary>"fonts/x.ttf#Family" / "assets/x.png" -> a preview copy of that file of the theme.</summary>
    private static string? ResolveStateFile(ThemeState state, string relative)
    {
        string rel = relative.Replace('\\', '/');
        IEnumerable<ThemeFile> files;
        string name;
        if (rel.StartsWith("fonts/", StringComparison.OrdinalIgnoreCase))
        {
            files = state.Fonts;
            name = rel[6..];
        }
        else if (rel.StartsWith("assets/", StringComparison.OrdinalIgnoreCase))
        {
            files = state.Assets;
            name = rel[7..];
        }
        else
        {
            return null;
        }
        var file = files.FirstOrDefault(f => f.FileName.Equals(name, StringComparison.OrdinalIgnoreCase));
        return file != null && File.Exists(file.SourcePath) ? FontTools.GetPreviewCopy(file.SourcePath) : null;
    }

    /// <summary>Writes preview.png into <paramref name="folder"/> when it has none. True when one was created.</summary>
    private bool CreateMissingThumbnail(string folder, Func<ThemeState> loadState)
    {
        string target = Path.Combine(folder, ThemeExporter.PreviewFileName);
        if (File.Exists(target) || !Directory.Exists(folder))
            return false;
        try
        {
            var png = RenderThemeThumbnail(loadState());
            if (png == null) return false;
            File.WriteAllBytes(target, png);
            return true;
        }
        catch
        {
            return false; // read-only folder, theme that cannot be loaded, ...
        }
    }

    /// <summary>A theme was opened from a folder: give it a thumbnail if it has none yet.</summary>
    private void OnThemeFolderOpened()
    {
        if (_vm?.CurrentFolder is not { } folder) return;
        if (!CreatorSettings.Current.AutoCreateThumbnails) return; // SETTINGS → Auto-create thumbnails
        if (File.Exists(Path.Combine(folder, ThemeExporter.PreviewFileName))) return;

        // After the preview refresh that follows loading, so the state is complete.
        Dispatcher.UIThread.Post(() =>
        {
            if (_vm == null || _vm.CurrentFolder != folder) return;
            if (CreateMissingThumbnail(folder, () => _vm.BuildState()))
            {
                string name = string.IsNullOrWhiteSpace(_vm.ThemeName) ? Path.GetFileName(folder) : _vm.ThemeName;
                ShowToast("THUMBNAIL CREATED", $"{name}: preview.png saved in the theme folder.");
            }
        }, DispatcherPriority.Background);
    }

    /// <summary>
    /// Start-up pass over the overlay's installed themes: every theme without preview.png gets one.
    /// One theme per dispatcher turn at background priority, so the window stays responsive.
    /// </summary>
    private async Task CreateMissingInstalledThumbnailsAsync()
    {
        if (_vm == null) return;
        var themes = _vm.InstalledThemes.ToList();
        var created = new List<string>();

        foreach (var theme in themes)
        {
            await Dispatcher.UIThread.InvokeAsync(() => { }, DispatcherPriority.Background);
            if (CreateMissingThumbnail(theme.Directory, () => ThemeImporter.Load(theme.Directory, BuiltInThemes.Cyberpunk)))
                created.Add(theme.Name);
        }

        if (created.Count == 1)
            ShowToast("THUMBNAIL CREATED", $"{created[0]}: preview.png added for the overlay's Theme Manager.");
        else if (created.Count > 1)
            ShowToast("THUMBNAILS CREATED", $"{created.Count} installed themes got a preview.png for the overlay's Theme Manager.");
    }

    private DispatcherTimer? _cardThumbTimer;

    /// <summary>
    /// THEME tab card: refreshes its thumbnail a moment after the preview changed (debounced, so
    /// dragging a colour slider does not render on every step).
    /// </summary>
    private void QueueThemeCardThumbnail()
    {
        _cardThumbTimer ??= new DispatcherTimer(TimeSpan.FromMilliseconds(600), DispatcherPriority.Background, (_, _) =>
        {
            _cardThumbTimer!.Stop();
            UpdateThemeCardThumbnail();
        });
        _cardThumbTimer.Stop();
        _cardThumbTimer.Start();
    }

    private void UpdateThemeCardThumbnail()
    {
        Bitmap? image = null;
        try
        {
            // The user's own thumbnail image.
            if (_vm?.CustomThumbnailPath is { } custom)
            {
                image = PreviewImage.TryLoad(custom, 120);
            }
            // Cheap path: the MONITOR window of the live preview, when it is on screen.
            else if (Preview.FindControl<Control>("DetailedShell") is { IsEffectivelyVisible: true, Bounds.Width: >= 1 } shell)
            {
                // Rendered at half size, then turned into a plain 96-DPI bitmap: a low-DPI
                // RenderTargetBitmap is not drawn reliably by an Image.
                const double scale = 0.5;
                using var rtb = new RenderTargetBitmap(
                    new PixelSize((int)Math.Ceiling(shell.Bounds.Width * scale), (int)Math.Ceiling(shell.Bounds.Height * scale)),
                    new Vector(96 * scale, 96 * scale));
                rtb.Render(shell);
                using var ms = new MemoryStream();
                rtb.Save(ms, new PngBitmapEncoderOptions());
                ms.Position = 0;
                image = Bitmap.DecodeToWidth(ms, 120, BitmapInterpolationMode.HighQuality); // ~56 px shown; sharp at 200%
            }
            // Another view is shown: render the MONITOR view off screen instead.
            else if (_vm != null && RenderThemeThumbnail(_vm.BuildState()) is { } png)
            {
                using var ms = new MemoryStream(png);
                image = Bitmap.DecodeToWidth(ms, 120, BitmapInterpolationMode.HighQuality);
            }
        }
        catch
        {
            image = null;
        }

        var old = ThemeCardThumb.Source as IDisposable;
        ThemeCardThumb.Source = image;
        // The same thumbnail in the preview's CONFIG theme list, like the overlay shows it.
        if (Preview.FindControl<Image>("ThemeComboThumb") is { } comboThumb)
            comboThumb.Source = image;
        old?.Dispose();
    }

    /// <summary>Shows the bottom-right toast for a few seconds.</summary>
    public void ShowToast(string title, string message, bool warning = false)
    {
        int version = ++_toastVersion;
        ToastTitle.Text = title;
        ToastText.Text = message;
        // Green = done, gold = warning.
        string accent = warning ? "EdGold" : "EdGreen";
        if (this.TryFindResource(accent, out var brush) && brush is Avalonia.Media.IBrush b)
        {
            ToastTitle.Foreground = b;
            ToastBar.Background = b;
        }
        Toast.Classes.Set("warning", warning);
        Toast.IsVisible = true;
        Dispatcher.UIThread.Post(() => Toast.Opacity = 1, DispatcherPriority.Background);

        DispatcherTimer.RunOnce(() =>
        {
            if (version != _toastVersion) return;
            Toast.Opacity = 0;
            DispatcherTimer.RunOnce(() =>
            {
                if (version == _toastVersion) Toast.IsVisible = false;
            }, TimeSpan.FromMilliseconds(300));
        }, TimeSpan.FromSeconds(4.5));
    }
}
