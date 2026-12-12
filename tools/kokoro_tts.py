"""Kokoro TTS helper, run with the Kokoro venv's python (kokoro-onnx, soundfile).

  python kokoro_tts.py <spec.json> <model.onnx> <voices.bin> <voice> <speed>

spec.json: [{"text": ..., "path": ...wav}, ...]
"""
import json
import sys

import soundfile as sf
from kokoro_onnx import Kokoro

spec, model, voices, voice, speed = sys.argv[1:6]
k = Kokoro(model, voices)
with open(spec, encoding="utf-8") as fh:
    jobs = json.load(fh)
for j in jobs:
    audio, sr = k.create(j["text"], voice=voice, speed=float(speed), lang="en-us")
    sf.write(j["path"], audio, sr)
print(f"kokoro: {len(jobs)} clips, voice {voice}")
