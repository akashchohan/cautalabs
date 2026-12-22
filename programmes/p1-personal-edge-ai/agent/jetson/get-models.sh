#!/usr/bin/env bash
# Download the ears' models into a folder, once, and check that they are exactly the ones that were tested.
#   words: NVIDIA Nemotron Speech Streaming EN 0.6B (662 MB)    speech: Silero VAD (0.6 MB)
#   finished or only pausing: Smart Turn v3.2 (8.7 MB, BSD-2)   whose voice: CAM++ (30 MB, Apache-2.0)
set -euo pipefail
mkdir -p "$1" && cd "$1"
hf=https://huggingface.co
words=$hf/csukuangfj2/sherpa-onnx-nemotron-speech-streaming-en-0.6b-560ms-int8-2026-04-25/resolve/52056fdc070914a48dcd68b31b44d6a6f5b85902
get() { [ -s "$1" ] || { curl -fsSL --retry 5 -o "$1.part" "$2" && mv "$1.part" "$1"; }; }
for file in encoder.int8.onnx decoder.int8.onnx joiner.int8.onnx tokens.txt; do get $file $words/$file; done
get silero_vad.onnx https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx
get turn.onnx $hf/pipecat-ai/smart-turn-v3/resolve/f766f81d3cfdf7737ac64aad813d91bbfd56bf93/smart-turn-v3.2-cpu.onnx
get speaker.onnx $hf/csukuangfj/speaker-embedding-models/resolve/7829dca2f727a909e19d85983779c16db91a8f98/3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx
shasum -a 256 --check --quiet <<SUMS
7d932213491ad355c6e5576705dc3494731a52af87d7a1b954559340147909d8  encoder.int8.onnx
0be9702c2f427a2b6bb241d298e0d3836a558de1f5b9fd3018f1cce6e2b3fa98  decoder.int8.onnx
a35eac38a22ebceb04d230ed7afe0d68f446ba6914a036b97f14fece95967e23  joiner.int8.onnx
9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6  silero_vad.onnx
2bb026316b14a660486a75b1733cd3fbab8c2fd0314dc9af7be49f8cca967e4f  turn.onnx
98daf9bcf1c8abf3db374fec4c27a5eda7c58705bb3f180d057b085a72a88bb5  speaker.onnx
SUMS
