"""Build demo overlays from committed evidence; optionally regenerate local narration."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
VIDEO = ROOT / "app/video"
PUBLIC = VIDEO / "public"


def prepare(narrate=False):
    benchmark_path = ROOT / "artifacts/milestone-5/benchmark.json"
    backtest_path = ROOT / "artifacts/milestone-5/backtest.json"
    benchmark = json.loads(benchmark_path.read_text())
    backtest = json.loads(backtest_path.read_text())
    captured = json.loads((PUBLIC / "capture/capture-evidence.json").read_text())
    selected = None
    for message in captured["websocket_messages"]:
        payload = message["payload"]
        for candidate in payload.get("opportunities", payload.get("upserts", [])):
            if candidate["market"]["event_id"] != "Eastport-vs-Hillcrest":
                continue
            values = [f"{Decimal(leg['decimal_odds']):.2f}" for leg in candidate["legs"]]
            profit = f"{Decimal(candidate['preview']['worst_profit']):.2f}"
            if all(value in captured["three_way_panel"] for value in [*values, profit]):
                selected = candidate
                break
        if selected:
            break
    if selected is None:
        raise ValueError("No stream candidate agrees with captured stake panel")
    result = {
        "reference_revision": benchmark["environment"]["base_revision"],
        "source_hashes": {"benchmark": hashlib.sha256(benchmark_path.read_bytes()).hexdigest(),
                          "backtest": hashlib.sha256(backtest_path.read_bytes()).hexdigest()},
        "dense_p95_ms": benchmark["workloads"]["dense"]["milliseconds"]["p95"],
        "sparse_p95_ms": benchmark["workloads"]["sparse"]["milliseconds"]["p95"],
        "warmup": benchmark["config"]["warmup"], "repetitions": benchmark["config"]["repetitions"],
        "markets": benchmark["workloads"]["dense"]["coverage"]["markets"],
        "books": benchmark["workloads"]["dense"]["coverage"]["sportsbooks"],
        "quotes": benchmark["workloads"]["dense"]["coverage"]["quotes"],
        "combinations": benchmark["workloads"]["dense"]["coverage"]["available_combinations"],
        "historical": {key: backtest[key] for key in
                       ("raw_detections", "unique_episodes", "modeled_feasible_episodes")},
        "historical_books": backtest["accepted_source_coverage"]["sportsbooks"],
        "historical_markets": backtest["accepted_source_coverage"]["markets"],
        "selected_candidate": selected,
    }
    (PUBLIC / "evidence.json").write_text(json.dumps(result, indent=2) + "\n")
    fonts = PUBLIC / "fonts"
    fonts.mkdir(exist_ok=True)
    for name in ("public-sans.woff2", "ibm-plex-mono.woff2", "publicsans-OFL.txt", "ibmplexmono-OFL.txt"):
        shutil.copy2(ROOT / "app/static/fonts" / name, fonts / name)
    if narrate:
        narration = json.loads((VIDEO / "narration.json").read_text())
        audio = PUBLIC / "audio"
        audio.mkdir(exist_ok=True)
        binary = VIDEO / "node_modules/@remotion/compositor-darwin-arm64"
        env = {**os.environ, "DYLD_LIBRARY_PATH": str(binary)}
        metadata = []
        for section in narration:
            intermediate = audio / f"{section['id']}-source.wav"
            output = audio / f"{section['id']}.wav"
            subprocess.run(["say", "-v", "Samantha", "-r", str(section["rate"]), "-o", str(intermediate), "--file-format=WAVE", "--data-format=LEI16@48000",
                            section["text"]], check=True)
            subprocess.run([str(binary / "ffmpeg"), "-hide_banner", "-loglevel", "error", "-y",
                            "-i", str(intermediate), "-ar", "48000", "-ac", "1", "-af", "loudnorm=I=-18:TP=-2:LRA=7",
                            str(output)], check=True, env=env)
            intermediate.unlink()
            probe = json.loads(subprocess.check_output([
                str(binary / "ffprobe"), "-v", "error", "-show_format", "-of", "json", str(output),
            ], text=True, env=env))
            duration = float(probe["format"]["duration"])
            if section["start_seconds"] + duration > section["end_seconds"]:
                raise ValueError(f"Narration exceeds scene: {section['id']} ({duration:.2f}s)")
            metadata.append({**section, "duration_seconds": duration,
                             "sha256": hashlib.sha256(output.read_bytes()).hexdigest()})
        (PUBLIC / "audio/metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--narrate", action="store_true", help="macOS: regenerate Samantha speech; otherwise reuse committed WAV assets")
    prepare(parser.parse_args().narrate)
