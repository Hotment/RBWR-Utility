using System.Collections.Concurrent;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Xml;
using System.Xml.Linq;
using Avalonia.Markup.Xaml;
using Avalonia.Media;
using Avalonia.Media.Fonts;
using Avalonia.Media.Imaging;
using Avalonia.Styling;
using RbwrThemeCreator.Models;

namespace RbwrThemeCreator.Services;

/// <summary>
/// Registers local .ttf/.otf/.ttc font files with Avalonia's FontManager under a <c>fonts:</c> URI
/// (Avalonia's FontManager requires the <c>fonts:</c> scheme for custom collections and ignores raw
/// <c>file:///</c> font URIs).
/// </summary>
internal sealed class FileFontCollection(Uri key) : FontCollectionBase
{
    private static readonly ConcurrentDictionary<string, (Uri Key, string? FamilyName)> Registered = new(StringComparer.OrdinalIgnoreCase);

    public override Uri Key { get; } = key;

    public bool LoadFile(string filePath, out string? familyName)
    {
        familyName = null;
        if (!File.Exists(filePath)) return false;
        using var fs = File.OpenRead(filePath);
        if (!TryAddGlyphTypeface(fs, out var gt)) return false;
        familyName = gt?.FamilyName;
        return true;
    }

    public static (Uri Uri, string? FamilyName) EnsureRegistered(string fullPath)
    {
        string normalized = Path.GetFullPath(fullPath);
        if (Registered.TryGetValue(normalized, out var existing))
            return existing;

        if (!File.Exists(normalized))
            return (new Uri(normalized), null);

        string hash = Convert.ToHexString(SHA1.HashData(Encoding.UTF8.GetBytes(normalized)))[..12].ToLowerInvariant();
        var collectionUri = new Uri($"fonts:rbwr-font-{hash}");

        try
        {
            var collection = new FileFontCollection(collectionUri);
            if (collection.LoadFile(normalized, out var familyName))
            {
                FontManager.Current.AddFontCollection(collection);
                var entry = (collectionUri, familyName);
                Registered[normalized] = entry;
                return entry;
            }
        }
        catch
        {
            // Headless unit tests without an initialized FontManager: fall back to file:/// URI.
        }

        return (new Uri(normalized), null);
    }
}

/// <summary>
/// Mirrors the overlay's ThemeService loading rules (RbwrOverlay.UI/Services/ThemeService.cs) so a theme that
/// works in the creator's preview also loads in the overlay. Keep the regexes in sync with that file.
/// </summary>
public static class ThemeValidator
{
    private static readonly Regex DisallowedAssemblyNamespaceRegex = new(
        @"xmlns(?::[A-Za-z0-9_]+)?\s*=\s*[""'](?:clr-namespace:[^""']*|using:(?!(?:Avalonia(?:\.[A-Za-z0-9_.]+)?|RbwrOverlay\.UI\.(?:Behaviors|Converters))[""'])[^""']*)[""']",
        RegexOptions.IgnoreCase | RegexOptions.Compiled);

    private static readonly Regex DisallowedXamlFeatureRegex = new(
        @"(?:\bx:Class\s*=|<\s*(?:[A-Za-z0-9_]+:)?(?:StyleInclude|ResourceInclude)\b)",
        RegexOptions.IgnoreCase | RegexOptions.Compiled);

    private static readonly Regex RelativeFontPathRegex = new(
        @"(?<prefix>[>;\s,'""])(?<rel>(?:\./)?fonts/[^<""'\s;,)]+\.(?:ttf|otf|ttc)(?:#[^<""';,)]*)?)",
        RegexOptions.IgnoreCase | RegexOptions.Compiled);

    private static readonly Regex RelativeAssetImageRegex = new(
        @"Source\s*=\s*(?<quote>[""'])(?<rel>(?:\./)?assets/[^""'\s>]+\.(?:png|jpg|jpeg|webp|bmp|gif))\k<quote>",
        RegexOptions.IgnoreCase | RegexOptions.Compiled);

    private static readonly Regex StyleSelectorAttrRegex = new(
        @"\bSelector\s*=\s*(?<quote>[""'])(?<val>[^""']*)\k<quote>",
        RegexOptions.Compiled);

    private static readonly Regex SelectorHashNameRegex = new(
        @"(?<prefix>[A-Za-z0-9_.\]])#(?<name>[A-Za-z_][A-Za-z0-9_]*)",
        RegexOptions.Compiled);

    private static readonly Regex XmlCommentRegex = new(@"<!--[\s\S]*?-->", RegexOptions.Compiled);

