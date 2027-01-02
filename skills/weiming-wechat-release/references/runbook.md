# WeChat Mini Program and Mini Game release runbook

## CLI upload paths

### 1. `miniprogram-ci` (headless / CI preferred)

Requires an upload private key downloaded from WeChat MP Admin (`开发管理 → 开发设置 → 小程序代码上传`) and IP allowlist configuration (or explicitly disabled IP whitelist for ephemeral CI runners). Keep the key file outside the repository.

```sh
# Preview QR (authorized preview request only)
bunx miniprogram-ci preview \
  --pp ./dist \
  --pkp "$WECHAT_UPLOAD_KEY_PATH" \
  --appid "$WECHAT_APPID" \
  --uv "$VERSION" \
  -r 1 \
  --qrcode-format image \
  --qrcode-output ./preview-qr.jpg

# Upload experience version (authorized upload request only; pass --type miniGame for Mini Games)
bunx miniprogram-ci upload \
  --type miniProgram \
  --pp ./dist \
  --pkp "$WECHAT_UPLOAD_KEY_PATH" \
  --appid "$WECHAT_APPID" \
  --uv "$VERSION" \
  --ud "$RELEASE_NOTES" \
  -r 1
```

### 2. WeChat DevTools CLI (local workstation)

Requires the DevTools service port enabled (`Settings → Security → Service Port`) and a logged-in developer account.

```sh
CLI="/Applications/wechatwebdevtools.app/Contents/MacOS/cli"
"$CLI" preview --project "$PWD" --qr-format image --qr-output "$PWD/preview.png"
"$CLI" upload --project "$PWD" --version "$VERSION" --desc "$RELEASE_NOTES"
```

## Pre-submission audit checklist

- **Privacy contract parity:** Every sensitive `wx.*` API called in code must match an item in MP Admin → `设置 → 服务内容声明 → 用户隐私保护指引`. Wait for the updated privacy contract to pass review before submitting the code build.
- **No forced consent or pre-checked boxes:** Do not block basic browsing behind login or pre-check privacy agreements. On refusal, keep non-dependent screens usable and avoid re-prompting in a tight loop.
- **Domains and TLS:** Every production `wx.request`, `wx.uploadFile`, `wx.downloadFile`, and `wx.connectSocket` host must use HTTPS/WSS with a valid TLS certificate and be registered under `开发管理 → 服务器域名`. Remove `localhost`, IP literals, and debug domains from release builds.
- **ICP & category:** Mainland China Mini Programs require completed MIIT ICP filing (`小程序备案`) and matching service categories (`服务类目`) before public release; UGC features require server-side `msgSecCheck` / `mediaCheckAsync`.
- **Staged rollout (灰度发布):** After approval, roll out to a small percentage (e.g. 5–10%) first, monitor WeChat MP Console crash/JS error logs and base-library compatibility, then expand to 100%.

## Common failure recovery

- **`main package source size exceed max limit 2048KB`:** Verify production build mode (tree-shaking + minification), move heavy assets to CDN/HTTPS, split secondary pages into `subpackages`, and exclude source maps (`*.map`) via `packOptions.ignore` in `project.config.json`.
- **`invalid ip` in `miniprogram-ci`:** Check outbound runner IP against the MP Admin upload IP allowlist; do not weaken IP controls without owner approval.
- **Audit rejected for privacy mismatch:** Re-run `preflight_wechat.py`, grep compiled output (including third-party SDKs) for unexpected `wx.getLocation` / `wx.getClipboardData` calls, update either code or the MP Admin privacy contract, and re-upload a bumped version.
