---
name: human-tts-skill
description: >-
  Synthesize natural, human-feel ("活人感") Chinese & bilingual voiceovers without robotic cadence,
  embarrassing polyphone/acronym mispronunciations (e.g. reading 五行代码 as wǔ xíng or PyTorch as P-Torch),
  or accidentally sarcastic emotion tags (e.g. [chuckles] sounding like a cold scoff).
  Includes zero-dependency dry-run linting, SSML polyphone dictionary injection, Doubao Seed TTS 3.0
  streaming synthesis with millisecond word-level alignment JSON, and automated BGM + SFX + -17 LUFS mixing.
  Use whenever the user asks to generate AI voiceovers, narrate slides/courses/videos, audit TTS scripts
  for polyphones, or mix dry TTS audio into broadcast-ready narration.
---

# Human-Feel TTS Director (`human-tts-skill`)

Turn raw Chinese or bilingual scripts into natural, conversational, broadcast-ready voiceovers (`-17 LUFS`) while intercepting the 3 most common production bloopers **before** spending API quota.

## Core 5-Step Director Workflow

1. **Route Persona & 3-Gear Emotional Arc** (see [references/voice_emotion_guardrails.md](references/voice_emotion_guardrails.md)):
   - **Relaxed conversational host / commentary**: Relaxed young conversational voice (e.g. `向阳_松弛闲聊` style, `speed=0.96~0.98`). Sculpt dynamic emotional rise-and-fall using Seed TTS 3.0 **prosody emotion tags** (`[curious]` setup → `[surprised]` blooper/twist reaction → `[happy]` / `[excited]` solution & CTA), while **banning** non-verbal chuckle tags (`[chuckles]`).
   - **Fast short-video tech/product sharing**: Close-mic creator voice (e.g. `熬夜极客君` `S_7JwjrYoi2`, `speed=1.02~1.04`).
   - **Long-form slide lectures & corporate training**: Crisp articulate tutor voice (e.g. `摸鱼羊学长` `S_n3FkrYoi2`, `speed=1.02~1.04`).
2. **Run Free Pre-Flight Linter (`--check-only`)**:
   - Always run `scripts/tts_director.py --manifest <manifest.json> --check-only` first (`0` API cost).
   - Automatically rewrites English terms (`PyTorch -> PieTorch`, `Seed TTS -> Seed，T-T-S`) and wraps Chinese polyphones (`五行代码`, `这一行`, `调参`, `重载`) in native SSML `<phoneme alphabet="py" ph="...">` tags while keeping on-screen display captions untouched.
   - Flags risky emotion tags (`[chuckles]`, `[轻笑]`, `[laughs]`) that produce smug nasal scoffs ("哼哼") on deeper male voices.
3. **Stream Synthesis + Export Word-Level Millisecond Timestamps**:
   - Run `scripts/tts_director.py --manifest <manifest.json> --env-file <.env>`.
   - Saves `<id>.mp3`, `<id>_subtitles.json` (millisecond word alignment), and `batch-receipt.json` (`duration_sec`, `lufs`, `peak_dbfs`).
4. **Automated Timestamp SFX + Lo-Fi BGM Mixing (Optional `--bgm`)**:
   - Dry TTS voice fatigues mobile listeners within 15 seconds. Pass `--bgm <loop.wav>` (or mix downstream) to duck a subtle bed (`-17.5 dB` below speech) and normalize master loudness to **`-17.0 LUFS`** (`True Peak <= -1.0 dBFS`).
5. **Post-Synthesis ASR & Ear Verification**:
   - Spot-check polyphone lines and verify transcript match via STT (`gpt-transcribe` / Whisper) to catch slurred acronyms or trailing cut-offs before publishing.

## Quick Commands

```bash
# 1. Zero-cost pre-flight audit (polyphones + sarcastic tag check)
python scripts/tts_director.py --manifest examples/sample_manifest.json --check-only

# 2. Synthesize MP3 + word-level timestamps + LUFS QA receipt
python scripts/tts_director.py --manifest examples/sample_manifest.json --env-file .env

# 3. Synthesize and auto-mix with subtle BGM normalized to -17 LUFS
python scripts/tts_director.py --manifest examples/sample_manifest.json --env-file .env --bgm assets/lofi_loop.wav
```

## Supported Engines & Roadmap

- **v0.1 (Current)**: **Volcengine Doubao Seed TTS 3.0** (`doubao-seed-tts-3.0`) — streaming JSONL HTTP v3, native `<phoneme alphabet="py">` SSML, word-level subtitle timestamps, zero third-party Python dependencies.
- **v0.2 (Planned)**: **MiniMax Voice Design + Multi-Engine Router** — design bespoke conversational personas from natural-language prompts and route across Doubao / MiniMax / Fish Audio.
- **v0.3 (Community)**: Community-curated Chinese polyphone & tech acronym anti-blooper dictionary (`references/pronunciation_dict.json`).
