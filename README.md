# SIGMA CUT — AI Video Clipping Tool

Paste a video link or upload a video → SIGMA CUT transcribes it, finds the most viral moments, and renders vertical 9:16 clips with animated word-by-word captions.

## Run it free on GitHub Codespaces

1. Click **Code → Codespaces → Create codespace on main** (first setup takes a few minutes — it installs ffmpeg, the AI model and all packages automatically).
2. The app starts by itself on port **8900**. When the popup appears, open the forwarded link.
3. To share the link publicly: open the **Ports** tab, right-click port 8900 → **Port Visibility → Public**. Anyone with the link can then use the tool while the codespace is running.

Free Codespaces hours: 60 hours/month on a personal account. The codespace sleeps when idle — reopen it from github.com/codespaces whenever you need the tool live.

## Run locally

```bash
sudo apt install ffmpeg fonts-noto
pip install -r requirements.txt
python3 -c "from huggingface_hub import snapshot_download; snapshot_download('Systran/faster-whisper-small', local_dir='models/whisper-small')"
SIGMACUT_MODEL=$PWD/models/whisper-small python3 app.py
# open http://localhost:8900
```
