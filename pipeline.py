#!/usr/bin/env python3
"""SIGMA CUT pipeline: download -> transcribe -> viral moments -> 9:16 captioned clips."""
import os, re, json, subprocess, threading, time, uuid

BASE = os.path.dirname(os.path.abspath(__file__))
JOBS = os.path.join(BASE, 'jobs')
VENV_PY = os.environ.get('SIGMACUT_VENV_PY', os.path.join(BASE, 'venv', 'bin', 'python'))
WHISPER_PY = os.environ.get('SIGMACUT_WHISPER_PY',
                            os.path.expanduser('~/workspace/tools/whisper-venv/bin/python'))
os.makedirs(JOBS, exist_ok=True)

HOOK_WORDS = set('''how why what secret stop never nobody everybody someone money free rich poor
mistake mistakes truth lie lies shocked shocking amazing unbelievable incredible viral hack hacks
trick tricks tip tips learn watch wait listen look imagine remember warning danger success fail
failed win lose love hate fear dream million billion dollar dollars rs rupees paisa muft kaise
kyun sach jhoot ghalti paisa kamai munafa nuksan jeet haar'''.split())
SCRIPT_HOOKS = ['کیسے', 'کیوں', 'راز', 'حقیقت', 'غلطی', 'پیسہ', 'مفت', 'حیران', 'دیکھو', 'سنو',
                'कैसे', 'क्यों', 'सच', 'गलती', 'पैसा', 'मुफ्त']

_jobs = {}
_lock = threading.Lock()


def job_path(jid):
    return os.path.join(JOBS, jid)


def save_job(job):
    with open(os.path.join(job_path(job['id']), 'job.json'), 'w') as f:
        json.dump(job, f, ensure_ascii=False)


def get_job(jid):
    with _lock:
        if jid in _jobs:
            return _jobs[jid]
    p = os.path.join(job_path(jid), 'job.json')
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    return None


def update(job, **kw):
    job.update(kw)
    save_job(job)


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def ffprobe_dur(path):
    r = run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path])
    try:
        return float(r.stdout.strip())
    except Exception:
        return 0.0


# ---------------- moment scoring ----------------

def score_window(words_text, dur, n_words, avg_logprob):
    text = words_text.lower()
    score = 30.0
    hits = sum(1 for w in re.findall(r"[a-z']+", text) if w in HOOK_WORDS)
    hits += sum(2 for h in SCRIPT_HOOKS if h in words_text)
    score += min(hits * 4, 28)
    score += min(text.count('?') * 6, 12)
    score += min(text.count('!') * 3, 6)
    score += min(len(re.findall(r'\d+', text)) * 3, 9)
    if '[' in text and ('laughter' in text or 'applause' in text or 'music' in text):
        score += 6
    wps = n_words / max(dur, 1)
    if 1.8 <= wps <= 3.2:
        score += 10
    elif 1.2 <= wps < 1.8 or 3.2 < wps <= 4.0:
        score += 5
    score += max(0.0, (avg_logprob + 1.2)) * 4  # clearer speech scores a bit higher
    return max(35, min(97, round(score)))


def find_moments(segments, num_clips):
    """Sliding windows of transcript segments, 25-62s, scored; top non-overlapping."""
    candidates = []
    n = len(segments)
    for i in range(n):
        start = segments[i]['start']
        words, logps, j = [], [], i
        while j < n and segments[j]['end'] - start <= 62:
            words.extend(segments[j]['words'])
            logps.append(segments[j]['avg_logprob'])
            dur = segments[j]['end'] - start
            if dur >= 25 and words:
                text = ' '.join(w['word'] for w in words)
                candidates.append({
                    'start': round(start, 2), 'end': round(segments[j]['end'], 2),
                    'dur': round(dur, 2), 'words': words,
                    'score': score_window(text, dur, len(words),
                                          sum(logps) / len(logps) if logps else -0.5),
                })
            j += 1
    candidates.sort(key=lambda c: -c['score'])
    picked = []
    for c in candidates:
        if all(c['end'] <= p['start'] + 2 or c['start'] >= p['end'] - 2 for p in picked):
            picked.append(c)
        if len(picked) >= num_clips:
            break
    picked.sort(key=lambda c: -c['score'])
    for rank, c in enumerate(picked, 1):
        c['rank'] = rank
        c['title'] = make_title(c['words'])
    return picked


def make_title(words):
    text = ' '.join(w['word'] for w in words).strip()
    text = re.split(r'(?<=[.?!])\s+', text)[0]
    parts = text.split()
    title = ' '.join(parts[:8]).strip(' ,')
    if not title:
        title = 'Viral Moment'
    if re.fullmatch(r"[\x00-\x7F\s'’]+", title):
        title = title.title()
    return title


# ---------------- captions (ASS, word-by-word highlight) ----------------

