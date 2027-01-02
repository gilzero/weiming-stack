# 3D assets: USDZ, AR Quick Look, Reality Composer Pro, Object Capture

The asset usually decides whether an AR feature looks good and runs well. Measure it before writing code around it: `scripts/usdz_report.py model.usdz` prints size, triangles, textures, scene settings and the result of Apple's validator.

Facts here come from Apple's documentation and the tools on macOS 27 with Xcode 27.3, read on 2026-12-24.

## Contents

- [Formats](#formats)
- [What a good asset looks like](#what-a-good-asset-looks-like)
- [Budgets](#budgets)
- [Command-line tools](#command-line-tools)
- [AR Quick Look](#ar-quick-look)
- [Reality Composer Pro](#reality-composer-pro)
- [Object Capture](#object-capture)
- [USDKit](#usdkit)

## Formats

| Format | What it is | Use |
| --- | --- | --- |
| `.usdz` | A USD scene and its textures in one uncompressed archive | The interchange and delivery format everywhere: RealityKit, AR Quick Look, Safari, Messages |
| `.usda`, `.usdc` | USD as text, or binary | Authoring and diffing; pack to `.usdz` to ship |
| `.reality` | RealityKit's compiled scene | Produced at build time from a Reality Composer Pro package. Loads fastest; not an interchange format |
| `.rkassets` in a Swift package | A Reality Composer Pro project | Scenes with custom components, shader graphs, audio and timelines |
| `.scn`, `.dae`, `.obj` | SceneKit and older formats | Convert to USD; do not ship to RealityKit |

Export USD straight from the modeling tool where possible. Converting from another format loses materials and rigging more often than it keeps them.

## What a good asset looks like

- **Real size, in meters.** `metersPerUnit = 1` with the object modeled at its true dimensions. An object that appears 100 times too large or small was authored in centimeters.
- **Y up, origin where it touches the surface.** A chair's origin belongs at floor level in the middle of its footprint, or it will hover or sink when placed, and rotate around the wrong point.
- **A default prim**, so loaders know the root.
- **Physically based materials** with base color, normal, roughness and metallic, and ambient occlusion where it helps. RealityKit reads USD Preview Surface and MaterialX.
- **Passes `usdchecker --arkit`.** A failure usually shows up later as a missing material or a model that will not open in Quick Look.

What RealityKit does not read from a USD file, according to Apple's feature-support table: lights (it lights from the real environment), per-vertex animation (transform, skeletal and blend-shape animation work), point primitives, and Draco-compressed meshes. Each material gets one packed texture and one UV transform.

## Budgets

Apple publishes numbers for visionOS and texture guidance for iPhone and iPad. It publishes no polygon limit for iPhone AR, so the last column there is a working figure, not a rule; test on the oldest supported device.

| | Apple's guidance | Working target |
| --- | --- | --- |
| Texture size, iPhone and iPad | No more than about 2048 pixels a side; powers of two; fewer, atlased files | 1024 for small props, 2048 for a hero object |
| Texture memory | channels × width × height × 4/3 bytes once loaded: a 4-channel 2048 map is about 22 MB however small the file | Count maps per material; five 2K maps is over 100 MB |
| Triangles, visionOS | Under 250k triangles and vertices in the Shared Space, 500k in a Full Space; about 100k in view is safe | Same |
| Draw calls, visionOS | Under 250 in the Shared Space, 500 in a Full Space | Merge meshes that share a material |
| Triangles, iPhone and iPad | None published | Up to about 100k for one placed object; far less for many |
| File size | None published | Under about 10 MB when downloaded on demand, so it opens quickly on cellular |

Cheap wins, in order of payoff:

1. Resize textures to what the object's on-screen size needs. This is nearly always the largest saving.
2. Pack roughness, metallic and ambient occlusion into one texture's channels. Apple cites up to 40% smaller PBR assets.
3. Use normal maps in OpenGL convention; DirectX-style maps have an inverted green channel and light wrongly.
4. Prefer opaque geometry to transparent layers. Overlapping transparency is drawn once per layer per pixel.
5. Reduce joints and skeletal animation complexity; skinning runs on the GPU.
6. Merge parts that never move separately, so they draw together.

## Command-line tools

All ship with macOS or Xcode.

| Tool | Does |
| --- | --- |
| `usdchecker --arkit model.usdz` | Validates against RealityKit's USDZ constraints. `--strict` also fails on warnings |
| `usdcrush model.usdz -c widest -o small.usdz` | Compresses meshes and re-encodes textures; it does not resize them. Use `-c widest` for files you ship. The default `-c latest` uses a newer mesh codec that shrinks geometry far more, but its output fails `usdchecker --arkit` with this toolchain and opens only on the newest systems. `-t 0-100` sets texture quality (default 75) |
| `usdzip --arkitAsset scene.usda out.usdz` | Packs a scene and everything it references into a `.usdz`, adjusted to RealityKit's requirements. `usdzip -l - out.usdz` lists a package's contents |
| `usdcat --flatten model.usdz` | Prints the composed scene as text, for reading settings or diffing |
| `usdtree model.usdz` | Prints the prim hierarchy, to find names for `findEntity(named:)` |
| `usdrecord model.usdz out.png` | Renders an image, for thumbnails and visual checks |
| `usdextract -o folder model.usdz` | Unpacks a `.usdz`, for editing textures |
| `xcrun scntool --convert scene.scn --format usdz --output scene.usdz` | Converts SceneKit assets. Without `--output` it overwrites the source file |
| `xcrun realitytool compile` | Compiles a Reality Composer Pro package to `.reality` for a platform |

The report estimates triangles from authored polygon faces before subdivision. It reports a missing estimate with a reason (`triangles: null` and `trianglesUnavailable` in JSON) when instances, changing topology or incomplete face counts prevent a single estimate. Profile the populated scene for actual rendering cost.

After any conversion or compression, run `scripts/usdz_report.py` again and look at the model, because a file can pass validation and still have lost a material.

### Shrinking a model

Use `scripts/usdz_shrink.py IN.usdz OUT.usdz [--max-texture 2048]` on self-contained, single-variant models. It caps PNG and JPEG dimensions and converts opaque PNGs to JPEG unless it detects a normal map. Use `--keep-png` for packed data, masks or uncertain material graphs. Apple's `usdzip --arkitAsset` flattens composition, so keep the source.

The script rejects unsafe archive entries and unresolved layer references. It assigns unused JPEG names and compares the bytes at directly bound shader file inputs after repacking. Only a package that passes those checks and `usdchecker --arkit` replaces the destination. Inspect the result on a device because neither check verifies appearance. If it is still too large, try these steps.

1. Run `usdcrush -c widest` on the result for a further reduction.
2. If geometry dominates, the mesh needs reducing at the source, in the modeling tool. Automatic decimation of a finished model usually damages silhouettes and UVs.

Keep the vendor's originals, and compare the result with the original on a device before publishing a batch.

## AR Quick Look

AR Quick Look is the system viewer for `.usdz` and `.reality` files, on iPhone, iPad and Apple Vision Pro. It gives placement, scaling, occlusion, lighting, sharing and a non-AR object view with no AR code, so it is the right first answer for "let people see this product in their room".

Use a local file and retain the data source while the preview is open.

<!-- check: ios -->
```swift
import QuickLook

@MainActor
final class ProductPreview: NSObject, QLPreviewControllerDataSource {
    let item: ARQuickLookPreviewItem

    init(modelURL: URL, productPageURL: URL) {
        item = ARQuickLookPreviewItem(fileAt: modelURL)
        item.allowsContentScaling = false
        item.canonicalWebPageURL = productPageURL
    }

    func numberOfPreviewItems(in controller: QLPreviewController) -> Int { 1 }

    func previewController(_ controller: QLPreviewController, previewItemAt index: Int) -> any QLPreviewItem {
        item
    }
}
```

Present a `QLPreviewController` with a `QLPreviewControllerDataSource`. The file must be local, so download remote models first and show progress.

On the web:

```html
<a rel="ar" href="/models/chair.usdz#allowsContentScaling=0">
    <img src="/models/chair.jpg" alt="View the chair in your room">
</a>
```

Safari opens the link in AR Quick Look when the anchor has `rel="ar"` and contains an image. Options go in the URL fragment, joined with `&`:

| Fragment parameter | Effect |
| --- | --- |
| `allowsContentScaling=0` | Turns off pinch-to-scale |
| `canonicalWebPageURL=<url>` | The link shared from the viewer. Apple's current pages document this for the app API only, so confirm the web form on a device |
| `callToAction=<text>` | A banner with a custom action button; URL-encode the text |
| `checkoutTitle`, `checkoutSubtitle`, `price` | Banner text describing the item |
| `applePayButtonType=<type>` | An Apple Pay button, such as `plain` or `buy` |
| `custom=<https url>`, `customHeight=small\|medium\|large` | A custom HTML banner; its links and scripts are ignored |

Banners need iOS 13.3 or later and work only when launched from the web. When the button is tapped, the anchor receives a `message` event whose `data` is `_apple_ar_quicklook_button_tapped`; the page then starts checkout itself.

Choose a custom RealityKit screen over Quick Look only when the experience needs something Quick Look lacks: several objects arranged together, app-specific interaction, configuration changes in place, or measurements.

## Reality Composer Pro

Reality Composer Pro is where scenes are assembled, materials built as shader graphs, and custom components attached to entities. Version 3 (2026) is a separate download from Apple's developer site and no longer ships inside Xcode; it needs a recent macOS on Apple silicon. Check that it is installed before planning work around it, and say so if it is not.

- A project is a Swift package with an `.rkassets` folder. Load a scene with `try await Entity(named: "Scene", in: realityKitContentBundle)`.
- Custom components defined in the package appear in the editor. Register each in the app before loading, or it is dropped.
- Shader graphs made here load as `ShaderGraphMaterial` and are the only custom shading that works on visionOS.
- Version 3 adds script graphs, animation graphs, behavior trees, navigation meshes and compute graphs, matching the RealityKit 27 runtime components.
- The old Reality Composer app and its `.rcproject` files are legacy. Export their content to USDZ.

Everything the editor does can also be done in code, so a missing install blocks authoring convenience, not the feature.

## Object Capture

Object Capture turns photographs of a real object into a USDZ model.

- **Guided capture on device:** `ObjectCaptureSession` with `ObjectCaptureView`, iOS and iPadOS 17 and later, on LiDAR devices from iPhone 12 Pro and the 2021 iPad Pro onward. Check `ObjectCaptureSession.isSupported`.
- **Reconstruction:** `PhotogrammetrySession`, iOS 17 and macOS 12 and later. Check `isSupported`. An iPhone or iPad produces only the `reduced` level. A Mac makes the others from the same images, so send the image folder to a Mac when quality matters. Apple's triangle ceilings are `preview` 25k, `reduced` 50k, `medium` 100k, `full` 250k and `raw` 30 million. For AR use `reduced` or `medium`; `raw` is for further work in a 3D tool.
- Adjacent photos should overlap by 70% or more; under 50% tends to fail.
- Use diffuse, even light, and keep exposure and focus locked.
- Poor subjects: thin, shiny, transparent, uniformly colored or very smooth objects, and anything that changes shape between photos.
- Captured models are heavy. Run `usdz_report.py`, then `usdz_shrink.py`, before using one in AR.

## USDKit

USDKit (OS 27) is Apple's Swift framework for reading and editing USD: `USDStage`, `USDLayer`, `USDPrim`. With RealityKit, `USDStageComponent` renders a stage directly. Use it when an app must inspect or change USD content at run time, for example to switch variants, read metadata, or export a compressed package. To only display a model, `Entity(named:)` is simpler. For cross-platform code Apple points to the open source SwiftUSD bindings instead.

## Sources

- [Creating USD files for Apple devices](https://developer.apple.com/documentation/usd/creating-usd-files-for-apple-devices) and [optimizing assets for spatial computing](https://developer.apple.com/videos/play/wwdc2024/10186/)
- [Quick Look gallery](https://developer.apple.com/quick-look-gallery/) and [web banners and actions](https://developer.apple.com/documentation/arkit/adding-an-apple-pay-button-or-a-custom-action-in-ar-quick-look)
- [Photographing objects](https://developer.apple.com/documentation/realitykit/capturing-photographs-for-realitykit-object-capture/) and [reconstructing them](https://developer.apple.com/documentation/realitykit/creating-3d-objects-from-photographs)
- OpenUSD's [package format](https://openusd.org/25.11/spec_usdz.html) and [time codes](https://openusd.org/dev/user_guides/time_and_animated_values.html)
