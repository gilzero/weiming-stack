# Designing AR and spatial experiences

An AR feature fails on design more often than on code: people don't know what to point the phone at, content floats or jumps, or their arm gets tired. Apply these rules while building, not after.

Most come from Apple's Human Interface Guidelines, read on 2026-12-24: Augmented reality (iOS and iPadOS), and Spatial layout, Immersive experiences, Eyes and Gestures (visionOS). Links are at the end. The numbers are Apple's. The wording, the last three accessibility points and the checklist are this skill's.

## Contents

- [iPhone and iPad](#iphone-and-ipad)
- [Apple Vision Pro](#apple-vision-pro)
- [Accessibility](#accessibility)
- [Review checklist](#review-checklist)
- [Sources](#sources)

## iPhone and iPad

### Before the camera turns on

- Offer AR only where it works. If AR is the app's purpose, restrict the app to ARKit devices. If it is one feature, hide the entry point on unsupported devices instead of showing an error.
- Say what the feature needs (a clear floor, a table, good light) before starting, and plan for rooms that lack it.
- Use Apple's AR glyph only to launch an ARKit experience, unaltered apart from size and color. Badge AR-viewable items only when the catalog mixes them with items that are not.

### Getting started and recovering

- Show coaching while tracking initializes and again when it relocalizes. `ARCoachingOverlayView` does this by default; hide unrelated UI while it is up. A custom version should follow the system one.
- After an interruption, relocalization that the app has asked for never times out on its own. Give people a way to cancel it and a reset button. Consider hiding placed objects until they are back in position, so they don't visibly jump.
- Always offer a reset. Don't make people wait or fight a bad placement.
- Speak plainly. Never show "plane", "anchor", "tracking", "ARKit" or "world detection" to people.

| Situation | Say something like |
| --- | --- |
| No surface found yet | Move your phone slowly from side to side over the floor |
| Too few visual features, or too dark | Turn on more lights, or point at something with more detail |
| Moving too fast | Move your phone more slowly |
| Surface detection is taking long | Move around a little and aim at a well-lit, textured surface |
| Ready to place | Tap where you want the chair |

### Placing things

- Show where the object will land with an indicator that lies on the detected surface.
- Respond to the placement tap at once using an estimate, then refine quietly when the surface is confirmed. Never make people wait for perfect detection.
- Use plane classification to keep things sensible: furniture on the floor, a board game on a table.
- Don't align content to the exact edge of a detected surface; the edges are approximate.
- When content is off screen, point to it with an edge indicator or sound.

### Making it believable

- Hold 60 frames per second. Dropped frames make objects jump, and people read that as broken tracking.
- True scale, contact with the surface, a soft shadow underneath, lighting from the environment, and camera grain together sell the illusion. A missing shadow is the most common tell.
- Keep reflective surfaces small or rough. Environment reflections are approximations and look wrong on a large mirror finish.
- Confirm contact and placement with sound and haptics.

### Interaction

- Let people touch the object: one finger drags it along its surface, two fingers rotate it about one axis. Keep it attached to the surface while it moves, with no jumps or vanishing.
- Accept touches near a small or distant object, not only exactly on it.
- Allow pinch-to-scale only when size is arbitrary. For products shown at real size, turn scaling off. Scaling is not a way to bring an object closer.
- Test pinch against two-finger rotate; they conflict easily.
- Use screen-space controls for things that must always be reachable, placed so the grip need not change, and keep them few and translucent.

### Text and interface

- Give the whole screen to the camera view. Keep chrome minimal.
- Keep text out of the 3D scene where possible. Put essential labels and instructions in screen space. Text that must live in 3D faces the viewer and keeps a constant apparent size at any distance.
- Prefer a 3D hint, such as a rotation ring around an object, to a text overlay. Add text only when people miss the hint.

### Comfort and safety

- Holding a phone up is tiring. Keep sessions short, place content to minimize reaching, and give games natural pauses.
- People stop watching their surroundings. Don't ask for fast, sweeping or backward movement, and introduce movement gradually.

### Images, objects and other people

- Keep 100 or fewer reference images active at once; swap sets by context if there are more. Track continuously only images that move.
- When a detected image leaves view, wait up to a second before removing its content, to avoid flicker.
- With the front camera, show a cue when the face has been lost for about half a second.
- In shared sessions let latecomers join in progress, and turn on people occlusion so participants appear in front of content.

## Apple Vision Pro

### Space and immersion

- Launch into a window or the mixed style. Reserve more immersion for moments that earn it, and let the person choose to enter and leave with a clear control in the app.
- In the progressive and full styles the system draws a boundary about 1.5 meters from where the person's head was when the experience began, and fades the experience near it. Anything that needs more movement belongs in the mixed style.
- A custom environment needs a ground plane, real geometry instead of a flat 360° image, and little motion near the edges of the view.

### Placement and comfort

- Don't anchor content to the person's head. Content that stays fixed in front of the eyes feels confining; anchor it in the room and let people look away.
- Place content people read or use for a while at least a meter away. Keep important content centered; the app is never told the field of view.
- Use depth to show hierarchy, not as decoration. Don't float text above its background, and avoid making eyes refocus between depths repeatedly.
- Windows scale with distance so they stay legible. Use fixed, true-to-life scale sparingly and only for things meant to look life-size.
- Leave the area around the hands and wrists to the system, which uses it for its own overlays.

### Eyes and hands

- People select by looking and pinching. Prefer that indirect gesture for all standard interface. Reserve direct touch and custom gestures for objects within reach and for short use, because raised arms tire quickly.
- Space targets for the eyes: centers at least 60 points apart, or a 16-point margin around each. Round shapes are easier to hold a gaze on than sharp corners.
- The app never learns where the person is looking. Hover feedback is drawn by the system; design it and trust it.
- A custom hand gesture needs an immersive space and hand-tracking permission. Avoid gestures that need a particular hand, two hands, or a raised arm, and always provide another way to do the same thing.

## Accessibility

- RealityKit entities carry no accessibility information by default. Give each interactive entity an `AccessibilityComponent` with a label, traits and, where relevant, a value and actions. An unlabeled 3D scene is invisible to VoiceOver.
- Every gesture needs an alternative: a button, a menu command, or a keyboard action. While VoiceOver is on, visionOS withholds hand input from the app unless the person switches on direct gestures.
- Honor Reduce Motion (`accessibilityReduceMotion`): replace spinning, zooming, bouncing and multi-axis movement with a cut or a static view.
- If anything is head-anchored on visionOS, check `accessibilityPrefersHeadAnchorAlternative` and anchor it elsewhere when true.
- Offer a non-AR path. Some people cannot hold a device up, move around a room, or use a headset comfortably; a plain 3D viewer or a 2D alternative keeps the feature usable.
- Announce results of actions that are only visible in the scene, such as "Chair placed", with an accessibility announcement.
- Don't rely on color alone for placement feedback, and keep labels legible against an unpredictable camera background by giving them a backing material.

## Review checklist

Before calling an AR screen done, confirm on a device:

1. A first-time user knows what to do within a few seconds, without reading a paragraph.
2. Placement responds to the first tap, and the object sits on the surface with a shadow.
3. Covering the camera, backgrounding the app, and walking to another room each end in a clear message and a way to recover or reset.
4. Refusing camera access leads somewhere useful.
5. Messages contain no technical terms.
6. The frame rate holds at the device's target with the real assets.
7. VoiceOver can reach and operate the placed content, and Reduce Motion is respected.
8. Ten minutes of use leaves the device warm at most, and nothing asks for tiring or unsafe movement.

## Sources

- [Augmented reality](https://developer.apple.com/design/human-interface-guidelines/augmented-reality)
- [Spatial layout](https://developer.apple.com/design/human-interface-guidelines/spatial-layout)
- [Immersive experiences](https://developer.apple.com/design/human-interface-guidelines/immersive-experiences)
- [Eyes](https://developer.apple.com/design/human-interface-guidelines/eyes)
- [Gestures](https://developer.apple.com/design/human-interface-guidelines/gestures)
- [Improving accessibility support in your visionOS app](https://developer.apple.com/documentation/visionos/improving-accessibility-support-in-your-app)

These pages render with JavaScript. To read one as data, fetch `https://developer.apple.com/tutorials/data/design/human-interface-guidelines/<page>.json`.
