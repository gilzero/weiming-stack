<img src=".claude-plugin/icon.png" width="80" alt="Weiming Stack">

# Weiming Stack

Fifteen skills for building Apple and WeChat apps, releasing Apple and Android builds, designing for foldables, and working with evidence. One command installs them alongside [weiming-stack](skills/weiming-stack/SKILL.md), a guide that picks the right starting point for a task.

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

## Try it

Open a new Codex or Claude Code session. Try one of these requests.

> Use Weiming Stack to review the checkout on a foldable phone. What happens to an unfinished order when I close it?

> /apple-product-page-assets Make a local proof of the iPhone gallery. Stop before upload.

> Use research-brief to compare the two reports and flag which conclusions depend on different sample sizes.

In Codex, type `$` and select a skill. CLI installs can appear under short names such as `$apple-hig-native`. Linked checkouts can appear as `$weiming-stack:apple-hig-native`. In Claude Code, use `/skill-name` with the direct install. You can also describe the task in plain language.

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