    private static readonly Regex BehaviorsUsageRegex = new(@"using:RbwrOverlay\.UI\.(?:Behaviors|Converters)", RegexOptions.Compiled);

    /// <summary>True when the XAML references overlay-only namespaces (allowed by the overlay, not previewable here).</summary>
    public static bool UsesOverlayOnlyNamespaces(string xaml) => BehaviorsUsageRegex.IsMatch(XmlCommentRegex.Replace(xaml, string.Empty));

    public static string SanitizeId(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
            return string.Empty;
        return Regex.Replace(raw.Trim().ToLowerInvariant(), @"[^a-z0-9_-]+", "-").Trim('-');
    }

    /// <summary>Checks manifest fields; returns a list of human-readable problems (empty = OK).</summary>
    public static List<string> ValidateManifest(ThemeState state)
    {
        var problems = new List<string>();
        var m = state.Manifest;
        if (string.IsNullOrWhiteSpace(m.Name))
            problems.Add("Theme name is empty.");
        string id = SanitizeId(m.Id);
        if (string.IsNullOrEmpty(id))
            problems.Add("Theme ID is empty (use letters, digits, '-' or '_').");
        else if (TokenCatalog.ReservedIds.Contains(id))
            problems.Add($"Theme ID '{id}' is reserved for a built-in overlay theme.");
        else if (!string.Equals(id, m.Id, StringComparison.Ordinal))
            problems.Add($"Theme ID must be lowercase letters, digits, '-' or '_' (suggested: '{id}').");
        if (!string.IsNullOrWhiteSpace(m.Version) && !Version.TryParse(m.Version.Split('-', '+')[0], out _))
            problems.Add("Version should look like 1.0.0.");
        return problems;
    }

    private static readonly HashSet<string> AllowedExactXmlNamespaces = new(StringComparer.OrdinalIgnoreCase)
    {
        "",
        "https://github.com/avaloniaui",
        "http://schemas.microsoft.com/winfx/2006/xaml",
        "http://schemas.openxmlformats.org/markup-compatibility/2006",
        "http://schemas.microsoft.com/expression/blend/2008",
        "http://www.w3.org/XML/1998/namespace",
        "http://www.w3.org/2000/xmlns/"
    };

    private static readonly Regex AllowedUsingNamespaceRegex = new(
        @"^using:(?:Avalonia(?:\.[A-Za-z0-9_.]+)?|RbwrOverlay\.UI\.(?:Behaviors|Converters))$",
        RegexOptions.IgnoreCase | RegexOptions.Compiled);

    private static readonly HashSet<string> DisallowedElementLocalNames = new(StringComparer.OrdinalIgnoreCase)
    {
        "StyleInclude",
        "ResourceInclude",
        "MergeResourceInclude"
    };

    private static bool IsAllowedXmlNamespace(string? ns)
    {
        if (string.IsNullOrEmpty(ns)) return true;
        string trimmed = ns.Trim();
        if (AllowedExactXmlNamespaces.Contains(trimmed)) return true;
        return AllowedUsingNamespaceRegex.IsMatch(trimmed);
    }

    private static void ValidateThemeXmlDom(string xaml)
    {
        var settings = new XmlReaderSettings
        {
            DtdProcessing = DtdProcessing.Prohibit,
            XmlResolver = null,
            IgnoreComments = true
        };

        var nsMgr = new XmlNamespaceManager(new NameTable());
        nsMgr.AddNamespace("x", "http://schemas.microsoft.com/winfx/2006/xaml");
        var parserContext = new XmlParserContext(null, nsMgr, null, XmlSpace.None);

        XDocument doc;
        using (var sr = new StringReader(xaml))
        using (var reader = XmlReader.Create(sr, settings, parserContext))
        {
            doc = XDocument.Load(reader, LoadOptions.None);
        }

        foreach (var el in doc.Descendants())
        {
            if (!IsAllowedXmlNamespace(el.Name.NamespaceName))
                throw new InvalidOperationException("Theme XAML contains a disallowed assembly or CLR namespace reference (only Avalonia namespaces are allowed).");

            if (DisallowedElementLocalNames.Contains(el.Name.LocalName))
                throw new InvalidOperationException("Theme XAML contains a disallowed x:Class or StyleInclude/ResourceInclude directive.");

            foreach (var attr in el.Attributes())
            {
                if (attr.IsNamespaceDeclaration)
                {
                    if (!IsAllowedXmlNamespace(attr.Value))
                        throw new InvalidOperationException("Theme XAML contains a disallowed assembly or CLR namespace reference (only Avalonia namespaces are allowed).");
                    continue;
                }

                if (!IsAllowedXmlNamespace(attr.Name.NamespaceName))
                    throw new InvalidOperationException("Theme XAML contains a disallowed assembly or CLR namespace reference (only Avalonia namespaces are allowed).");

                if (attr.Name.LocalName.Equals("Class", StringComparison.OrdinalIgnoreCase) &&
                    (string.Equals(attr.Name.NamespaceName, "http://schemas.microsoft.com/winfx/2006/xaml", StringComparison.OrdinalIgnoreCase) ||
                     string.IsNullOrEmpty(attr.Name.NamespaceName)))
                {
                    throw new InvalidOperationException("Theme XAML contains a disallowed x:Class or StyleInclude/ResourceInclude directive.");
                }
            }
        }
    }

