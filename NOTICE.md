# Sources and reuse

Weiming Chen maintains Weiming Stack. Anyone may download, install and use the collection or its individual skills. See the [stack license](LICENSE) and the [Apple AR notice](skills/weiming-apple-ar/LICENSE). Components carrying an MIT license retain those terms.

[The source inventory](sources.json) records the original repository, revision and directory for imports. Entries pointing to `gilzero/weiming-stack` are native to this stack. This package carries its own copies. Original MIT notices are included in the applicable skill directories.

- [WeChat Mini Games](skills/weiming-wechat-minigame/LICENSE) comes from [gilzero/weixin-game-skill](https://github.com/gilzero/weixin-game-skill), Weiming’s fork of [wukaikailive/weixin-game-skill](https://github.com/wukaikailive/weixin-game-skill). Its description was shortened for discovery.
- The two Case Agent skills retain their evidence rules and now support plain documents alongside host-provided schemas. The host exports preserve the original Case Agent contracts.
- The Apple media proof and Coffee Planet references were adapted to resolve outside the original repositories. City-specific operations still require the relevant project.
- Weiming Stack adds the skill guide, host metadata, installer, validation and packaging. Its organization takes inspiration from [Garry Tan’s gstack](https://github.com/garrytan/gstack).
