#!/usr/bin/env python3
"""Run under the whisper venv python. Usage: transcribe.py <audio.wav> <out.json> <lang|auto>"""
import sys, os, json
from faster_whisper import WhisperModel

audio, out, lang = sys.argv[1], sys.argv[2], sys.argv[3]
model = WhisperModel(os.environ.get('SIGMACUT_MODEL',
                                    os.path.expanduser('~/workspace/models/whisper-small')),
                     device='cpu', compute_type='int8')

# Decode the 16k mono WAV ourselves: this venv's PyAV is incompatible with
# faster-whisper's decode_audio (metadata_errors kwarg), so feed a numpy array.
import wave
import numpy as np
with wave.open(audio, 'rb') as w:
    frames = w.readframes(w.getnframes())
pcm = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
segments, info = model.transcribe(pcm,
                                  language=None if lang == 'auto' else lang,
                                  word_timestamps=True, vad_filter=True, beam_size=1)
data = {'language': info.language, 'duration': info.duration, 'segments': []}
for s in segments:
    data['segments'].append({
        'start': round(s.start, 2), 'end': round(s.end, 2),
        'text': s.text.strip(),
        'avg_logprob': round(getattr(s, 'avg_logprob', 0) or 0, 3),
        'words': [{'start': round(w.start, 2), 'end': round(w.end, 2), 'word': w.word}
                  for w in (s.words or [])],
    })
with open(out, 'w') as f:
    json.dump(data, f, ensure_ascii=False)
print('transcribed:', info.language, round(info.duration, 1), 's,', len(data['segments']), 'segments')
