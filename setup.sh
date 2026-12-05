#!/bin/bash
# SIGMA CUT — Codespaces one-time setup
set -e
echo "== Installing ffmpeg + fonts =="
sudo apt-get update -qq && sudo apt-get install -y -qq ffmpeg fonts-noto > /dev/null
echo "== Installing Python packages =="
pip install -q -r requirements.txt
echo "== Downloading Whisper model (small) =="
python3 -c "from huggingface_hub import snapshot_download; snapshot_download('Systran/faster-whisper-small', local_dir='models/whisper-small')"
echo "== Setup complete =="
