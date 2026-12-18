# RBWR Theme Creator v2.0

A standalone Canvas-First visual theme studio for the RBWR APRM Calculator overlay. It outputs the exact
format the overlay loads: `theme.json`, `theme.axaml`, `fonts/`, `assets/`, and `preview.png`.

## Run

```bash
dotnet run --project RbwrThemeCreator
```

Publish a single-file build:

```bash
dotnet publish RbwrThemeCreator -c Release -r win-x64 --self-contained -p:PublishSingleFile=true
```

**How to use every feature: see the [User Guide](GUIDE.md).**

## Key Features (v2.0)

- **Canvas-First Studio Workspace**: Live interactive preview takes center stage with zoom, pan, fit,
  backdrop switcher, **SELECT / INTERACT** mode toggle, floating element breadcrumbs, and a collapsible
  left activity rail + resizable drawer.
- **Click-to-Edit Element Inspector**: Click any element across MONITOR, CONFIG, COMPACT (plus Tooltip),
  and OPERATOR TABLET to inspect only the tokens and geometry properties that affect it.
- **True Per-Element Styling (`SHARED` vs. `ONLY THIS`)**: Decouple any individual card, button, text
  readout, progress bar, slider, badge, tooltip, or window shell from shared tokens with custom solid
  colours, opacity, multi-stop linear gradients, hover/pressed/focus states, corner radius, border
  thickness, font size, element opacity, and BoxShadow glow.
- **Interactive State Preview**: Preview and edit `NORMAL`, `HOVER`, `PRESSED`, and `FOCUS` states
  directly on the live canvas.
- **Layers & Element Tree**: Searchable layer list with `CUSTOM ONLY` and `THIS VIEW` filters, active
  override counters, and one-click per-element or global reset.
- **Full Global Palette, Gradients & Animations**: All 29 global colour tokens, 1-colour palette
  generator, multi-stop linear gradients, animated colour tokens (overlay 2.3.1+), WCAG contrast checks,
  and Windows screen eyedropper.
- **Built-in Localhost MCP Server**: Exposes theme state, live PNG preview rendering, token editing,
  and v2.0 per-element override tools (`list_elements`, `set_element_override`, `clear_element_overrides`).
- **Fonts, Images, Custom XAML & One-Click Overlay Install**: Bundle `.ttf`/`.otf` fonts and `assets/`
  images, write custom Avalonia `<Style>` blocks, export `.zip` packs, generate `preview.png` thumbnails,
  and install directly into `RbwrOverlay`.
