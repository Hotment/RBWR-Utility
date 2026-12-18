# RBWR Theme Creator: User Guide

The RBWR Theme Creator lets you design themes for the RBWR APRM Calculator overlay without writing
any XAML. You pick colours, fonts and shapes, see the result live, and install the theme into the
overlay with one click.

This guide is also built into the creator: open the **GUIDE** tab, or press **F1** at any time to jump to the keyboard shortcuts.

---

## Contents

1. [Quick start](#1-quick-start)
2. [The window at a glance](#2-the-window-at-a-glance)
3. [Live preview](#3-live-preview)
4. [Colours](#4-colours)
5. [Picking colours from the screen (eyedropper)](#5-picking-colours-from-the-screen-eyedropper)
6. [Gradients](#6-gradients)
7. [Fonts](#7-fonts)
8. [Shape: corners, borders, glow](#8-shape-corners-borders-glow)
9. [Images and backgrounds](#9-images-and-backgrounds)
10. [Advanced: custom styles](#10-advanced-custom-styles)
11. [Saving, exporting and installing](#11-saving-exporting-and-installing)
12. [Thumbnails and sharing](#12-thumbnails-and-sharing)
13. [Opening and editing existing themes](#13-opening-and-editing-existing-themes)
14. [Keyboard shortcuts](#14-keyboard-shortcuts)
15. [Settings](#15-settings)
16. [Updates](#16-updates)
17. [Troubleshooting](#17-troubleshooting)

---

## 1. Quick start

Five steps from nothing to a working theme in v2.0:

1. **NEW** (top bar) → pick a preset, for example *Cyberpunk*, *Synthwave* or *Aurora Drift*.
2. Use **Quick Palette Generator** in the right-hand **Theme Overview** (or open **PALETTE** in the left rail) to derive a base palette from one accent colour.
3. Click any card, button, text readout, progress bar, slider, or shell directly on the **live canvas** to open it in the **Element Inspector** — edit shared tokens or switch any property to **ONLY THIS** to style that element independently.
4. Open **THEME** in the left rail to give your theme a **Name** (the **ID** fills in automatically).
5. Click **INSTALL TO OVERLAY** (green button, top right), then in the overlay choose **CONFIG → Reload**.

That's it. Everything below explains each feature in more detail.

---

## 2. The window at a glance

| Area | What it does |
|---|---|
| **Top bar** | Undo/redo, NEW, OPEN, SAVE, EXPORT, INSTALL TO OVERLAY. The green version badge checks for updates. |
| **Left activity rail & collapsible drawer** | One-click access to **LAYERS**, **PALETTE**, **FONTS**, **SHAPE**, **IMAGES**, **THEME**, **ADVANCED**, **CODE**, **OVERLAY**, **SETTINGS**, and **GUIDE**. Click the active rail icon (or press **Ctrl+B**) to collapse the drawer and maximize canvas space. |
| **Center live canvas** | The primary interactive preview of the overlay. Click any element directly to select and style it. |
| **Right Element Inspector** | Shows **Theme Overview** when nothing is selected, or focused per-element controls (**SHARED** vs. **ONLY THIS**, interactive state preview, corners, borders, opacity, font size, glow) for the selected element (**Ctrl+Shift+I** to toggle). |
| **Status bar** (bottom) | What just happened, active selection/override status, errors, and where the theme is saved. |

The header shows **UNSAVED** when you have changes that are not saved yet. If you close the window with
unsaved changes, the creator asks first.

---

## 3. Live preview

The center canvas is a live copy of the real overlay. It updates as you edit.

- **View**: MONITOR, CONFIG, COMPACT, TABLET or ALL (all views at once). Shortcut: **Ctrl+1 … Ctrl+5**.
- **SELECT / INTERACT mode** (**Ctrl+T**):
  - **SELECT** (default): hovering outlines any element with its name; clicking selects it and opens its properties in the **Element Inspector**. Use the bottom-left **breadcrumb bar** (or the `↑` parent button in the inspector) to step up to parent cards or shells.
  - **INTERACT**: test hover, pressed, slider drag, and text input states natively on the mock overlay. Hold **Ctrl+click** at any time in INTERACT mode to select an element.
- **Backdrop**: what is behind the overlay (*Dark desktop*, *Game scene*, *Light desktop*,
  *Checkerboard*). Use *Game scene* and *Light desktop* to check that semi-transparent colours still
  look good over a bright game.
- **Zoom**: mouse wheel zooms at the cursor. **FIT** (or **Ctrl+0**, or double-click on empty canvas background)
  fits the preview to the viewport.
- **Move**: drag with the right or middle mouse button anywhere, or left-drag on the empty canvas background.

### Per-element styling (SHARED vs. ONLY THIS)

Every visible element across MONITOR, CONFIG, COMPACT (including tooltips), and TABLET can be styled individually:

1. Click the element on the canvas (or pick it from the **LAYERS** drawer).
2. For any colour or fill property in the **Element Inspector**, choose:
   - **SHARED** (default): edits the global palette token shared across all matching elements. Click the token chip (for example `CyberCardBg`) to jump straight to that token in the **PALETTE** drawer.
   - **ONLY THIS**: decouples just this element from the shared token so you can give it a unique solid colour, opacity, or multi-stop gradient without affecting any other element.
3. Adjust per-element **Corner Radius**, **Border Thickness**, **Font Size**, **Opacity**, or **Glow Effect** under **SHAPE & TYPOGRAPHY** and **GLOW EFFECT**.
4. For interactive elements (buttons, text inputs, sliders, tablet rows), use the **INTERACTIVE STATE PREVIEW** switch (**NORMAL** / **HOVER** / **PRESSED** / **FOCUS**) to preview and style each interactive state live on the canvas.
5. Click `↺` on any property to revert it back to shared/inherited, or reset the whole element from the inspector header or the **LAYERS** drawer.

Per-element overrides are written cleanly into `@creator:element-resources` and `@creator:element-overrides` blocks in `theme.axaml`, round-trip losslessly when reopened, and apply directly in `RbwrOverlay`.

It works the other way round too: **double-click a row in PALETTE** to see where that shared colour is used
in the preview.

---

## 4. Colours

The **COLOURS** tab holds every colour of the overlay, grouped as *Surfaces*, *Accents*, *Text*,
*Control states*, *Tooltips* and *Sliders*.

For each colour you can:

- click the **swatch** to open the colour picker (spectrum, hue, opacity, hex and the overlay's own
  palette);
- type a **hex** value: `#rrggbb`, or `#aarrggbb` with transparency (press Enter or Tab to apply);
- click the **eyedropper** next to the swatch to take a colour from anywhere on the screen
  (see [section 5](#5-picking-colours-from-the-screen-eyedropper));
- use the **opacity slider** (backgrounds only). Lower values let the game show through the overlay.

### Folding

- Click a group's title (SURFACES, ACCENTS, …) to fold or unfold it.
- **▾ / ▸** at the end of a colour's second line folds its gradient or animation settings. A folded row
  still shows a thin strip with the gradient, or the animation playing.
- **COLLAPSE ALL** folds everything; **EXPAND ALL** unfolds the groups. Searching and FIND COLOUR always
  unfold what they show.

### Search

Type in the search box (or press **Ctrl+F**) to filter the list. It searches names, keys, where the
colour is used and hex values. Examples: `slider`, `tooltip`, `border hover`, `#00f0ff`.
**Esc** or **CLEAR** shows everything again.

### Generate a whole palette from one colour

Under **Generate from one colour**:

1. Pick an accent colour (the swatch or its eyedropper).
2. Choose a mood: **Dark** (near-black, tinted), **Tinted** (more colour in the backgrounds) or
   **Neutral** (grey backgrounds; only the accents are coloured).
3. Click **GENERATE**.

Tick *Also change status colours* if you want green, red and gold to follow the accent too.
**Reset to default** brings back the original Cyberpunk colours.

### Animated colours

Colours that can be a gradient have a switch under their name: **SOLID | GRADIENT | ANIMATED** (one of
the three). **ANIMATED** opens a panel built like the gradient one:

- The strip at the top plays the animation live.
- 2 to 4 colours: **+** adds one, **×** removes one. **REVERSE** flips the order, **SHIFT** moves every
  colour one place, **RANDOM** picks new colours that go well together.
- **ALL AT ONCE**: the whole thing (every card, button or border that uses this colour) changes colour
  together. **FLOW**: the colours move along it one after another, like a running gradient; the arrows,
  slider and degree box set the direction, like for a gradient.
- The slider or the box next to it sets the seconds for one loop (1 to 20).

You see it in the live preview, and it is saved in `theme.axaml`, so it comes back when you open the
theme again.

Animated colours need overlay **2.3.1** or newer. Choosing **ANIMATED** raises **Min. overlay** (THEME
tab) to 2.3.1 by itself if it was lower; a message in the bottom-right corner tells you
(see [section 11](#11-saving-exporting-and-installing)).

For a ready-made example, start from **NEW → Aurora Drift (animated)**.

### Contrast check

The green or gold box above the list tells you whether text is readable on your backgrounds. Aim for
at least **4.5:1** for normal text and **3:1** for muted text and accents. A gold box means something
may be hard to read. The **×** hides it (and the gradient tip); turn them back on in **SETTINGS**.

---

## 5. Picking colours from the screen (eyedropper)

*Windows only.*

Every colour has a small **eyedropper** button next to its swatch: colour rows, gradient colours and
the palette generator. There is one inside the colour picker too.

1. Click the eyedropper. A magnifier appears next to the mouse cursor.
2. Move over anything on screen: the game, the overlay, a browser, a picture.
3. **Left click** (or **Enter**) takes the colour. **Right click** (or **Esc**) cancels.

Tips:

- **Arrow keys** move the cursor by 1 pixel and **Shift + arrows** by 10 pixels, so you can hit
  thin lines exactly.
- The magnifier shows the hex value and screen coordinates live.
- The click is caught by the eyedropper, so it never fires in the game or the window underneath.
- The colour's opacity is kept; only the colour itself changes.
- Works over games in borderless or windowed mode. In exclusive fullscreen the magnifier may not be
  visible.

---

## 6. Gradients

Backgrounds, borders and accents can be gradients instead of solid colours.

1. Choose **GRADIENT** in the switch under the colour's name.
2. Each colour of the gradient is a small card. Click **+** to add colours (up to 6) and **×** to remove one.
3. Set where each colour sits along the gradient (0% = start, 100% = end).
4. Choose a direction with the arrow buttons, the angle slider, or by typing degrees.

Helpers:

- **REVERSE** flips the gradient.
- **SOFT** resets to a gentle two-colour fade.
- **EVEN** spreads the colours evenly.

For a ready-made example, start from **NEW → Synthwave (gradients)**.

---

## 7. Fonts

**FONTS** tab:

- **Main font** and **Numbers / mono font** take a comma-separated list. The first font that exists
  on the player's PC is used, for example `Rajdhani, Segoe UI, sans-serif`.
- **ADD FONT…** bundles a `.ttf`, `.otf` or `.ttc` file with the theme, so players don't need to
  install it. Then click **Main** or **Mono** next to it to use it.
- **Reset to default** brings back the overlay's fonts.

You can also drag font files onto the window.

---

## 8. Shape: corners, borders, glow

**SHAPE** tab. Turn on **Custom shapes** first, then adjust:

| Setting | Changes |
|---|---|
| Window corners | Rounding of the main overlay window |
| Window border | Thickness of its outer border |
| Card corners | Rounding of the cards inside |
| Button / input corners | Rounding of buttons and text boxes |
| Compact pill corners | Rounding of the compact view |

**Glow** adds a soft light around the main window in the *Shell border (glow)* colour. **Glow size**
controls how far it spreads.

**Reset to default** goes back to the overlay's standard shapes.

---

## 9. Images and backgrounds

**IMAGES** tab:

- **Background image**: **CHOOSE…** a picture to place behind the overlay window. Set its
  **opacity** and **fit** (*UniformToFill* fills and crops, *Uniform* shows all of it, *Fill*
  stretches, *None* keeps the original size). **REMOVE** takes it off.
- **Image files**: extra pictures (`.png`, `.jpg`, `.webp`, `.bmp`, `.gif`) for your own custom styles.
  They are stored in `assets/`. Use them in styles as `Source="assets/name.png"`.

Tip: keep the background opacity low (20–40%) so the numbers stay readable.

---

## 10. Advanced: custom styles

The **ADVANCED** tab is for people who know Avalonia XAML. Everything else works without it.

- **Custom styles**: your own `<Style>` blocks. **INSERT EXAMPLE** adds ready snippets: bigger title,
  thicker active tab line, bigger power readout, image behind the power banner.
- **Extra resources**: brushes and other resources your styles use.
- **Selector reference**: the class names and element names you can target.

Errors show in red above the preview.

**Not allowed** (the overlay refuses them for safety): `x:Class`, `StyleInclude` / `ResourceInclude`,
and `clr-namespace` or other non-Avalonia namespaces.

The **CODE** tab shows the exact `theme.axaml` that will be saved. **COPY** puts it on the clipboard.

---

## 11. Saving, exporting and installing

### Theme info (THEME tab)

- **Name**: what players see in the overlay.
- **ID**: the folder name. Lowercase letters, digits, `-` and `_` only. It follows the name until you
  edit it yourself. `default`, `reactor-amber` and `aurora-drift` are reserved for the built-in themes.
- **Author**, **Version** (like `1.0.0`), **Min. overlay** (oldest overlay version the theme needs)
  and **Description**. **ANIMATED** colours need overlay **2.3.1** or newer (older overlays can crash
  on them; from 2.3.1 on, overlays also hide themes made for a newer version). So:
  - choosing **ANIMATED** while Min. overlay is below 2.3.1 raises it to 2.3.1 automatically; a
    message in the bottom-right corner tells you;
  - while the theme has animated colours, Min. overlay can't be set lower than 2.3.1: it goes back to
    2.3.1 with a warning. Set every colour to SOLID or GRADIENT to target an older overlay.

The card at the top of the THEME tab shows how your theme will look in the overlay's **Theme Manager**:
thumbnail, name, version and author, drawn in your theme's own colours. It updates live
while you edit. If the theme has animated colours, the card plays them too: its background and border
and the frame around the thumbnail animate just like in the overlay.

**Thumbnail**: by default it is the MONITOR view of your theme. **CUSTOM IMAGE…** uses your own picture
instead (`.png`, `.jpg`, `.webp` or `.bmp`, up to 20 MB; it is scaled down and saved as `preview.png`).
**REMOVE** deletes the custom image and the thumbnail is generated automatically again (on the next Save). A custom thumbnail is kept when you save again and is
never replaced by the automatic thumbnails.

### Where your theme goes

| Action | What happens |
|---|---|
| **SAVE** (Ctrl+S) | Saves into the theme's current folder. The first time, it asks where (like *Save as*). |
| **EXPORT → Save as new folder…** (Ctrl+Shift+S) | Saves a copy into a new folder. |
| **EXPORT → Export .zip pack…** (Ctrl+E) | One `.zip` file to share. Players install it in the overlay with **CONFIG → Install**. |
| **INSTALL TO OVERLAY** (Ctrl+I) | Copies the theme straight into the overlay's `themes` folder. Then in the overlay: **CONFIG → Reload** and pick the theme. Click Reload again after every update. |

A theme folder contains `theme.json`, `theme.axaml`, `fonts/`, `assets/` and `preview.png`.

### OVERLAY tab

- **Detect** finds the overlay's themes folder (a running overlay, or one next to the creator).
  **Find overlay…** lets you pick it yourself. **Folder** opens it in Explorer.
- **Installed themes**: **OPEN SELECTED** loads an installed theme into the editor.
  **DELETE SELECTED** removes it from the overlay permanently.

---

## 12. Thumbnails and sharing

### Thumbnails (preview.png)

Every saved, exported or installed theme gets a `preview.png`: a picture of the overlay's MONITOR view
in that theme. Newer overlay versions show it next to the theme name in the **Theme Manager**.

You don't have to do anything:

- **Save / Export / Install** write it automatically.
- **Opening** a theme folder (or its `theme.json`) that has no thumbnail creates one.
- **When the creator starts**, every installed overlay theme without a thumbnail gets one.
  This covers themes made before thumbnails existed.

A small message in the **bottom-right corner** tells you when thumbnails were created. Existing
thumbnails are never overwritten by these automatic passes. Themes without a thumbnail still work
normally; they just show no picture.

### Showing your theme

- **COPY** in the preview bar (or **Ctrl+Shift+C**) copies the preview as a picture. Paste it with **Ctrl+V**.
- **PNG** (or **Ctrl+P**) saves the preview as a high-resolution image file.
- To share the theme itself, send the `.zip` from **EXPORT → Export .zip pack**.

Both capture the view you have selected, so switch to ALL first to show every view at once.

---

## 13. Opening and editing existing themes

- **OPEN** (Ctrl+O) opens `theme.json`, a `.zip` pack or a `.axaml` file. **Ctrl+Shift+O** opens a
  theme folder.
- **Recent themes** (THEME tab) lists the last theme folders you opened or saved, with their thumbnails.
  Click one to open it. **CLEAR** empties the list; the theme folders themselves are not deleted.
- **Drag and drop** works too: drop a theme (`.zip`, `.axaml`, folder), a font or an image onto the
  window.
- Hand-written themes open as well. Styles the creator doesn't recognise are kept in
  **ADVANCED → Custom styles**, so nothing is lost.

### Undo and redo

**Ctrl+Z** undoes and **Ctrl+Y** (or **Ctrl+Shift+Z**) redoes, up to 50 steps.

---

## 14. Keyboard shortcuts

These are the defaults. You can change every one of them in **SETTINGS → Keyboard shortcuts**
(see [section 15](#15-settings)); menus and tooltips always show the shortcuts you use now.

| Shortcut | Action |
|---|---|
| **Ctrl+S** | Save |
| **Ctrl+Shift+S** | Save as new folder |
| **Ctrl+O** / **Ctrl+Shift+O** | Open theme file / folder |
| **Ctrl+N** | New theme from a preset |
| **Ctrl+E** | Export .zip pack |
| **Ctrl+I** | Install to overlay |
| **Ctrl+Z** | Undo |
| **Ctrl+Y** / **Ctrl+Shift+Z** | Redo |
| **Ctrl+F** | Search colours |
| **Ctrl+1 … Ctrl+5** | Preview view: Monitor, Config, Compact, Tablet, All |
| **Ctrl+0** | Fit preview |
| **Ctrl+B** | Show / hide left drawer |
| **Ctrl+Shift+I** | Show / hide right Element Inspector |
| **Ctrl+T** | Toggle Select / Interact canvas mode |
| **Ctrl+P** | Save preview image |
| **Ctrl+Shift+C** | Copy preview image |
| **Click** / **Ctrl+click** (canvas) | Select an element in the Element Inspector |
| **Esc** | Clear search / deselect element / exit Interact mode |
| **F1** | Open this guide at the shortcuts (GUIDE drawer) |

**Eyedropper:** left click or Enter picks, right click or Esc cancels, arrows move 1 px, Shift+arrows 10 px.

---

## 15. Settings

The **SETTINGS** tab. Everything here is saved on your PC and never changes your themes.

### Start-up

- **Open the last theme at start**: the creator opens the newest theme from *Recent themes* instead of
  a new Cyberpunk theme.
- **Autosave unsaved work**: every 30 seconds the creator keeps a copy of your unsaved changes. If it
  crashes or is closed by force, the next start asks **Restore unsaved theme?**: *Restore* brings the
  theme back with all changes (still unsaved, attached to its folder), *Discard* deletes the copy, and
  closing the question keeps the copy for the next start. The copy is also removed when you save, or
  when you close or discard the changes on purpose.
- **Create missing thumbnails automatically**: adds a `preview.png` to themes you open and, at start-up,
  to installed overlay themes that have none. Turn it off if the creator should never add files to your
  theme folders on its own. Save, Export and Install always write a thumbnail.

### Default author

Type your name and click **SET** (or press Enter): every new theme starts with it as the **Author**.
Clear the box and click **SET** to use the last author you saved a theme with instead.

### COLOURS tab

The gradient tip and the contrast check at the top of the COLOURS tab can be hidden with their **×**.
Turn them back on here with **Show the gradient tip** and **Show the contrast check**.

### Updates

- **CHECK UPDATES** looks for a new version now; the line next to it shows your version and the result.
- **Check for updates at start**: turn it off to check only by hand.
- **OFFER IT AGAIN** shows up when you skipped an update; it makes the creator offer that version again.

### Keyboard shortcuts

1. Click the shortcut next to an action. It changes to *Press keys…*.
2. Press the new keys, e.g. **Ctrl+Alt+S**.
   - Hold **Ctrl**, **Alt** or **Win**, or use an **F-key**, so shortcuts never fire while you type.
   - **Esc** cancels, **Backspace** removes the shortcut.
   - If another action used those keys, it loses them; the status bar tells you which one.
3. **↺** next to a changed shortcut puts back its default. **RESET SHORTCUTS** puts back all of them.

Some actions have no shortcut by default (for example *FIND COLOUR on / off*); give them one here.
**Esc** and **Ctrl+click** in the preview can't be changed.

### Reset

- **RESET SETTINGS** resets the start-up, autosave and update options, the default author, the COLOURS tab boxes, the skipped update, the recent themes
  list and the preview view. Your keyboard shortcuts (they have their own reset), the overlay folder and
  your themes are kept.
- **OPEN SETTINGS FOLDER** opens the folder with `settings.json`.

---

## 16. Updates

The creator checks for new versions when it starts (turn this off in **SETTINGS**). Click the **green version badge** next to the
title (or **CHECK UPDATES** in the SETTINGS tab) to check now. When an update is found you can read what
changed, install it, or skip that version.

---

## 17. Troubleshooting

**My theme doesn't appear in the overlay.**
Click **CONFIG → Reload** in the overlay after installing. Check that **OVERLAY → Themes folder**
points to the right overlay, and use **Detect** or **Find overlay…** if not.

**"Fix the theme info first" when saving.**
Fill in the **Name**. The **ID** must be lowercase letters, digits, `-` or `_`, and must not be
`default`, `reactor-amber` or `aurora-drift`. The **Version** must look like `1.0.0`.

**A red message appears above the preview.**
Your custom styles in ADVANCED contain an error. The message says what is wrong. Fix it or remove
the style.

**The text is hard to read in the game.**
Check the contrast box in COLOURS, raise the background opacity, and preview with the *Game scene*
and *Light desktop* backdrops.

**A shortcut doesn't work.**
Check **SETTINGS → Keyboard shortcuts**: it may have been changed or given to another action.
**RESET SHORTCUTS** puts back the defaults.

**The eyedropper button is missing.**
It is available on Windows only.

**Still stuck?**
Send a report through the ticket system on the website.
