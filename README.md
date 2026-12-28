<img src=".claude-plugin/icon.png" width="80" alt="Weiming Stack">

# Weiming Stack

Fifteen skills for building Apple and WeChat apps, releasing Apple and Android builds, designing for foldables, and working with evidence. One command installs them alongside [weiming-stack](skills/weiming-stack/SKILL.md), a guide that picks the right starting point for a task.

[Install with npx](#install-with-npx) · [Example prompts](#example-prompts) · [Git setup](#install-from-a-git-checkout) · [Skill guide](#skill-guide) · [Maintenance](#checkout-maintenance)

## Install with npx

With Node.js and Git installed, run the [Skills CLI](https://github.com/vercel-labs/skills) and choose the skills and agents you want. No GitHub account is required.

```sh
npx skills add gilzero/weiming-stack
```

Install all 16 entries globally for Codex and Claude Code without prompts.

```sh
npx skills add gilzero/weiming-stack --skill '*' -g -a codex claude-code -y
```

To preview the catalog or install just one skill, use one of these commands.

```sh
npx skills add gilzero/weiming-stack --list
npx skills add gilzero/weiming-stack --skill apple-release -g -a codex -y
```

Bun users can replace `npx` with `bunx`. Use `npx skills check` to check for updates and `npx skills update` to update CLI-managed skills. Choose one installation method per agent to keep your links consistent.

## Example prompts

Open a new Codex or Claude Code session and paste a prompt. The first one works without a project. For the others, open the relevant project or attach the files you want the agent to use.

```text
Use weiming-stack to plan a furniture shopping app. Shoppers want to
preview a chair in their room on iPhone and walk around it on Vision Pro.
Which skills should I start with? Suggest one small prototype for each
device and explain how I could test it.
```

You can also select a skill directly. In Codex, type `$` and choose a skill such as `$apple-hig-native` or `$weiming-stack:apple-hig-native`, depending on your installation. In Claude Code, use `/apple-hig-native` for a direct install or `/weiming-stack:apple-hig-native` for the plugin.

[Interfaces and foldables](#interfaces-and-foldables) · [AR and Vision Pro](#ar-and-vision-pro) · [App Store and Google Play](#app-store-and-google-play) · [WeChat](#wechat-mini-programs-and-games) · [Research and city guides](#research-and-city-guides)

### Interfaces and foldables

```text
Use apple-hig-native to review our SwiftUI checkout sheet. Can someone
using VoiceOver or the largest Dynamic Type size check the total and
place an order? Rank the problems and point to the relevant code.
```

```text
Use apple-hig-web to fix the bottom bar in our shopping PWA. On iPhone
the keyboard covers the discount field and the last item is hard to
reach. Check the fix in Safari and explain how to test it from the
Home Screen.
```

```text
Use liquid-glass-modernization to replace the custom blur and floating
buttons on our iOS product page with a native toolbar. Keep the change
to that screen and show before-and-after screenshots as the page scrolls.
```

```text
Use fold-aware-design to investigate a checkout bug on Android. I type
a delivery note on the cover screen, unfold the phone, and lose my text.
Find where the draft gets reset, fix it, and add a regression test that
checks the text and cursor position after unfolding and folding again.
```

### AR and Vision Pro

```text
Use apple-ar to check the attached chair.usdz. The seat should be 45 cm
above the floor, but the chair looks tiny in AR Quick Look on iPhone.
Measure the model, check its units and origin, and suggest a fix.
```

```text
Use apple-mr to debug our Vision Pro room preview. A virtual chair stays
visible through a real table. Check how the app gets room geometry and
uses it for occlusion. Give me a test I can run on the headset.
```

```text
Use visionos-specialist to add a volume for the selected chair in our
Vision Pro app. Keep the catalog window open. Build the visionOS target
and tell me which interactions still need a headset check.
```

### App Store and Google Play

These examples stop before any upload, submission or rollout.

```text
Use apple-product-page-assets to turn the attached iPhone screenshots
into an English App Store gallery. Lead with the room preview, then show
how to pick a finish and save a favorite. Give me a local contact sheet
so I can review the order and captions.
```

```text
Use apple-release to find out why our latest iOS build is missing from
TestFlight for internal testers. Check the appship configuration, build
processing and tester group. Report the exact version, build number and
next step. Leave the project and App Store Connect unchanged.
```

```text
Use android-release to build a signed AAB locally for the release
variant. Verify the package name, version code and upload certificate.
Tell me where the bundle is and stop before uploading to Google Play.
```

### WeChat Mini Programs and games

```text
Use wechat-miniprogram-native to build a pickup time picker in WXML and
WXSS. Disable sold-out slots and keep the selected time when I return
from the order summary. Test the flow in WeChat DevTools.
```

```text
Use weixin-game to find out why the game speeds up every time I switch
away and come back. Trace the animation loop and lifecycle callbacks,
fix the cause, and show how to verify that only one loop runs after
each resume.
```

### Research and city guides

Use the first two prompts in the same session to turn a comparison of two studies into a proposed edit.

```text
Use research-brief to compare the two attached checkout studies. Did
completion rates improve on mobile? Cite the page for each figure,
check who counted as a participant, and explain whether the two rates
are comparable. Use only the attached studies.
```

```text
Use evidence-update to check the claim “Mobile checkout improved” in
the attached launch memo against those two studies. Show the original
sentence, your proposed revision and the passage that supports it.
Leave the memo unchanged.
```

```text
Use specialty-coffee-atlas to check the two Taipei café listings I
attached. Did the café move or open a second branch? Verify the street
addresses, current hours and coffee menu against dated sources. Flag
anything uncertain before recommending a change to the guide.
```

## Install from a Git checkout

Choose this method to edit skills or use `./upgrade` and `./doctor`. Keep the folder in a permanent location.

```sh
git clone https://github.com/gilzero/weiming-stack.git
cd weiming-stack
./setup
```

If you downloaded the [latest ZIP](https://github.com/gilzero/weiming-stack/releases/latest), extract it and run `./setup` from its root.

Setup uses Bash and symlinks. It needs no network, API keys or package installation. Individual skills may need Xcode, Bun, Python, WeChat DevTools or access to the relevant service.

### Existing installations

The default install fills gaps and keeps independent copies. To manage every skill from this folder, preview the switch and then adopt the existing installations.

```sh
./setup --status
./setup --adopt --dry-run
./setup --adopt
```

Adoption moves each matching original into `.weiming-stack-backups/<skill>/original` beside the host’s `skills/` directory. It preserves local edits and symlinks. It refuses unrecognized files or an occupied backup slot. Leave the backups in place. Run `./setup --uninstall` from the same checkout to restore them and remove its links.

| Scope or action | Command |
| --- | --- |
| Codex in `~/.agents/skills` | `./setup --host codex` |
| Claude Code in `~/.claude/skills` or the configured Claude directory | `./setup --host claude` |
| One existing project, both agents | `./setup --project /path/to/project` |
| Preview without writing | `./setup --dry-run` |
| List all commands | `./setup --list` |
| Remove a project install | `./setup --project /path/to/project --uninstall` |

Project links use absolute paths on this machine. Keep those links and backups out of shared commits. To try the Claude plugin without installing links, start `claude --plugin-dir /absolute/path/to/weiming-stack` in your project and use `/weiming-stack:apple-hig-web`. Choose one install method per host to avoid duplicate commands.

## Skill guide

| Task | Skill |
| --- | --- |
| Review a SwiftUI, UIKit or AppKit interface | [apple-hig-native](skills/apple-hig-native/SKILL.md) |
| Design an Apple-style website or PWA | [apple-hig-web](skills/apple-hig-web/SKILL.md) |
| Migrate an existing app to native Liquid Glass | [liquid-glass-modernization](skills/liquid-glass-modernization/SKILL.md) |
| Preserve state across folds and display changes | [fold-aware-design](skills/fold-aware-design/SKILL.md) |
| Track surfaces, scan rooms or preview USDZ models | [apple-ar](skills/apple-ar/SKILL.md) |
| Integrate digital objects with a physical room | [apple-mr](skills/apple-mr/SKILL.md) |
| Build and test a Vision Pro app | [visionos-specialist](skills/visionos-specialist/SKILL.md) |
| Check signing, upload to TestFlight or submit for App Review | [apple-release](skills/apple-release/SKILL.md) |
| Check upload keys, build an AAB or manage Play tracks | [android-release](skills/android-release/SKILL.md) |
| Create screenshots, previews and App Store media | [apple-product-page-assets](skills/apple-product-page-assets/SKILL.md) |
| Build native WeChat Mini Program pages | [wechat-miniprogram-native](skills/wechat-miniprogram-native/SKILL.md) |
| Develop a WeChat mini game or port an engine export | [weixin-game](skills/weixin-game/SKILL.md) |
| Compare sources and write a cited brief | [research-brief](skills/research-brief/SKILL.md) |
| Propose document edits backed by new evidence | [evidence-update](skills/evidence-update/SKILL.md) |
| Verify a café branch and maintain city guides | [specialty-coffee-atlas](skills/specialty-coffee-atlas/SKILL.md) |

## Checkout maintenance

```bash
./upgrade
./doctor
./setup --status
```

`./upgrade` fetches main, validates the candidate in a temporary folder, fast-forwards a clean checkout and links new skills. It stops on local changes or diverged history. Use the same `--host` or `--project` options as setup for a narrower install. A ZIP has no Git history. For that installation, uninstall its links before replacing the folder.

`./doctor` checks runtime checksums, shell syntax, skill names and both hosts. A Git checkout also checks registered sibling projects through uv. Resolve any reported drift before relying on an app snapshot. Use `--bundle` to check only package contents. If a destination has an independent installation, review it with `./setup --adopt --dry-run`.

## Project snapshots

Make changes in `skills/` here. In the source checkout, use `./projects` to check sibling projects and `./projects --sync` to apply reviewed changes. Pass `--project case-agent` to select one or `--root /path/to/repos` for a different parent. These commands require uv. They never commit, push or deploy an app.

- Coffee Planet keeps its existing city links and local tests.
- Case Agent gets the versioned host instructions and references. Keep the standalone introduction above the host marker. For a runtime revision, update the skill version and run `bun run skills:sync` and `bun run skills:check` in Case Agent before committing.
- Health Game Beta and Xiangqi use the same WeChat game files. Health Game Beta also takes Liquid Glass guidance from this stack. The game copy is removed from the independent skills installer’s update list.

Each project records its generated file hashes in `.weiming-stack.json`. Review and commit those files with the snapshots in the owning project. Sync stops on conflicting edits. Keep registered applications self-contained so offline builds and CI need no cross-repository credentials.

## Development and releases

Use Python 3.12 through uv, Bun, Make, Bash, unzip, FFmpeg and ffprobe. Run `make lock` after reviewing runtime edits, then `make package` to validate and build the ZIP. See `evals/README.md` in the source checkout. The ZIP contains runtime files only.

Pull requests and main pushes run GitHub Actions checks and produce a ZIP artifact. To release, align the project and plugin versions, wait for green checks, then push the matching `vX.Y.Z` tag. The release job publishes the tested ZIP and a checksum file. Verify a download with `shasum -a 256 -c SHA256SUMS` beside the ZIP.

Anyone can download, install and use the skills. See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md) for component terms and attribution.
