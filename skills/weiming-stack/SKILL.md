---
name: weiming-stack
description: Choose and use Weiming Stack skills when someone asks for the stack by name, wants a tour of its commands, or needs help choosing among its Apple, Android release, foldable, WeChat, research and coffee workflows.
---

# Weiming Stack

For a tour, group the available skills by the decisions below and give a short example for the user's platform. For a task, choose the most specific starting point, read that skill and carry out the requested work. Use the table as an index, loading another skill only when the task crosses a boundary.

## Choose a starting point

| What the user needs | Open this skill |
| --- | --- |
| SwiftUI, UIKit or AppKit layout, navigation, accessibility or native interaction | [apple-hig-native](../apple-hig-native/SKILL.md) |
| A website or PWA with Apple-style behavior, HTML and CSS | [apple-hig-web](../apple-hig-web/SKILL.md) |
| An existing Apple app audited or migrated to native Liquid Glass | [liquid-glass-modernization](../liquid-glass-modernization/SKILL.md) |
| A task that spans hinge positions, display sizes or folded states | [fold-aware-design](../fold-aware-design/SKILL.md) |
| Camera tracking, placing an object, RoomPlan scans or USDZ previews | [apple-ar](../apple-ar/SKILL.md) |
| Room interaction, physical occlusion, passthrough rendering or shared spatial objects | [apple-mr](../apple-mr/SKILL.md) |
| A Vision Pro app's windows, volumes, input, SDK, build or device checks | [visionos-specialist](../visionos-specialist/SKILL.md) |
| Screenshots, previews, promotional artwork or listing placements | [apple-product-page-assets](../apple-product-page-assets/SKILL.md) |
| Apple signing, TestFlight, appship or App Review | [apple-release](../apple-release/SKILL.md) |
| Android signing, Gradle bundles, Google Play tracks or promotion | [android-release](../android-release/SKILL.md) |
| WeChat Mini Program pages, WXML, WXSS or native components | [wechat-miniprogram-native](../wechat-miniprogram-native/SKILL.md) |
| A WeChat mini game, a game.js entry point or a game engine export | [weixin-game](../weixin-game/SKILL.md) |
| A synthesis or comparison grounded in source material | [research-brief](../research-brief/SKILL.md) |
| Changes to a particular document based on new evidence | [evidence-update](../evidence-update/SKILL.md) |
| Café eligibility, branch verification, atlas updates or city guides | [specialty-coffee-atlas](../specialty-coffee-atlas/SKILL.md) |

## Combine skills only where useful

- For a mobile release, identify the requested app, platforms and stopping point first. Use each platform’s release skill independently. A gallery refresh, local build or status request never authorizes publishing.

- For a foldable checkout, first decide which action and state must survive the fold. Then use the native, web or WeChat skill for the actual controls.
- For a Vision Pro scene where furniture disappears behind a physical wall, start with mixed reality. Open the visionOS skill if the issue involves scene setup, permissions or the target SDK.
- For a report that needs both synthesis and edits, establish the evidence once, then map it to the affected passages. Preserve the distinction between a proposed edit and an applied change.

Resolve links from this file's physical directory. If the host has installed skills separately, locate the named skill in its catalog. Resolve its scripts and references from its own directory. If unavailable, say which skill is missing and continue with the available material.

Keep the user's requested scope throughout. A design review ends with findings. A local gallery ends with local files. Follow the project's release and authorization rules for any requested external actions.