def ass_time(t):
    t = max(0.0, t)
    h = int(t // 3600); m = int((t % 3600) // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass(words, clip_start, out_path):
    # group words into lines of <=4, break on >0.7s pauses
    lines, cur, last_end = [], [], None
    for w in words:
        if cur and (len(cur) >= 4 or (last_end is not None and w['start'] - last_end > 0.7)):
            lines.append(cur); cur = []
        cur.append(w); last_end = w['end']
    if cur:
        lines.append(cur)
    events = []
    for line in lines:
        texts = [w['word'].strip().upper() for w in line]
        for k, w in enumerate(line):
            start = w['start'] - clip_start
            end = max(w['end'] - clip_start, start + 0.18)
            parts = []
            for m, t in enumerate(texts):
                if m == k:
                    parts.append(r'{\c&H0018C5F5&}' + t + r'{\c&H00FFFFFF&}')
                else:
                    parts.append(t)
            events.append((start, end, ' '.join(parts)))
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Noto Sans,64,&H00FFFFFF,&H0018C5F5,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,5,0,2,50,50,330,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    with open(out_path, 'w') as f:
        f.write(header)
        for s, e, t in events:
            f.write(f"Dialogue: 0,{ass_time(s)},{ass_time(e)},Default,,0,0,0,,{t}\n")
    return len(events)


# ---------------- clip rendering ----------------

def render_clip(job_dir, src, moment, idx):
    start, dur = moment['start'], moment['dur']
    ass = os.path.join(job_dir, f'clip{idx}.ass')
    build_ass(moment['words'], start, ass)
    out = os.path.join(job_dir, f'clip{idx}.mp4')
    fc = ("[0:v]split[a][b];"
          "[a]scale=270:480,boxblur=22:4,scale=1080:1920,eq=brightness=-0.14[bg];"
          "[b]scale=1080:-2[fg];"
          f"[bg][fg]overlay=(W-w)/2:(H-h)/2,subtitles='{ass}'[v]")
    r = run(['ffmpeg', '-y', '-v', 'error', '-ss', str(start), '-i', src, '-t', str(dur),
             '-filter_complex', fc, '-map', '[v]', '-map', '0:a',
             '-c:v', 'libx264', '-profile:v', 'high', '-pix_fmt', 'yuv420p',
             '-crf', '20', '-preset', 'veryfast',
             '-c:a', 'aac', '-ar', '48000', '-ac', '2', out])
    if r.returncode != 0 or not os.path.exists(out):
        raise RuntimeError('clip render failed: ' + (r.stderr or '')[-400:])
    thumb = os.path.join(job_dir, f'clip{idx}.jpg')
    run(['ffmpeg', '-y', '-v', 'error', '-ss', '1', '-i', out, '-frames:v', '1', '-q:v', '4', thumb])
    return {'file': f'clip{idx}.mp4', 'thumb': f'clip{idx}.jpg', 'title': moment['title'],
            'score': moment['score'], 'start': moment['start'], 'end': moment['end'],
            'dur': moment['dur']}


# ---------------- main job ----------------

def process(job):
    jid = job['id']
    jd = job_path(jid)
    try:
        src = os.path.join(jd, job.get('src_name', 'source.mp4'))
        if job['source_type'] == 'url':
            update(job, stage='downloading', progress=8, message='Video download ho raha hai…')
            r = run([VENV_PY, '-m', 'yt_dlp', '-f', 'bv*[height<=720]+ba/b[height<=720]/b',
                     '--merge-output-format', 'mp4', '--no-playlist', '-o', src, job['url']],
                    timeout=1200)
            if r.returncode != 0 or not os.path.exists(src):
                raise RuntimeError('Download fail ho gaya — link check karein. ' + (r.stderr or '')[-300:])
        dur = ffprobe_dur(src)
        if dur <= 0:
            raise RuntimeError('Video file parhi nahi ja saki.')
        if dur > 1800:
            raise RuntimeError('Video 30 minute se lamba hai — v1 mein max 30 min supported hai.')
        update(job, stage='transcribing', progress=25, duration=round(dur, 1),
               message='Audio transcribe ho raha hai (Whisper AI)…')
        audio = os.path.join(jd, 'audio.wav')
        r = run(['ffmpeg', '-y', '-v', 'error', '-i', src, '-vn', '-ar', '16000', '-ac', '1', audio])
        if r.returncode != 0:
            raise RuntimeError('Audio extract fail.')
        tj = os.path.join(jd, 'transcript.json')
        r = run([WHISPER_PY, os.path.join(BASE, 'transcribe.py'), audio, tj, job.get('lang', 'auto')],
                timeout=3600)
        if r.returncode != 0 or not os.path.exists(tj):
            raise RuntimeError('Transcription fail: ' + (r.stderr or '')[-300:])
        with open(tj) as f:
            transcript = json.load(f)
        segs = [s for s in transcript['segments'] if s['words']]
        if len(segs) < 2:
            raise RuntimeError('Is video mein clear speech nahi mili — clips nahi ban sakay.')
        update(job, stage='scoring', progress=55, language=transcript['language'],
               message='AI viral moments dhoondh raha hai…')
        moments = find_moments(segs, job.get('num_clips', 3))
        if not moments:
            raise RuntimeError('Koi suitable moment nahi mila (video bohat chhota hai?).')
        update(job, stage='rendering', progress=65, message='Clips render ho rahe hain…', clips=[])
        clips = []
        for i, m in enumerate(moments):
            clip = render_clip(jd, src, m, i + 1)
            clips.append(clip)
            update(job, clips=clips, progress=65 + int(33 * (i + 1) / len(moments)),
                   message=f'Clip {i + 1}/{len(moments)} tayyar…')
        update(job, stage='done', progress=100, message='Clips tayyar hain!', clips=clips)
    except Exception as e:
        update(job, stage='error', message=str(e)[:500])


def start_job(source_type, url=None, num_clips=3, lang='auto'):
    jid = uuid.uuid4().hex[:12]
    os.makedirs(job_path(jid), exist_ok=True)
    job = {'id': jid, 'source_type': source_type, 'url': url, 'num_clips': num_clips,
           'lang': lang, 'stage': 'queued', 'progress': 2, 'message': 'Job shuru ho raha hai…',
           'clips': [], 'created': time.time()}
    with _lock:
        _jobs[jid] = job
    save_job(job)
    return job


def launch(job):
    t = threading.Thread(target=process, args=(job,), daemon=True)
    t.start()
