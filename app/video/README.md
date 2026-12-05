# ArbEdge demo source

A 54-second, 1920×1080, 30 fps Remotion composition. The source includes actual
fictional-replay dashboard footage, six editable scene compositions, authored
captions and local synthetic narration. Fonts are the application's OFL Public
Sans and IBM Plex Mono; their license files are included. Historical odds
attribution is visible in the historical scene.

```sh
npm ci
npm run lint
node tools/verify.mjs
npm run dev
```

Open the printed Studio URL and select `ArbEdgeDemo`. `Scenes` contains the
individual connected timelines. Narrative text and scene timings are editable
in Studio. Data-driven prices, stake rows and benchmark/history values are
computed from `public/evidence.json`; update their source evidence and run
`python3 tools/prepare.py` from this directory (or `python3 app/video/tools/prepare.py` from the repository root).

```sh
npx remotion render ArbEdgeDemo ../../artifacts/milestone-6/arbedge-demo.mp4 \
  --codec=h264 --audio-codec=aac --crf=18 --concurrency=2
```

Use the appropriate Remotion license configuration for your usage. The reference
individual portfolio render used `--license-key=free-license`. Browser downloads
and runtime media binaries live in ignored dependencies, not Git. The matched
Remotion packages are pinned to 4.0.548; the WebSocket dependency override
resolves the scaffold's inherited audit finding without downgrading Remotion.
The lockfile records the exact resolved version.

`tools/capture.py` records a running fictional demo stack using the Python
Playwright dependency from the repository. Install a recording browser/encoder
with `.venv/bin/python -m playwright install chromium ffmpeg` from the root.
`ARBEDGE_TEST_APP_URL` selects the stack; `ARBEDGE_CHROMIUM` can select an installed
recording browser. The published capture has revisions 460–463 and no page errors.

`tools/prepare.py --narrate` is optional, macOS-only regeneration with the installed
Samantha voice and Remotion's bundled FFmpeg; committed WAVs make ordinary
renders portable. `narration.json` is the authored transcript and scene timing.
`public/captions.json` and the inline `Caption[]` in `src/Captions.tsx` contain the
matching phrase pages; update both when changing narration. Their timing uses
phrase-length estimates within measured audio clips. Captions clear during
pauses; voice clips fit their scene boundaries. No external music or TTS service.

`tools/verify.mjs` checks metric provenance hashes, exact cents, modeled stake
profit, narration hashes, caption transcript and timing. Hosted Demo video CI
also renders the complete composition and uploads its MP4. Local frame review
and media probe evidence are in `artifacts/milestone-6`.
