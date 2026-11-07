# Supported motion and transition recipes

These controls are implemented in `src/render.py` and consumed by `src/storyboard.py`. No extra renderer, paid API or Node installation is required.

## Storyboard sentence fields

```json
{
  "text": "Its programs were physically wired into core rope memory.",
  "asset": "rope",
  "onscreen": "SOFTWARE, WIRED INTO MEMORY",
  "motion": "push",
  "transition": "cut",
  "effect": "focus"
}
```

| Field | Choices | Actual behavior |
|---|---|---|
| `motion` | `push`, `pull`, `hold` | Centered cosine-eased camera zoom on images and video, or no added camera movement. Original footage action continues. |
| `zoom_amount` | 0–0.12 | Per-shot camera amount; shared preset supplies the default. Documentary cards cap automatic zoom at 2.5%. |
| `transition` | `cut`, `fade-in`, `dip` | Hard cut; 80 ms fade from black; or 120 ms fade in and 140 ms fade out. Applied inside each shot. |
| `transition` | `slide-left`, `slide-right`, `dissolve` | Reveal the incoming shot over the previous shot's held final frame. Runs inside the incoming duration, before captions and cartoons. |
| `transition_seconds` | 0.067–0.35 | Reveal duration, default 0.18 seconds; capped to fit the shot. |
| `effect` | `none`, `focus`, `impact` | No extra effect; a soft vignette; or contrast emphasis with a two-frame translucent light accent. All applied before text. |
| `start` | Nonnegative seconds | Exact source-video in-point, checked against available footage. |
| `onscreen` | Short source-backed text | Up to three timed knowledge cards; the caption builder fits text to the available width. |

`fade-in` and `dip` are fades through black, not overlapping cross-dissolves. Scene duration comes from the recorded narration and is quantized to 30 fps; do not add unbudgeted transition time. Image motion does not animate the object itself. Video retains its original action and framing in documentary mode.

`visuals.animated_edit: true` is the project default requested by the user. `render.direct_scenes` assigns alternating push/pull to images and video, the resolved transition cycle and one impact accent on the penultimate shot. Other shots keep a clean picture by default. Storyboard fields override these choices, including `motion: hold` and `effect: none` for evidence that needs stillness. Captions and fact cards animate independently; the progress bar spans the video. See [reusable-production.md](reusable-production.md) for shared editing and caption recipe controls.

## Choose a recipe

**Crisp archive:** use hard cuts for evidence and purposeful fades for changes in time; gently push toward a physical detail, then pull back for context. The current default fills the 9:16 screen, so choose a crop that retains the meaningful feature. Use the storyboard's `crop_position` when a centered crop would lose it. A brighter caption highlight can provide the energetic beat without shaking the frame.

**Mystery / reveal:** opening source detail, two evidence cuts, then one deliberate pull back. Keep the answer out of the opening card if the script actually withholds it. Use a dip only for a clear change in time or location.

**Then / now:** alternate sourced old and new views with matching framing. Caption the dates explicitly. Use cuts to make comparison immediate; this renderer does not currently implement split screens or match-moving transitions.

Avoid accumulating effects. One camera intent per shot and a consistent transition family are usually enough. Fast narration should not force captions to become tiny; shorten the script or split the beat. Keep headline, fact card, object, source credit and captions in separate vertical bands.

## Sharpness and sound

- Prefer better source resolution before sharpening. A low-resolution historical original remains limited by its source.
- Documentary exports preserve aspect ratio, use Lanczos resampling, mild unsharp filtering before overlays, H.264 CRF 18 and BT.709 output tags.
- Caption text is rendered after the picture grade. Font measurement reserves width for its entrance animation.
- The master review decodes video and audio, checks dimensions/fps/duration and measures exported LUFS and true peak. It flags audio outside -18 to -11 LUFS and peaks above -1 dBTP; these are local review tolerances, not promises about platform reach.
- Sampled frames support review; they cannot prove every frame is readable. Watch the complete file before delivery.