    /// <summary>
    /// Applies the overlay's security checks and resolves fonts/ and assets/ references.
    /// </summary>
    /// <param name="resolve">Maps a relative path ("fonts/a.ttf", "assets/bg.png") to a full local path, or null if missing.</param>
    public static string Prepare(string rawXaml, Func<string, string?> resolve, out List<(string Key, string FullPath)> assetFiles)
    {
        if (string.IsNullOrWhiteSpace(rawXaml))
            throw new InvalidOperationException("Theme XAML is empty.");

        string stripped = XmlCommentRegex.Replace(rawXaml, string.Empty);

        if (DisallowedAssemblyNamespaceRegex.IsMatch(stripped))
            throw new InvalidOperationException("Theme XAML contains a disallowed assembly or CLR namespace reference (only Avalonia namespaces are allowed).");

        if (DisallowedXamlFeatureRegex.IsMatch(stripped))
            throw new InvalidOperationException("Theme XAML contains a disallowed x:Class or StyleInclude/ResourceInclude directive.");

        ValidateThemeXmlDom(stripped);

        string withFonts = RelativeFontPathRegex.Replace(stripped, m =>
        {
            string rel = m.Groups["rel"].Value.TrimStart('.', '/').Replace('\\', '/');
            string filePart = rel.Split('#')[0];
            string fragment = rel.Length > filePart.Length ? rel[filePart.Length..].TrimEnd() : string.Empty;
            string full = resolve(filePart) ?? throw new FileNotFoundException($"Font not found: {filePart}. Add it in the Fonts section.");
            var (fontUri, detectedFamily) = FileFontCollection.EnsureRegistered(full);
            if (string.IsNullOrEmpty(fragment) && !string.IsNullOrWhiteSpace(detectedFamily))
                fragment = $"#{detectedFamily}";
            return $"{m.Groups["prefix"].Value}{fontUri.AbsoluteUri}{fragment}";
        });

        var assets = new List<(string Key, string FullPath)>();
        var seen = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        string withAssets = RelativeAssetImageRegex.Replace(withFonts, m =>
        {
            string rel = m.Groups["rel"].Value.TrimStart('.', '/').Replace('\\', '/');
            string full = resolve(rel) ?? throw new FileNotFoundException($"Image not found: {rel}. Add it in the Images section.");
            if (!seen.TryGetValue(full, out var key))
            {
                key = $"__theme_asset_{assets.Count}";
                seen[full] = key;
                assets.Add((key, full));
            }
            return $"Source=\"{{DynamicResource {key}}}\"";
        });

        assetFiles = assets;
        return RewriteStyleNameSelectors(withAssets);
    }

    /// <summary>
    /// Rewrites non-template <c>#ControlName</c> selectors (e.g. <c>Border#PowerBanner</c>) to
    /// <c>[Name=ControlName]</c> so styles loaded into an outer <see cref="Styles"/> collection
    /// match named controls inside child <c>UserControl</c> NameScopes in Avalonia 12.
    /// Template part names after <c>/template/</c> (e.g. <c>#PART_ContentPresenter</c>) are preserved.
    /// </summary>
    public static string RewriteStyleNameSelectors(string xaml)
    {
        return StyleSelectorAttrRegex.Replace(xaml, m =>
        {
            string val = m.Groups["val"].Value;
            if (!val.Contains('#')) return m.Value;
            string quote = m.Groups["quote"].Value;
            string[] parts = val.Split(',');
            for (int i = 0; i < parts.Length; i++)
            {
                string part = parts[i];
                int tplIdx = part.IndexOf("/template/", StringComparison.OrdinalIgnoreCase);
                if (tplIdx >= 0)
                {
                    string before = SelectorHashNameRegex.Replace(part[..tplIdx], "${prefix}[Name=${name}]");
                    parts[i] = before + part[tplIdx..];
                }
                else
                {
                    parts[i] = SelectorHashNameRegex.Replace(part, "${prefix}[Name=${name}]");
                }
            }
            return $"Selector={quote}{string.Join(",", parts)}{quote}";
        });
    }

