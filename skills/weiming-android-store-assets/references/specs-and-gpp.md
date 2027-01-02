# Google Play Store specs and Gradle Play Publisher layout

## Standard GPP directory structure

Gradle Play Publisher (GPP) maps files under `app/src/main/play/` (or `app/src/<flavor>/play/`) directly to Google Play Developer API listing resources (`edits.listings`, `edits.images`, `edits.details`).

```text
app/src/main/play/
├── default-language.txt                 # e.g. en-US
├── release-notes/
│   └── en-US/
│       └── default.txt                  # ≤ 500 characters per track/locale
└── listings/
    └── en-US/
        ├── title.txt                    # ≤ 30 characters
        ├── short-description.txt        # ≤ 80 characters
        ├── full-description.txt         # ≤ 4000 characters
        ├── video-url.txt                # optional YouTube URL (landscape, public/unlisted)
        └── graphics/
            ├── icon/
            │   └── icon.png             # 512 × 512 px, 32-bit PNG, ≤ 1 MB
            ├── feature-graphic/
            │   └── feature.png          # exactly 1024 × 500 px, opaque 24-bit PNG/JPG, ≤ 15 MB
            ├── phone-screenshots/
            │   ├── 01-home.png          # 2–8 images, uploaded in alphabetical order
            │   └── 02-detail.png
            ├── tablet-screenshots/      # 7-inch (or seven-inch-screenshots/ in legacy layouts)
            ├── large-tablet-screenshots/# 10-inch (or ten-inch-screenshots/ in legacy layouts)
            ├── wear-screenshots/        # 1–8 square 1:1 images, ≥ 384 × 384 px
            ├── tv-screenshots/          # 1–8 16:9 images, ≥ 1920 × 1080 px
            └── tv-banner/               # 1280 × 720 px, opaque PNG/JPG
```

GPP v3/v4 places localized listing folders under `listings/<locale>/` with graphics under `graphics/<bucket>/`; some projects place `<locale>/` directly under `play/`. The bundled `check_play_assets.py` script accepts both layouts.

## Policy rejection triggers to check before upload

1. **Alpha channels on banners or screenshots:** Exporting a 32-bit RGBA PNG (`color_type == 6`) for `feature-graphic` or `phone-screenshots` frequently fails Play Console upload even when every pixel looks opaque. Flatten to 24-bit RGB PNG or JPEG before staging.
2. **Feature graphic cropping and video play button:** Play surfaces crop outer margins on compact cards and place a circular play overlay at the exact center when `video-url.txt` is set. Keep logos inside the inner 70% horizontal band and avoid placing small text across the dead center.
3. **Prohibited metadata claims:** Never include ranking boasts ("#1", "Best", "Top"), pricing/promo badges ("Free", "50% Off", "Sale"), calls to action ("Download now", "Install free"), or third-party/Google Play store badges inside titles, icons, feature graphics or screenshots.
4. **Generative AI disclosures:** If promotional artwork is AI-generated, confirm whether Play Console requires disclosure and verify no synthetic UI misrepresents actual app functionality.
5. **Large-screen quality tier:** Apps targeting tablets and foldables should ship 4–8 real tablet screenshots (short edge ≥ 1080 px) showing responsive layout adaptation rather than letterboxed phone frames.

## Safe GPP commands

Inspect the Gradle build configuration before invoking any task:

```sh
# Pull current live Play Console listings into local files (read-only on Play, writes local play/)
./gradlew bootstrapReleaseListing

# Publish ONLY store listing text and graphics (requires explicit user authorization; does not touch AAB tracks)
./gradlew publishReleaseListing
```

Never run `publishRelease` or `publishReleaseBundle` when the user only requested a store listing refresh.
