# China app filings and technical gates (checked 2027-01-02)

## 1. MIIT APP ICP Filing (`APP 备案`) packet

Submitted through your mainland cloud hosting provider (Alibaba Cloud, Tencent Cloud, Huawei Cloud, etc.) to the Provincial Communications Administration:

- **Entity & host:** Mainland China legal entity (or local publishing partner), legal representative verification, and mainland-hosted backend domain/IP with active website/service ICP.
- **iOS technical identifiers:** Bundle ID (`com.example.App`) + App Store distribution certificate public key / MD5 fingerprint (extract from public certificate only—never share private keys).
- **Android technical identifiers:** Application ID + upload/signing certificate MD5 & SHA-1 fingerprints + public key.
- **Format & display:** Issued APP ICP numbers follow `<省简称>ICP备XXXXXXXXXX号-XA` (8–10+ digits, e.g. `京ICP备2026000001号-1A`; WeChat Mini Programs end in `-XX`, e.g. `粤ICP备2026000001号-1X`). Enter the approved number in App Store Connect → **App Information → Availability in China Mainland** and display it visibly in Settings/About (linking to `https://beian.miit.gov.cn`).

## 2. CAC Generative AI & App Store Connect App Compliance

Under **App Store Connect → General → App Compliance**:

- **AIGC Services Declaration:**
  - Select **Yes** if the app provides generative AI text/image/audio/video synthesis in China Mainland. Provide the approved CAC large-model or algorithm filing name and number. If calling a third-party model API, attach the formal authorization/usage agreement from that CAC-registered model provider.
  - Select **No** only when no generative AI exists or it is genuinely disabled/unavailable in China Mainland.
- **Security Assessment Declaration:**
  - Required when distributing AI-generated content publicly, operating public-opinion/social features, or offering end-to-end encrypted messaging in China Mainland.
  - Upload the official security assessment report passed through the MPS **National Internet Security Management Service Platform** bearing the corporate seal.

## 3. PIPL & MIIT technical inspection checklist

1. **First-launch privacy modal:** Summary of collected personal info + link to full Privacy Policy + **Agree** / **Disagree** buttons of equal visual prominence (never pre-checked). Defer third-party SDK initialization until Agree.
2. **Permission purpose clarity:** Ask OS permissions (camera, microphone, location, photo library) only at the feature entry point with a specific Chinese explanation; declining one optional permission must not exit the app.
3. **Account deletion (`注销账号`):** Reachable within 2–3 taps in Settings/Account; completes deletion or anonymization within 15 working days without punitive hurdles.
4. **Third-party SDK disclosure list:** Publish every embedded SDK name, vendor, purpose, collected fields and privacy policy URL inside the Privacy Policy.
5. **WeChat specifics:** Pair sensitive `wx.*` calls with `wx.getPrivacySetting` / `wx.requirePrivacyAuthorize`, match MP Admin Privacy Contract items 1:1, and run server-side `msgSecCheck` / `mediaCheckAsync` on all user-submitted text and images.