    /// <summary>
    /// Rejects any FontFamily whose key is an unresolved relative URI (e.g. while typing "Comic" right
    /// before "fonts/MyFont.ttf#Family" without a comma), which would otherwise crash Avalonia's renderer
    /// inside TextBlock.RenderCore with ArgumentException.
    /// </summary>
    public static void ValidateFontFamilies(Styles styles)
    {
        foreach (var key in styles.Resources.Keys)
        {
            if (styles.Resources.TryGetResource(key, null, out var value) && value is FontFamily ff)
                ValidateFontFamily(ff);
        }

        foreach (var style in styles.OfType<Style>())
        {
            foreach (var setter in style.Setters.OfType<Setter>())
            {
                if (setter.Value is FontFamily ff)
                    ValidateFontFamily(ff);
            }
        }
    }

    private static void ValidateFontFamily(FontFamily ff)
    {
        if (ff.Key == null) return;
        var src = ff.Key.Source;
        if (src.IsAbsoluteUri && string.Equals(src.Scheme, "compositefont", StringComparison.OrdinalIgnoreCase))
        {
            string raw = src.OriginalString;
            string body = raw.StartsWith("compositefont:", StringComparison.OrdinalIgnoreCase)
                ? raw["compositefont:".Length..]
                : raw;
            foreach (string rawPart in body.Split(',', StringSplitOptions.RemoveEmptyEntries))
            {
                string part = rawPart.Trim();
                if (part.Length == 0) continue;
                var sub = FontFamily.Parse(part);
                if (sub.Key != null && !sub.Key.Source.IsAbsoluteUri && sub.Key.BaseUri == null)
                    throw new InvalidOperationException($"Invalid font reference '{part}'. Separate font names with commas (e.g. 'Comic Sans MS, fonts/MyFont.ttf#My Font').");
            }
            return;
        }

        if (!src.IsAbsoluteUri && ff.Key.BaseUri == null)
            throw new InvalidOperationException($"Invalid font reference '{ff}'. Separate font names with commas (e.g. 'Comic Sans MS, fonts/MyFont.ttf#My Font').");
    }

    /// <summary>
    /// Fully loads the theme like the overlay does. Returns the parsed styles (with bitmaps attached) for the preview.
    /// The caller owns the returned bitmaps.
    /// </summary>
    public static (Styles Styles, List<Bitmap> Bitmaps) Load(string rawXaml, Func<string, string?> resolve)
    {
        string prepared = Prepare(rawXaml, resolve, out var assetFiles);
        if (UsesOverlayOnlyNamespaces(prepared))
            throw new InvalidOperationException("This theme uses RbwrOverlay.UI behaviors/converters, which only exist inside the overlay. It can still be exported, but the creator cannot preview it.");

        var bitmaps = new List<Bitmap>();
        try
        {
            var parsed = new Styles();
            foreach (var (key, path) in assetFiles)
            {
                // Read through a memory stream so the image file is never locked by the preview.
                using var ms = new MemoryStream(File.ReadAllBytes(path));
                var bmp = new Bitmap(ms);
                bitmaps.Add(bmp);
                parsed.Resources[key] = bmp;
            }

            // ImageBrush instances inside <Style><Setter> are not part of the logical tree, so
            // {DynamicResource __theme_asset_N} never resolves on them. With the bitmaps pre-populated
            // on the root Styles.Resources, {StaticResource __theme_asset_N} resolves synchronously
            // during XAML loading for both <Styles.Resources> and <Style><Setter>.
            string hydrated = assetFiles.Count > 0
                ? prepared.Replace("Source=\"{DynamicResource __theme_asset_", "Source=\"{StaticResource __theme_asset_", StringComparison.Ordinal)
                : prepared;

            AvaloniaRuntimeXamlLoader.Load(new RuntimeXamlLoaderDocument(parsed, hydrated));
            ValidateFontFamilies(parsed);
            return (parsed, bitmaps);
        }
        catch
        {
            foreach (var b in bitmaps) b.Dispose();
            throw;
        }
    }
}
