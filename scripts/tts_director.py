#!/usr/bin/env python3
"""
human-tts-skill: Zero-dependency AI Voice Director CLI (Python 3.9+ stdlib only).
Capabilities:
  1. Free pre-flight linter (--check-only): catches sarcastic [chuckles] tags & previews English/SSML polyphone fixes
  2. Doubao Seed TTS 3.0 streaming synthesis with millisecond word-level alignment JSON
  3. Optional automated BGM ducking & -17.0 LUFS broadcast normalization (--bgm)
  4. Automatic ffprobe & ebur128 loudness QA receipt
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import uuid
from pathlib import Path

API_ROOT = "https://voice.cn-beijing.volces.com/api/v3/text-to-speech"


def load_env_file(env_path: Path | None) -> dict[str, str]:
    vals = dict(os.environ)
    if env_path and env_path.exists():
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            vals[k.strip()] = v.strip()
    return vals


def apply_pronunciation_dict(text: str, pdict: dict) -> tuple[str, list[str]]:
    """Inject English phonetic spellings & SSML Chinese polyphones without touching display captions."""
    notes: list[str] = []
    out = text.strip()

    for warn in pdict.get("risky_tags_warning", []):
        if warn["tag"] in out:
            notes.append(f"[WARN] 检测到风险情绪标签 {warn['tag']}: {warn['reason']}")

    for src, dst in pdict.get("english_phonetics", {}).items():
        if src in out and src != dst:
            out = out.replace(src, dst)
            notes.append(f"[FIX-EN] {src} -> {dst}")

    used_ssml = False
    if not out.startswith("<speak>"):
        poly = pdict.get("chinese_polyphones_ssml", {})
        for src in sorted(poly.keys(), key=len, reverse=True):
            dst = poly[src]
            if src in out:
                # Avoid double-wrapping inside already-injected <phoneme> tags
                out = re.sub(f"(?<!ph=\"hang2\">){re.escape(src)}", dst, out)
                used_ssml = True
                notes.append(f"[FIX-SSML] {src} -> {dst}")

    if used_ssml and not out.startswith("<speak>"):
        # Strip inline bracket emotion tags when wrapping in XML <speak> so tags are never read literally
        if re.search(r"\[[a-zA-Z_\s]+\]", out):
            out = re.sub(r"\[[a-zA-Z_\s]+\]\s*", "", out)
            notes.append("[INFO] 已自动剥离与 <speak> XML 混用的方括号情绪标签，防标签字面误读")
        out = f"<speak>{out}</speak>"

    return out, notes


def probe_audio_qa(path: Path) -> dict:
    info: dict = {"bytes": path.stat().st_size}
    if shutil.which("ffprobe"):
        dur = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            text=True,
        ).strip()
        info["duration_sec"] = round(float(dur), 2)
    if shutil.which("ffmpeg"):
        eb = subprocess.run(
            ["ffmpeg", "-hide_banner", "-i", str(path), "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"],
            capture_output=True,
            text=True,
        ).stderr
        lufs = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", eb)
        peak = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", eb)
        if lufs:
            info["lufs"] = float(lufs[-1])
        if peak:
            info["peak_dbfs"] = float(peak[-1])
    return info


def mix_bgm_to_target_lufs(voice_mp3: Path, bgm_path: Path, out_mp3: Path, bgm_rel_db: float = -12.0, target_lufs: float = -17.0) -> dict:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is required for --bgm mixing")
    v_qa = probe_audio_qa(voice_mp3)
    dur = v_qa.get("duration_sec", 5.0)
    v_lufs = v_qa.get("lufs", -15.0)
    bgm_shaped = out_mp3.with_suffix(".bgm_tmp.wav")
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", str(bgm_path),
            "-af", f"aformat=sample_rates=44100:channel_layouts=stereo,atrim=0:{dur:.3f},acompressor=threshold=-26dB:ratio=3.5:attack=12:release=280:makeup=5dB,treble=g=4.5:f=2000",
            "-c:a", "pcm_s16le", str(bgm_shaped),
        ],
        check=True,
    )
    b_lufs = probe_audio_qa(bgm_shaped).get("lufs", -19.0)
    eff_db = (v_lufs - b_lufs) + bgm_rel_db
    bgm_gain = 10.0 ** (eff_db / 20.0)
    fade_out_st = max(0.0, dur - 0.8)
    fc = (
        f"[0:a]aformat=sample_rates=44100:channel_layouts=stereo[v];"
        f"[1:a]volume={bgm_gain:.5f},afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_st:.3f}:d=0.8[b];"
        f"[v][b]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
        f"loudnorm=I={target_lufs}:TP=-1.0:LRA=7[out]"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(voice_mp3), "-i", str(bgm_shaped),
            "-filter_complex", fc, "-map", "[out]",
            "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "44100", str(out_mp3),
        ],
        check=True,
    )
    if bgm_shaped.exists():
        bgm_shaped.unlink()
    return probe_audio_qa(out_mp3)


def synthesize_item(api_key: str, voice_id: str, settings: dict, tts_text: str, out_mp3: Path, out_sub: Path) -> dict:
    import hashlib
    import urllib.parse

    body = {
        "text": tts_text,
        "model_id": settings.get("model_id", "doubao-seed-tts-3.0"),
        "language_code": settings.get("language_code", "zh"),
        "output_format": settings.get("output_format", {"format": "mp3", "sample_rate": 24000, "bit_rate": 64000}),
        "voice_settings": settings.get("voice_settings", {"speed": 1.04, "volume": 1.0, "pitch": 0}),
        "enable_subtitle": True,
    }
    url = f"{API_ROOT}/{urllib.parse.quote(voice_id, safe='')}/streaming"
    req_id = str(uuid.uuid4())
    req = urllib.request.Request(
        url=url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={
            "X-Api-Key": api_key,
            "Content-Type": "application/json",
            "X-Request-Id": req_id,
        },
    )
    chunks: list[bytes] = []
    alignments: list[dict] = []
    closed = False

    with urllib.request.urlopen(req, timeout=120) as resp:
        for raw in resp:
            if not raw.strip():
                continue
            ev = json.loads(raw.decode("utf-8"))
            et = ev.get("event")
            if et == "audio" and ev.get("audio"):
                chunks.append(base64.b64decode(ev["audio"], validate=True))
            elif et == "alignment":
                alignments.append(ev)
            elif et == "final":
                closed = ev.get("reason") == "TTS_STREAM_FINAL_REASON_CLOSED"
            elif et == "error":
                raise RuntimeError(f"TTS API error: {ev}")

    audio = b"".join(chunks)
    if not closed or not audio:
        raise RuntimeError(f"Incomplete TTS stream response for {out_mp3.name}")

    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    out_mp3.write_bytes(audio)
    words = [
        {"word": w.get("word", ""), "start": w.get("startTime", 0.0), "end": w.get("endTime", 0.0)}
        for seg in alignments
        for w in seg.get("words", [])
    ]
    out_sub.write_text(json.dumps({"voice_id": voice_id, "words": words, "segments": alignments}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    qa = probe_audio_qa(out_mp3)
    qa.update({"request_id": req_id, "word_count": len(words), "text_sha256": hashlib.sha256(tts_text.encode("utf-8")).hexdigest()})
    return qa


def main() -> None:
    import urllib.parse

    ap = argparse.ArgumentParser(description="human-tts-skill: AI Voiceover Director & Polyphone Guard")
    ap.add_argument("--manifest", required=True, help="Path to JSON narration manifest")
    ap.add_argument("--dict", default=str(Path(__file__).resolve().parent.parent / "references" / "pronunciation_dict.json"))
    ap.add_argument("--env-file", help="Path to .env containing DOUBAO_SPEECH_API_KEY")
    ap.add_argument("--bgm", help="Optional background music WAV/MP3 loop to auto-mix at -17.0 LUFS")
    ap.add_argument("--check-only", action="store_true", help="Zero-cost pre-flight audit of polyphones & risky emotion tags")
    args = ap.parse_args()

    manifest_path = Path(args.manifest).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pdict = json.loads(Path(args.dict).read_text(encoding="utf-8"))
    out_dir = manifest_path.parent
    voice_id = manifest["voice_id"]
    settings = manifest.get("settings", {"model_id": "doubao-seed-tts-3.0", "language_code": "zh", "enable_subtitle": True})

    if args.check_only:
        print(f"=== [human-tts-skill] PRE-FLIGHT AUDIT ({manifest_path.name} | voice={voice_id}) ===")
        for item in manifest["items"]:
            tts_text, notes = apply_pronunciation_dict(item["text"], pdict)
            print(f"\n[{item['id']}]")
            for n in notes:
                print(" ", n)
            if not notes:
                print("  [OK] 无风险情绪标签，无多音字/术语改写项")
            print("  FINAL TTS:", tts_text[:200] + ("..." if len(tts_text) > 200 else ""))
        return

    env = load_env_file(Path(args.env_file) if args.env_file else None)
    api_key = env.get("DOUBAO_SPEECH_API_KEY", "").strip()
    if not api_key:
        sys.exit("Missing DOUBAO_SPEECH_API_KEY (set env var or pass --env-file)")

    receipt: dict = {"skill": "human-tts-skill", "engine": "doubao-seed-tts-3.0", "voice_id": voice_id, "items": {}}
    total_dur = 0.0
    bgm_path = Path(args.bgm).resolve() if args.bgm else None

    for item in manifest["items"]:
        tts_text, notes = apply_pronunciation_dict(item["text"], pdict)
        for n in notes:
            print(f"[{item['id']}] {n}")
        out_mp3 = out_dir / item["output"]
        out_sub = out_dir / f"{item['id']}_subtitles.json"
        qa = synthesize_item(api_key, voice_id, settings, tts_text, out_mp3, out_sub)
        if bgm_path and bgm_path.exists():
            mixed_mp3 = out_mp3.with_name(out_mp3.stem + "_mixed.mp3")
            qa["mixed"] = mix_bgm_to_target_lufs(out_mp3, bgm_path, mixed_mp3)
        receipt["items"][item["id"]] = qa
        total_dur += qa.get("duration_sec", 0.0)
        print(f"[{item['id']}] OK dur={qa.get('duration_sec')}s lufs={qa.get('lufs')} words={qa.get('word_count')}")

    receipt["total_duration_sec"] = round(total_dur, 2)
    (out_dir / "batch-receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"ALL DONE | total={total_dur:.2f}s")


if __name__ == "__main__":
    main()
