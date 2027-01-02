# Apple on-device AI frameworks and budgets (Xcode 27.3 baseline)

All symbol names and availability notes below were verified against **Xcode 27.3 (27C47)** (`iPhoneOS27.3.sdk`) on 2027-01-02.

## 1. FoundationModels (iOS / macOS / visionOS 26.0+; watchOS / tvOS 27.0+)

- **Core types:** `SystemLanguageModel` (`SystemLanguageModel.default`, `.availability`), `LanguageModelSession`, `GenerationOptions`, `Transcript`, `Tool<Arguments, Output>`, `SystemLanguageModel.Adapter` (unavailable on tvOS).
- **Macros:** `@Generable` (iOS/macOS/visionOS 26.0+, watchOS/tvOS 27.0+) and `@Guide(description:)` generate typed Swift structures directly without fragile JSON regex parsing.
- **Error handling:** Handle `LanguageModelSession.GenerationError` cases rather than swallowing errors with `try?`. `GenerationError.Refusal` exposes `explanation` and `explanationStream` to surface why a request was refused.
- **Session lifecycle:** One `LanguageModelSession` accumulates a `Transcript`. Start a fresh session for independent tasks so prompts do not hit the context-window cap, and call `prewarm()` only right before an expected user action.

## 2. Core ML (`.mlpackage`, `MLTensor`, `MLState`)

- **Modern Swift types (iOS 18 / macOS 15 / visionOS 2+):** `MLTensor` (Sendable tensor operations), `MLState` (stateful KV-cache / recurrent models), `MLModelAsset` (load models from in-memory or downloaded data without unpacking into the app bundle).
- **Compute units (`MLComputeUnits`):** Default to `.all` (CPU + GPU + Neural Engine). Restrict to `.cpuAndNeuralEngine` when running alongside heavy Metal/RealityKit rendering to avoid GPU frame drops.
- **Weight compression budgets:**
  - Prefer `float16` or `int8` linear quantization / weight palettization (via `coremltools.optimize.coreml`) before shipping.
  - Keep bundled weights **≤ 50 MB** for fast cellular installs; move models **> 50 MB** to On-Demand Resources or Background Assets and download only after user opt-in.
  - Release strong references to `MLModel` instances when leaving the feature screen so background memory limits are not exceeded.

## 3. Vision (Swift concurrency requests, iOS 18+)

- Prefer the value-type Swift requests (`RecognizeTextRequest`, `DetectHumanBodyPoseRequest`, `DetectHumanBodyPose3DRequest`, `TrackObjectRequest`) over legacy `VNImageRequestHandler` + `VNRequest` completion blocks on iOS 18+ targets.
- Throttle camera capture (`AVCaptureVideoDataOutput` with `alwaysDiscardsLateVideoFrames = true`) so frames never queue up behind inference. Match image orientation explicitly (`CGImagePropertyOrientation`) instead of assuming portrait.

## 4. Speech (`SpeechAnalyzer` & `SpeechTranscriber`)

- On iOS / macOS / visionOS 26.0+, `SpeechAnalyzer`, `SpeechTranscriber` (unavailable on watchOS), `DictationTranscriber` (unavailable on watchOS & tvOS), and `AssetInventory` provide streaming on-device transcription.
- Check locale model installation via `AssetInventory` before starting an offline transcription session, and request both `NSMicrophoneUsageDescription` and `NSSpeechRecognitionUsageDescription` only when recording begins.

## 5. Device-only verification checklist

Always report these items as unverified until run on physical hardware:
- `SystemLanguageModel.default.availability` on eligible and ineligible hardware.
- Apple Neural Engine (`ANE`) latency and Instruments **Core ML** trace.
- Peak memory watermark under Xcode Memory Gauge and `ProcessInfo.thermalState` after 5+ minutes of continuous Vision/audio inference.
- Real-world lighting, occlusion, accent and background-noise accuracy.
