# Weiming Stack

Keep this collection private. Check [NOTICE.md](NOTICE.md) before distributing any part of it.

- The editable skills live under `skills/<name>/`. Resolve scripts and references from the loaded skill. Use project paths only for files owned by the target project.
- Keep the command stable across folder name, YAML frontmatter, `agents/openai.yaml`, the README and the [guide](skills/weiming-stack/SKILL.md). Preserve each skill's license and provenance in `sources.json`.
- Review upstream changes before importing them. Keep the standalone adaptations, including Case Agent's plain-document fallback and the self-contained media example.
- Use `uv` with Python 3.12 for development and Bun for bundled TypeScript. Keep setup compatible with macOS Bash 3.2. Test installs, adoption and removal in temporary homes only.
- Run `make qc` after changes. Run `make package` to test and build a fresh ZIP. Keep the two plugin manifests and project version aligned.
- Keep `dist/`, caches, credentials, account data and private app captures out of version control.
