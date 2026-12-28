<img src=".claude-plugin/icon.png" width="80" alt="Weiming Stack">

# Weiming Stack

Thirteen skills for building Apple and WeChat apps, designing for foldables, and working with evidence. One command installs them alongside [weiming-stack](skills/weiming-stack/SKILL.md), a guide that picks the right starting point for a task.

## Install

Keep this folder somewhere permanent. In the folder containing this file, run the following command.

```sh
./setup
```

Open a new Codex or Claude Code session. Try one of these requests.

> Use Weiming Stack to review the checkout on a foldable phone. What happens to an unfinished order when I close it?

> /apple-product-page-assets Make a local proof of the iPhone gallery. Stop before upload.

> $weiming-stack:research-brief Compare the two reports and flag which conclusions depend on different sample sizes.

In Codex, type `$` and select a skill. With this folder name, Codex 0.180 lists linked skills under `weiming-stack:`, including `$weiming-stack:apple-hig-native` and the guide `$weiming-stack:weiming-stack`. Independent installations can still appear under short names. In Claude Code, use `/skill-name` with the direct install. You can also describe the task in plain language.

Setup uses Bash and symlinks. It needs no network, API keys or package installation. Individual skills may need Xcode, Bun, Python, WeChat DevTools or access to the relevant service.

## Already have some of these skills?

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
| Create screenshots, previews and App Store media | [apple-product-page-assets](skills/apple-product-page-assets/SKILL.md) |
| Build native WeChat Mini Program pages | [wechat-miniprogram-native](skills/wechat-miniprogram-native/SKILL.md) |
| Develop a WeChat mini game or port an engine export | [weixin-game](skills/weixin-game/SKILL.md) |
| Compare sources and write a cited brief | [research-brief](skills/research-brief/SKILL.md) |
| Propose document edits backed by new evidence | [evidence-update](skills/evidence-update/SKILL.md) |
| Verify a café branch and maintain city guides | [specialty-coffee-atlas](skills/specialty-coffee-atlas/SKILL.md) |

## Keep one working copy

Edit the files under `skills/` here. Linked installations see your changes when the host reloads. Rerun `./setup` to register added skills. Uninstall before moving the checkout. The package contains copies of its original sources and never pulls from them automatically.

In the source repository, with `uv`, Python 3.12, Bun, Bash, Make and unzip available, run `make qc` to validate the stack or `make package` to produce a tested ZIP under `dist/`. The archive contains the installer, manifests, guides, provenance and runtime resources. It excludes developer tooling and the virtual environment.

See [NOTICE.md](NOTICE.md) for origin and reuse terms. Keep this collection private.
