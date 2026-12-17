#!/usr/bin/env python3
"""Transcribe speech (Urdu by default) with faster-whisper, word timestamps included.

Usage: transcribe.py INPUT.(mp4|wav) OUT.json [--lang ur|en|ar|auto] [--model large-v3]
Prints "[start-end] text" lines and writes segments + words to OUT.json.

Notes from use:
- Never pass an initial_prompt: Whisper copies it into the output.
- Students often mix Urdu / Arabic / English. If a stretch looks wrong, cut it out and
  re-run it with --lang ar / --lang en.
- Audio is decoded with ffmpeg here (faster-whisper's own decoder breaks on some PyAV versions).
"""
import argparse
import json
import subprocess

import numpy as np
from faster_whisper import WhisperModel


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("out")
    ap.add_argument("--lang", default="ur")
    ap.add_argument("--model", default="large-v3")
    a = ap.parse_args()

    pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", a.input, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    audio = np.frombuffer(pcm, np.float32)
    model = WhisperModel(a.model, device="cpu", compute_type="int8")
    segs, info = model.transcribe(audio, language=None if a.lang == "auto" else a.lang, beam_size=5,
                                  word_timestamps=True, vad_filter=True,
                                  condition_on_previous_text=False, temperature=0)
    print("LANG", info.language, round(info.language_probability, 2))
    out = []
    for s in segs:
        out.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(),
                    "words": [[round(w.start, 2), round(w.end, 2), w.word.strip()] for w in s.words]})
        print(f"[{s.start:6.2f}-{s.end:6.2f}] {s.text.strip()}", flush=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
