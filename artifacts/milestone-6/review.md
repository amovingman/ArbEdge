# Milestone 6 video acceptance

The final edit is 54 seconds at 30 fps, 1920×1080. FFprobe reports H.264 video
with 1,620 frames and AAC stereo at 48 kHz. The MP4 is 3,586,164 bytes; its hash
and decoded audio measurements are in audio-review.json. Container duration is
54.016 seconds because of AAC padding; the video track is exactly 54 seconds.

Reviewed rendered opening, stream, stake, benchmark, historical and closing
scenes, plus frames immediately before/at every cut and the final frame. The
17 reviewed PNGs are retained in frames/. Stake and benchmark standalone renders
also confirm their connected timelines preserve fonts and content independently.
Studio loaded the full editable composition and all seven registrations were
listed by the CLI.

The initial stake-summary columns were too close; the final grid separates
probability sum from profit. Captions were shortened to five-word phrase pages
and gated by measured narration clip bounds so they clear in pauses and at cuts.
Final samples show readable captions below product content, no overlapping stake
values, and no blank scene boundaries. Cuts are deliberate hard cuts; the opening
has a short frame-driven title reveal and the benchmark's book strip has a
staggered reveal. No CSS transitions/animations affect the render.

The actual Eastport quote/stake example matches captured revision 461:
Away 3.20/33.32 u, Draw 3.15/33.85 u, Home 3.25/32.81 u. Total cost is 99.98 u,
probability sum 0.9376526…, worst modeled profit 6.6440 u. The preview explicitly
uses default zero fees and unverified execution; it is fictional replay data.

The benchmark scene uses clean Milestone 5 release 83976fb: dense p95 145.970 ms,
sparse p95 83.897 ms, 15 simulated books and 1,000 markets. The historical scene
separately reports 104 detections, 52 episodes and 50 modeled feasible episodes
from the small attributed SharpAPI sample. Actual lifetimes/returns are unknown.

The decoded final AAC track has a sample peak of -2.578 dBFS, RMS including pauses
of -18.480 dBFS and zero clipped samples. Six measured narration clips fit their
scene boundaries. This is a technical level/timing and transcript review of local
synthetic narration; no music or external speech service is used. Phrase timing
is estimated within each measured clip, not a word-aligned transcription.

A fresh `npm ci --ignore-scripts`, TypeScript/ESLint and `tools/verify.mjs` pass.
The dependency audit reports zero vulnerabilities after a compatible ws override.
Verification checks metric hashes, captured stake arithmetic, narration hashes,
and the caption transcript/timing. Hosted Demo video CI independently rendered and uploaded the complete MP4 on
published implementation deec15f. Downloaded artifact 15910080400 has verified
1920×1080 H.264/AAC, 1,620 frames and a 54-second video track; details are in
hosted-video-probe.json and hosted-release.json. Quality, Compose recovery,
four browser checks, and performance/replay also passed.
