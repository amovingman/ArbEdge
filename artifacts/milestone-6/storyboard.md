# ArbEdge portfolio demo storyboard

Format: 54 seconds, 1920×1080, 30 fps, H.264/AAC MP4. Actual dashboard
footage is labeled fictional recorded replay. Metrics come from the clean
Milestone 5 release (`83976fb`), never from the displayed demo stream.

| Time | Viewer focus | Visual and evidence | Caption/narration purpose |
| --- | --- | --- | --- |
| 0–5 s | ArbEdge's purpose | Dark market-monitor title over the captured dashboard | “ArbEdge finds cross-book price gaps, then checks the paper stakes.” |
| 5–14 s | Quote stream | Real browser recording; highlight source/freshness and changing rows | Explain normalized two/three-way markets and sequenced updates. Fictional demo label persists. |
| 14–26 s | One three-way arb | Actual selected row and stake panel; enlarged leg prices and stakes from capture | Show exhaustive outcomes, sub-one probability sum, 100-unit modeled allocation, fees/limits assumptions. |
| 26–38 s | Measured scan boundary | 15-book strip, 1,000 markets, dense p95 145.970 ms; sparse 83.897 ms secondary | State Apple M3, 20 warmups/200 runs, full ranked output, synthetic workload. |
| 38–48 s | Historical backtest | 104 detections → 52 episodes → 50 modeled feasible; 11 books/two markets | Identify the separate attributed static sample and unknown actual duration/returns. |
| 48–54 s | Reproducibility | Repository link, Compose command, benchmark/backtest commands | Close with runnable evidence and paper-only scope. |

Art direction follows the approved dark monitor: ink/slate background, pale
text, cool blue structure and restrained green for positive modeled profit.
Public Sans carries narrative text; IBM Plex Mono carries prices, stake amounts
and timings. Reuse the application's self-hosted OFL fonts. Left-align the
narrative and reserve the bottom 140 pixels for high-contrast captions.
Cuts and slow reframing direct attention to the exact price/constraint being
discussed. No decorative charts, stock footage or fabricated sportsbook logos.

The first visual plan risked making a headline and a grid of metric cards the
whole video. The revised plan leads with actual footage and gives the selected
stake calculation the longest product shot. The benchmark and historical
results occupy different scenes with explicit workload labels.

Narration uses a local synthetic system voice and authored text. Captions are
JSON `Caption` records, matching the spoken text. No external music or remote
text-to-speech service. Review opening, each scene, transitions, final frame,
caption safe areas, audio peaks and narration timing before acceptance.
