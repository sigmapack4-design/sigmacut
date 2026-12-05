// SIGMA CUT frontend
(function () {
  const $ = (s) => document.querySelector(s);
  const urlInput = $('#urlInput'), goBtn = $('#goBtn'), errBox = $('#errBox');
  const progressCard = $('#progressCard'), statusMsg = $('#statusMsg'), barFill = $('#barFill');
  const results = $('#results'), clipGrid = $('#clipGrid'), resultsSub = $('#resultsSub');
  let mode = 'link', pickedFile = null, polling = null;

  // marquee
  const words = ['TikTok', 'YouTube', 'Instagram', 'Facebook', 'Reels', 'Shorts', 'Podcasts', 'Vlogs'];
  const chunk = words.map((w) => `<span class="brand">${w}</span>`).join('');
  $('#mqTrack').innerHTML = chunk + chunk;

  // entrance animation (optional)
  if (typeof gsap !== 'undefined') {
    gsap.from('.hero h1', { y: 34, opacity: 0, duration: .8, ease: 'power3.out' });
    gsap.from('.tool', { y: 40, opacity: 0, duration: .8, delay: .15, ease: 'power3.out' });
    gsap.from('.hero .sub', { y: 20, opacity: 0, duration: .7, delay: .1, ease: 'power3.out' });
  }

  // tabs
  const tabLink = $('#tabLink'), tabUpload = $('#tabUpload');
  function setMode(m) {
    mode = m;
    tabLink.classList.toggle('active', m === 'link');
    tabUpload.classList.toggle('active', m === 'upload');
    $('#paneLink').style.display = m === 'link' ? '' : 'none';
    $('#paneUpload').style.display = m === 'upload' ? '' : 'none';
  }
  tabLink.onclick = () => setMode('link');
  tabUpload.onclick = () => setMode('upload');

  // upload picking
  const drop = $('#dropZone'), fileInput = $('#fileInput');
  drop.onclick = () => fileInput.click();
  fileInput.onchange = () => { if (fileInput.files[0]) setFile(fileInput.files[0]); };
  ['dragover', 'dragenter'].forEach(e => drop.addEventListener(e, ev => { ev.preventDefault(); drop.classList.add('over'); }));
  ['dragleave', 'drop'].forEach(e => drop.addEventListener(e, ev => { ev.preventDefault(); drop.classList.remove('over'); }));
  drop.addEventListener('drop', ev => { const f = ev.dataTransfer.files[0]; if (f) setFile(f); });
  function setFile(f) {
    pickedFile = f;
    $('#fileName').textContent = f.name + ' (' + (f.size / 1048576).toFixed(1) + ' MB)';
  }

  function showErr(msg) { errBox.textContent = msg; errBox.style.display = 'block'; }
  function hideErr() { errBox.style.display = 'none'; }

  const STAGE_ORDER = ['downloading', 'transcribing', 'scoring', 'rendering', 'done'];
  function setSteps(stage) {
    const idx = STAGE_ORDER.indexOf(stage);
    document.querySelectorAll('.step').forEach(el => {
      const s = STAGE_ORDER.indexOf(el.dataset.stage);
      el.classList.toggle('active', s === idx);
      el.classList.toggle('done', s < idx || stage === 'done');
    });
  }

  function fmtTime(sec) {
    sec = Math.round(sec || 0);
    return Math.floor(sec / 60) + ':' + String(sec % 60).padStart(2, '0');
  }

  function renderClips(job) {
    clipGrid.innerHTML = '';
    (job.clips || []).forEach((c, i) => {
      const card = document.createElement('div');
      card.className = 'clip';
      card.innerHTML = `
        <video controls preload="metadata" src="/media/${job.id}/${c.file}" poster="/media/${job.id}/${c.thumb}"></video>
        <div class="body">
          <span class="score">Viral Score ${c.score}</span>
          <h4></h4>
          <div class="meta">Clip ${i + 1} • ${fmtTime(c.dur)} • ${fmtTime(c.start)} – ${fmtTime(c.end)}</div>
          <a class="dl" href="/api/download/${job.id}/${c.file}">Download Clip</a>
        </div>`;
      card.querySelector('h4').textContent = c.title;
      clipGrid.appendChild(card);
    });
    resultsSub.textContent = (job.clips || []).length + ' clips • Video language: ' + (job.language || 'auto');
    results.style.display = 'block';
    results.scrollIntoView({ behavior: 'smooth' });
    if (typeof gsap !== 'undefined') gsap.from('.clip', { y: 30, opacity: 0, stagger: .12, duration: .6, ease: 'power3.out' });
  }

  function poll(jobId) {
    clearInterval(polling);
    polling = setInterval(async () => {
      try {
        const r = await fetch('/api/jobs/' + jobId);
        const job = await r.json();
        statusMsg.textContent = job.message || '';
        barFill.style.width = (job.progress || 2) + '%';
        setSteps(job.stage);
        if (job.stage === 'done') {
          clearInterval(polling);
          goBtn.disabled = false; goBtn.textContent = 'Get Viral Clips';
          renderClips(job);
        } else if (job.stage === 'error') {
          clearInterval(polling);
          goBtn.disabled = false; goBtn.textContent = 'Get Viral Clips';
          showErr(job.message || 'Kuch ghalat ho gaya.');
        }
      } catch (e) { /* keep polling */ }
    }, 2000);
  }

  goBtn.onclick = async () => {
    hideErr();
    const num = $('#numClips').value, lang = $('#langSel').value;
    goBtn.disabled = true; goBtn.textContent = 'Processing…';
    progressCard.style.display = 'block';
    results.style.display = 'none';
    setSteps('downloading'); barFill.style.width = '4%';
    statusMsg.textContent = 'Job shuru ho raha hai…';
    progressCard.scrollIntoView({ behavior: 'smooth', block: 'center' });
    try {
      let jobId;
      if (mode === 'link') {
        const url = urlInput.value.trim();
        if (!url) throw new Error('Pehle video ka link paste karein.');
        const r = await fetch('/api/process-url', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ url, num_clips: parseInt(num), lang })
        });
        const data = await r.json();
        if (!r.ok) throw new Error(data.detail || 'Server error');
        jobId = data.job_id;
      } else {
        if (!pickedFile) throw new Error('Pehle video file select karein.');
        statusMsg.textContent = 'Video upload ho raha hai…';
        const fd = new FormData();
        fd.append('file', pickedFile); fd.append('num_clips', num); fd.append('lang', lang);
        const r = await fetch('/api/upload', { method: 'POST', body: fd });
        const data = await r.json();
        if (!r.ok) throw new Error(data.detail || 'Upload fail');
        jobId = data.job_id;
      }
      poll(jobId);
    } catch (e) {
      goBtn.disabled = false; goBtn.textContent = 'Get Viral Clips';
      showErr(e.message);
    }
  };
})();
