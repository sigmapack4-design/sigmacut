#!/usr/bin/env python3
"""SIGMA CUT — web server."""
import os, shutil
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import pipeline

BASE = os.path.dirname(os.path.abspath(__file__))
app = FastAPI(title='SIGMA CUT')


class UrlReq(BaseModel):
    url: str
    num_clips: int = 3
    lang: str = 'auto'


@app.post('/api/process-url')
def process_url(req: UrlReq):
    if not req.url.startswith(('http://', 'https://')):
        raise HTTPException(400, 'Valid video link dein (http/https).')
    job = pipeline.start_job('url', url=req.url,
                             num_clips=max(1, min(5, req.num_clips)), lang=req.lang or 'auto')
    pipeline.launch(job)
    return {'job_id': job['id']}


@app.post('/api/upload')
async def upload(file: UploadFile = File(...), num_clips: int = Form(3), lang: str = Form('auto')):
    job = pipeline.start_job('upload', num_clips=max(1, min(5, num_clips)), lang=lang or 'auto')
    ext = os.path.splitext(file.filename or '')[1].lower() or '.mp4'
    if ext not in ('.mp4', '.mkv', '.webm', '.mov', '.m4v', '.avi'):
        ext = '.mp4'
    dest = os.path.join(pipeline.job_path(job['id']), 'source' + ext)
    job['src_name'] = 'source' + ext
    pipeline.save_job(job)
    total = 0
    with open(dest, 'wb') as f:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > 600 * 1024 * 1024:
                f.close(); os.unlink(dest)
                raise HTTPException(400, 'File 600MB se bari hai.')
            f.write(chunk)
    pipeline.launch(job)
    return {'job_id': job['id']}


@app.get('/api/jobs/{jid}')
def job_status(jid: str):
    job = pipeline.get_job(jid)
    if not job:
        raise HTTPException(404, 'Job nahi mila.')
    keys = ('id', 'stage', 'progress', 'message', 'clips', 'duration', 'language')
    return {k: job.get(k) for k in keys}


@app.get('/api/download/{jid}/{fname}')
def download(jid: str, fname: str):
    p = os.path.join(pipeline.job_path(jid), os.path.basename(fname))
    if not os.path.exists(p):
        raise HTTPException(404, 'File nahi mili.')
    return FileResponse(p, filename=f'sigmacut-{fname}', media_type='video/mp4')


app.mount('/media', StaticFiles(directory=pipeline.JOBS), name='media')
app.mount('/', StaticFiles(directory=os.path.join(BASE, 'static'), html=True), name='static')

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host='0.0.0.0', port=8900)
