# Supplied kit and adaptations

The complete supplied MD is preserved as [original-user-brief.md](original-user-brief.md).
Read it for a separately requested full-world cartoon film; the project skill
records later user instructions and the actual hybrid integration.

User-provided kit: `C:/Users/yugj3/Downloads/cartoon-short-kit/cartoon-short-kit`.
Its original files were copied into `assets/cartoon-kit/` without editing the external folder.

The kit's missing dependencies were downloaded from their named upstream sources:

- Three.js r160: https://github.com/mrdoob/three.js/tree/r160
- Toon Pen source: https://github.com/mromidev/claude-animated-shorts/blob/main/templates/bridge/toon.ts

Both license texts accompany the sources in `assets/cartoon-kit/runtime/lib/`.
`tech/main.js` adapts its character cards, textures and motion helpers to a transparent
tech exhibit. `tech/render.mjs` adapts its frame-seeking browser renderer to PNG alpha,
loopback-only serving, failure propagation and cleanup. The full original 3D bridge
engine and soldier story are available for new story adaptations; they are not
silently substituted for a technology-history story.

The supplied MD requested a voice-preserving level-locked mix, but the archive had
no `mix.py`, and its example audio script/finish script used ducking and dynamic
normalization. The added mixer implements the stated voice-preservation and level
requirements instead. The later user request for captions overrides the original
MD's default of no captions.
