'use strict';
/* 학습 스튜디오 UI — plain JS, no build step. State lives in S; render() redraws from it. */

// ------------------------------------------------------------------ helpers
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmtLen = (sec) => {
  sec = Math.round(sec || 0);
  if (sec < 60) return `${sec}초`;
  const m = Math.round(sec / 60);
  return m >= 60 ? `${Math.floor(m / 60)}시간${m % 60 ? ' ' + (m % 60) + '분' : ''}` : `${m}분`;
};
const fmtEta = (s) => (s == null ? '남은 시간 계산 중' : s < 60 ? '1분 안에 끝나요' : `남은 시간 약 ${Math.ceil(s / 60)}분`);
async function api(path, opts = {}) {
  const isForm = opts.body instanceof FormData;
  const r = await fetch(path, {
    method: opts.method || (opts.body ? 'POST' : 'GET'),
    headers: opts.body && !isForm ? { 'Content-Type': 'application/json' } : {},
    body: opts.body && !isForm ? JSON.stringify(opts.body) : opts.body,
  });
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new Error((data && data.detail) || `요청 실패 (${r.status})`);
  return data;
}
let toastT;
function toast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.classList.add('show');
  clearTimeout(toastT);
  toastT = setTimeout(() => t.classList.remove('show'), 3500);
}
const fail = (e) => toast(e.message || String(e));

const I = {
  trash: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/></svg>',
  wave: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M4 10v4M8 7v10M12 4v16M16 8v8M20 11v2"/></svg>',
  home: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/></svg>',
  chat: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/></svg>',
  mic: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>',
  speaker: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11 5L6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/></svg>',
  folder: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>',
  gear: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/></svg>',
  chip: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><rect x="5" y="5" width="14" height="14" rx="2"/><path d="M9 1v4M15 1v4M9 19v4M15 19v4M1 9h4M1 15h4M19 9h4M19 15h4"/></svg>',
  upload: '<svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/></svg>',
  box: '<svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 16V8l-9-5-9 5v8l9 5z"/><path d="M3.3 7.5L12 12l8.7-4.5M12 12v9"/></svg>',
  plus: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>',
  play: '<svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 4l13 8-13 8z"/></svg>',
  pause: '<svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><rect x="6" y="5" width="4" height="14"/><rect x="14" y="5" width="4" height="14"/></svg>',
  check: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#2F7D4F" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12l5 5L20 7"/></svg>',
  checkW: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12l5 5L20 7"/></svg>',
  warn: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#B45309" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18v.01"/></svg>',
  shield: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#B45309" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z"/></svg>',
  info: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8v.01"/></svg>',
  file: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#5B6472" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8z"/><path d="M14 3v5h5"/></svg>',
  miniWave: (c) => `<svg width="72" height="24" viewBox="0 0 72 24" fill="none" stroke="${c}" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M2 10v4M7 6v12M12 9v6M17 3v18M22 8v8M27 5v14M32 10v4M37 7v10M42 2v20M47 9v6M52 6v12M57 10v4M62 8v8M67 11v2"/></svg>`,
};

const FLAG = { noise: '잡음 많음', short: '너무 짧음', long: '너무 김', clip: '소리 깨짐', check: '받아쓰기 확인', empty: '빈 소리' };
const CUSTOM = '__custom__';

// ------------------------------------------------------------------ state
const S = {
  view: 'tts', step: 1,
  engines: [], datasets: [], models: [], gpu: null, settings: null,
  model: null, picked: new Set(), showUpload: false, uploading: false,
  custom: { model: null, report: [], uploading: false }, use: 'finetune',
  clips: {}, filter: 'all', clipLimit: 120,
  mode: null, epochs: 8, adv: false, trainName: '', showLog: false,
  trainJob: null, prepJobs: {},
  active: null, text: '안녕하세요. 제 목소리로 만든 첫 번째 문장이에요.', speed: 1.0, result: null, generating: false,
  playing: null, cache: {}, showReport: false, hover: null,
  cont: null, evalJobs: {}, confirm: null,   // cont: model id we continue training from
  clean: { vocals: false, dereverb: false },   // recording cleanup before preparing (needs GPT-SoVITS)
  setup: null, setupFound: null, setupAsk: false, setupPath: '',   // first-run checks (/api/setup)
  opts: loadOpts(),                          // engine id -> {setting key: value} changed under 고급 설정
};
function loadOpts() { try { return JSON.parse(localStorage.getItem('trainOpts') || '{}') || {}; } catch (e) { return {}; } }
const saveOpts = () => { try { localStorage.setItem('trainOpts', JSON.stringify(S.opts)); } catch (e) { /* private mode */ } };
const engOpts = (id) => (S.opts[id] = S.opts[id] || {});
const player = new Audio();
player.onended = () => { S.playing = null; render(); };

const engineById = (id) => S.engines.find((e) => e.id === id);
const effEngineId = () => (S.model === CUSTOM ? (S.custom.model && S.custom.model.arch) || '' : S.model);
const pickedDs = () => S.datasets.filter((d) => S.picked.has(d.id));
const dsLen = (d) => (d.status === 'prepared' ? d.used_sec : d.raw_sec);

// ------------------------------------------------------------------ data
async function loadAll() {
  const [engines, datasets, models, settings] = await Promise.all([
    api('/api/engines'), api('/api/datasets'), api('/api/models'), api('/api/settings'),
  ]);
  Object.assign(S, { engines, datasets, models, settings });
  S.setup = await api('/api/setup').catch(() => S.setup);
  // first run with nothing usable yet: start on the page that says what to set up
  if (!S.booted && S.setup && S.setup.checks.some((c) => c.state === 'todo') && !models.length) S.view = 'home';
  S.booted = true;
  if (!S.model) {
    const ready = engines.find((e) => e.ready && e.id !== 'demo');
    S.model = (ready || engineById('demo') || engines[0]).id;
  }
  for (const d of datasets) if (d.status === 'preparing' && d.prepare_job) S.prepJobs[d.id] = { id: d.prepare_job };
  // a training still running (the window was reloaded): show its progress again
  const running = models.find((m) => m.status === 'training' && m.job_id);
  if (running && !S.trainJob) {
    const job = await api(`/api/jobs/${running.job_id}`).catch(() => null);
    if (job && ['queued', 'running', 'paused'].includes(job.status)) Object.assign(S, { trainJob: job, step: 3, model: running.engine });
  }
}
async function refreshDatasets() { S.datasets = await api('/api/datasets'); }
async function refreshModels() { S.models = await api('/api/models'); }
async function loadClips(dsId) { S.clips[dsId] = await api(`/api/datasets/${dsId}/clips`); }

async function pollJobs() {
  let changed = false;
  for (const [dsId, j] of Object.entries(S.prepJobs)) {
    const job = await api(`/api/jobs/${j.id}`).catch(() => null);
    if (!job) { delete S.prepJobs[dsId]; changed = true; continue; }
    S.prepJobs[dsId] = job;
    changed = true;
    if (['done', 'failed', 'canceled'].includes(job.status)) {
      delete S.prepJobs[dsId];
      await refreshDatasets();
      if (job.status === 'done') { await loadClips(dsId); toast('정리가 끝났어요. 노란색 표시만 확인해 주세요.'); }
      else toast(job.error || '정리하지 못했어요');
    }
  }
  if (S.trainJob && ['queued', 'running', 'paused'].includes(S.trainJob.status)) {
    const job = await api(`/api/jobs/${S.trainJob.id}`).catch(() => null);
    if (job) {
      S.trainJob = job;
      changed = true;
      if (['done', 'failed', 'canceled'].includes(job.status)) {
        await refreshModels();
        // the server writes the report and starts the checkpoint check just after the job ends
        setTimeout(async () => { await refreshModels().catch(() => {}); render(); }, 1500);
      }
    }
  }
  if (S.setup && S.setup.job) {
    const was = S.setup.job;
    S.setup = await api('/api/setup').catch(() => S.setup);
    changed = true;
    if (!S.setup.job) {
      const job = await api(`/api/jobs/${was.id}`).catch(() => null);
      await loadAll();
      if (job && job.status === 'done') toast('GPT-SoVITS를 설치했어요. 이제 학습할 수 있어요.');
      else if (job && job.status === 'failed') toast(job.error || '설치하지 못했어요');
    }
  }
  for (const m of S.models) {
    if (!m.eval_job) continue;
    const job = await api(`/api/jobs/${m.eval_job}`).catch(() => null);
    if (!job) continue;
    S.evalJobs[m.id] = job;
    changed = true;
    if (['done', 'failed', 'canceled'].includes(job.status)) await refreshModels();
  }
  if (changed) render();
}
async function pollGpu() {
  try { S.gpu = (await api('/api/system')).gpu; } catch (e) { S.gpu = null; }
  const box = document.getElementById('gpu');
  if (box) box.innerHTML = gpuBox();
}

// ------------------------------------------------------------------ actions
const A = {
  view: (v) => { S.view = v; render(); },
  step: (n) => { S.step = Number(n); if (S.step === 2) ensureClips(); render(); },
  pickModel: (id) => { S.model = id; S.cont = null; render(); },
  clearCont: () => { S.cont = null; render(); },
  findGsv: async () => {
    S.setupFound = 'busy'; render();
    try { S.setupFound = (await api('/api/setup/find')).found; } catch (e) { S.setupFound = null; fail(e); }
    render();
  },
  useGsv: async (path) => {
    path = path || S.setupPath;
    if (!path.trim()) return toast('api_v2.py가 들어 있는 폴더 경로를 입력해 주세요.');
    try {
      const r = await api('/api/setup/gsv', { body: { path } });
      Object.assign(S, { settings: r.settings, engines: r.engines, setupFound: null, setupPath: '' });
      S.setup = await api('/api/setup');
      if (!S.trainJob && engineById('gpt_sovits').ready) S.model = 'gpt_sovits';
      toast('GPT-SoVITS를 연결했어요.'); render();
    } catch (e) { fail(e); }
  },
  askDownload: (v) => { S.setupAsk = v !== 'no'; render(); },
  startDownload: async () => {
    try {
      const job = await api('/api/setup/gsv/download', { method: 'POST', body: {} });
      S.setupAsk = false; S.setup = { ...S.setup, job }; render();
    } catch (e) { S.setupAsk = false; render(); fail(e); }
  },
  cancelSetup: async () => {
    try { await api(`/api/jobs/${S.setup.job.id}/cancel`, { method: 'POST' }); S.setup = await api('/api/setup'); render(); toast('멈췄어요. 받은 부분은 남겨 둬서 다음에 이어서 받아요.'); } catch (e) { fail(e); }
  },
  cont: (arg) => {
    const [mid, n] = arg.split('|');
    const m = S.models.find((x) => x.id === mid);
    if (!m) return;
    const known = new Set(S.datasets.map((d) => d.id));
    Object.assign(S, { view: 'tts', step: 3, model: m.engine, cont: mid, mode: 'train', adv: true, trainJob: null,
      epochs: Number(n) || S.epochs, picked: new Set((m.datasets || []).filter((d) => known.has(d))),
      trainName: `${m.name} + ${Number(n) || S.epochs}회` });
    render();
  },
  prefer: async (arg) => {
    const [mid, name] = arg.split('|');
    try {
      await api(`/api/models/${mid}`, { method: 'PATCH', body: { preferred: name } });
      await refreshModels(); S.cache = {};
      toast(name ? `이제 ‘${name}’ 결과로 말해요.` : '이제 마지막 결과로 말해요.');
      render();
    } catch (e) { fail(e); }
  },
  reEval: async (mid) => {
    try { await api(`/api/models/${mid}/evaluate`, { method: 'POST' }); await refreshModels(); render(); } catch (e) { fail(e); }
  },
  playEval: (arg) => { const [mid, file] = arg.split('|'); play(`/api/models/${mid}/eval/${file}`, 'ev:' + arg); },
  toggleDs: (id) => { S.picked.has(id) ? S.picked.delete(id) : S.picked.add(id); render(); },
  toggleClean: (k) => { S.clean[k] = !S.clean[k]; render(); },
  askReprep: (id) => { S.confirm = { id, what: 'reprep' }; S.clean.vocals = true; render(); },
  doReprep: async (id) => {
    try {
      S.prepJobs[id] = await api(`/api/datasets/${id}/prepare`, { body: { clean: cleanSteps() } });
      S.confirm = null; await refreshDatasets(); render();
    } catch (e) { fail(e); }
  },
  toggleUpload: () => { S.showUpload = !S.showUpload; render(); },
  pickArch: async (arch) => {
    try { S.custom.model = await api(`/api/models/${S.custom.model.id}`, { method: 'PATCH', body: { arch } }); render(); } catch (e) { fail(e); }
  },
  use: (u) => { S.use = u; render(); },
  clearCustom: () => { S.custom = { model: null, report: [], uploading: false }; render(); },
  next1: async () => {
    const block = step1Block();
    if (block) return toast(block);
    if (S.model === CUSTOM && S.use === 'direct' && !S.picked.size) return startClone();
    S.step = 2; ensureClips(); render();
  },
  prepare: async () => {
    for (const d of pickedDs()) {
      if (d.status !== 'raw' || S.prepJobs[d.id]) continue;
      try { S.prepJobs[d.id] = await api(`/api/datasets/${d.id}/prepare`, { body: { clean: cleanSteps() } }); } catch (e) { fail(e); }
    }
    await refreshDatasets();
    render();
  },
  filter: (f) => { S.filter = f; render(); },
  more: () => { S.clipLimit += 200; render(); },
  playClip: (key) => { const [ds, cid] = key.split('|'); play(`/api/datasets/${ds}/clips/${cid}/audio`, key); },
  toggleAdv: () => { S.adv = !S.adv; render(); },
  preset: (n) => { S.epochs = Number(n); render(); },
  resetOpts: () => { S.opts[effEngineId()] = {}; S.epochs = 8; saveOpts(); render(); },
  mode: (m) => { S.mode = m; render(); },
  start: () => (S.mode === 'clone' ? startClone() : startTrain()),
  jobAct: async (act) => {
    try { S.trainJob = await api(`/api/jobs/${S.trainJob.id}/${act}`, { method: 'POST' }); render(); } catch (e) { fail(e); }
  },
  resetTrain: () => { S.trainJob = null; render(); },
  toggleLog: () => { S.showLog = !S.showLog; render(); },
  toggleReport: () => { S.showReport = !S.showReport; render(); },
  toggleEvalTable: () => { S.showEvalTable = !S.showEvalTable; render(); },
  report: (mid) => { S.active = mid; S.result = null; S.view = 'tts'; S.step = 4; S.showReport = true; render(); },
  playCk: (name) => speakAndPlay(name, '안녕하세요. 학습 중간에 저장된 목소리예요.', 'ck:' + name),
  toTry: (mid) => { S.active = mid; S.result = null; S.view = 'tts'; S.step = 4; render(); },
  speed: (v) => { S.speed = Number(v); render(); },
  generate: async () => {
    S.generating = true; render();
    try {
      S.result = await api(`/api/models/${S.active}/speak`, { body: { text: S.text, speed: S.speed } });
      play(S.result.url, 'result');
    } catch (e) { fail(e); }
    S.generating = false; render();
  },
  playResult: () => play(S.result.url, 'result'),
  compare: (name) => speakAndPlay(name, S.text, 'cmp:' + name),
  watch: async (mid) => {
    const m = S.models.find((x) => x.id === mid);
    try {
      S.trainJob = await api(`/api/jobs/${m.job_id}`);
      Object.assign(S, { view: 'tts', step: 3, model: m.engine });
      render();
    } catch (e) { fail(e); }
  },
  askRename: (mid) => { S.confirm = { id: mid, what: 'rename' }; render(); setTimeout(() => { const el = document.getElementById('rename-' + mid); if (el) { el.focus(); el.select(); } }); },
  doRename: async (mid) => {
    const el = document.getElementById('rename-' + mid);
    const name = el && el.value.trim();
    if (!name) return toast('이름을 입력해 주세요');
    try { await api(`/api/models/${mid}`, { method: 'PATCH', body: { name } }); S.confirm = null; await refreshModels(); render(); } catch (e) { fail(e); }
  },
  askDelete: (mid) => { S.confirm = { id: mid, what: 'del' }; render(); },
  askTidy: (mid) => { S.confirm = { id: mid, what: 'tidy' }; render(); },
  cancelConfirm: () => { S.confirm = null; render(); },
  askDeleteDs: (id) => { S.confirm = { id, what: 'ds' }; render(); },
  doDeleteDs: async (id) => {
    try {
      const r = await api(`/api/datasets/${id}`, { method: 'DELETE' });
      S.picked.delete(id); delete S.clips[id];
      S.confirm = null; await Promise.all([refreshDatasets(), refreshModels()]);
      toast((r.freed_mb >= 1 ? `지웠어요. ${fmtMB(r.freed_mb)}를 비웠어요.` : '지웠어요.') + (r.models_kept ? ` 이 데이터로 만든 모델 ${r.models_kept}개는 그대로 쓸 수 있어요.` : ''));
      render();
    } catch (e) { S.confirm = null; render(); fail(e); }
  },
  doDelete: async (mid) => {
    try {
      const r = await api(`/api/models/${mid}`, { method: 'DELETE' });
      if (S.active === mid) S.active = null;
      S.confirm = null; await refreshModels(); toast(r.freed_mb >= 1 ? `지웠어요. ${fmtMB(r.freed_mb)}를 비웠어요.` : '지웠어요.'); render();
    } catch (e) { S.confirm = null; render(); fail(e); }
  },
  doTidy: async (mid) => {
    try {
      const r = await api(`/api/models/${mid}/tidy`, { method: 'POST' });
      S.confirm = null; await refreshModels(); toast(r.freed_mb >= 1 ? `정리했어요. ${fmtMB(r.freed_mb)}를 비웠어요.` : '정리했어요.'); render();
    } catch (e) { S.confirm = null; render(); fail(e); }
  },
  exportModel: async (mid) => {
    toast('내보낼 파일을 묶는 중이에요…');
    try {
      const r = await api(`/api/models/${mid}/export`, { body: {} });
      toast(`내보냈어요 (${fmtMB(r.size_mb)}). 폴더를 열었어요: ${r.path}`);
    } catch (e) { fail(e); }
  },
  retry: (mid) => {
    const m = S.models.find((x) => x.id === mid);
    if (!m) return;
    const st = (m.report || {}).settings || {};
    const known = new Set(S.datasets.map((d) => d.id));
    Object.assign(S, { view: 'tts', step: 3, model: m.engine, mode: 'train', trainJob: null, adv: true,
      cont: (m.continued_from && S.models.some((x) => x.id === m.continued_from.id)) ? m.continued_from.id : null,
      epochs: (m.options || {}).epochs || st.epochs_sovits || st.epochs || S.epochs, trainName: m.name,
      picked: new Set((m.datasets || []).filter((d) => known.has(d))) });
    if (m.options) { const { epochs, ...rest } = m.options; S.opts[m.engine] = rest; saveOpts(); }   // same 고급 설정 as before
    render();
  },
  resume: async (mid) => {
    try {
      const r = await api(`/api/models/${mid}/resume`, { method: 'POST' });
      await refreshModels();
      Object.assign(S, { view: 'tts', step: 3, model: r.model.engine, trainJob: r.job });
      toast('마지막으로 저장한 지점부터 이어서 학습해요.'); render();
    } catch (e) { fail(e); }
  },
  reveal: async () => { try { const r = await api(`/api/models/${S.active}/reveal`, { method: 'POST' }); toast('폴더를 열었어요: ' + r.path); } catch (e) { fail(e); } },
  saveSettings: async () => {
    const v = (id) => document.getElementById(id).value.trim();
    try {
      S.settings = await api('/api/settings', { method: 'PUT', body: {
        whisper_model: v('set-whisper'), language: v('set-lang'),
        engines: { gpt_sovits: { path: v('set-sovits'), python: v('set-sovits-py') } },
      } });
      S.engines = await api('/api/engines');
      toast('저장했어요');
      render();
    } catch (e) { fail(e); }
  },
};

function play(url, key) {
  if (S.playing === key) { player.pause(); S.playing = null; render(); return; }
  player.src = url;
  player.play().catch(fail);
  S.playing = key;
  render();
}
async function speakAndPlay(checkpoint, text, key) {
  const cacheKey = `${S.active || S.trainJob?.meta?.model_id}|${checkpoint}|${text}|${S.speed}`;
  try {
    if (!S.cache[cacheKey]) {
      const mid = S.step === 3 ? S.trainJob.meta.model_id : S.active;
      S.playing = key + ':loading'; render();
      S.cache[cacheKey] = (await api(`/api/models/${mid}/speak`, { body: { text, speed: S.speed, checkpoint } })).url;
    }
    play(S.cache[cacheKey], key);
  } catch (e) { S.playing = null; fail(e); render(); }
}
function ensureClips() {
  for (const d of pickedDs()) if (d.status === 'prepared' && !S.clips[d.id]) loadClips(d.id).then(render).catch(fail);
}
function datasetsLabel() {
  const names = pickedDs().map((d) => d.name);
  return names.length ? names[0] + (names.length > 1 ? ` 외 ${names.length - 1}개` : '') : '';
}
async function startClone() {
  try {
    const engine = effEngineId();
    const r = await api('/api/train', { body: {
      name: S.trainName || `${datasetsLabel() || '내 목소리'} (빠른 복제)`, engine, mode: 'clone',
      dataset_ids: [...S.picked], base_model_id: S.model === CUSTOM ? S.custom.model.id : null,
    } });
    await refreshModels();
    A.toTry(r.model.id);
    toast('준비됐어요. 문장을 입력해서 들어 보세요.');
  } catch (e) { fail(e); }
}
async function startTrain() {
  try {
    const r = await api('/api/train', { body: {
      name: S.trainName || `${datasetsLabel()} 목소리`, engine: effEngineId(), mode: 'train', epochs: S.epochs,
      options: { ...engOpts(effEngineId()), epochs: S.epochs },
      dataset_ids: [...S.picked], base_model_id: S.cont || (S.model === CUSTOM ? S.custom.model.id : null),
    } });
    S.trainJob = r.job; S.cont = null;
    render();
  } catch (e) { fail(e); }
}

async function uploadAudio(files) {
  if (!files.length) return;
  S.uploading = true; render();
  try {
    const nameEl = document.getElementById('new-ds-name');
    const name = (nameEl && nameEl.value.trim()) || files[0].name.replace(/\.[^.]+$/, '');
    const ds = await api('/api/datasets', { body: { name } });
    const fd = new FormData();
    for (const f of files) fd.append('files', f);
    const r = await api(`/api/datasets/${ds.id}/files`, { body: fd });
    if (r.skipped.length) toast(`소리 파일이 아니라서 뺐어요: ${r.skipped.join(', ')}`);
    await refreshDatasets();
    if (r.dataset.files.length) { S.picked.add(ds.id); S.showUpload = false; }
  } catch (e) { fail(e); }
  S.uploading = false; render();
}
async function uploadWeights(files) {
  if (!files.length) return;
  S.custom.uploading = true; render();
  try {
    const fd = new FormData();
    for (const f of files) fd.append('files', f);
    const r = await api('/api/weights/import', { body: fd });
    S.custom.model = r.model;
    S.custom.report = r.report;
    if (!r.model) toast('불러올 수 있는 가중치 파일이 없었어요');
  } catch (e) { fail(e); }
  S.custom.uploading = false; render();
}

// ------------------------------------------------------------------ views
function gpuBox() {
  const g = S.gpu;
  if (!g) return `<div style="display:flex;gap:8px;align-items:center">${I.chip}<b>그래픽카드</b></div><div class="small">찾지 못했어요 · CPU로 동작해요</div>`;
  const pct = Math.round((g.used_gb / g.total_gb) * 100);
  const busy = S.trainJob && S.trainJob.status === 'running';
  return `<div style="display:flex;gap:8px;align-items:center">${I.chip}<b>그래픽카드</b><span style="margin-left:auto;color:${busy ? 'var(--accent)' : 'var(--ok)'}">${busy ? '학습 중' : '사용 가능'}</span></div>
    <div class="small">${esc(g.name.replace('NVIDIA GeForce ', ''))} · ${g.total_gb}GB</div>
    <div class="bar"><i style="width:${pct}%"></i></div>
    <div class="small" style="font-size:11px">메모리 ${g.used_gb} / ${g.total_gb}GB 사용 중</div>`;
}

function sidebar() {
  const nav = (v, icon, label, sub) => `<button class="nav ${S.view === v ? 'on' : ''}" data-act="view" data-arg="${v}" ${S.view === v ? 'aria-current="page"' : ''}>${icon}<span>${label}${sub ? `<small>${sub}</small>` : ''}</span></button>`;
  return `<nav class="side" aria-label="메뉴">
    <div class="brand"><span class="mark">${I.wave}</span>학습 스튜디오</div>
    ${nav('home', I.home, '홈')}
    <div class="nav-label">모델 만들기</div>
    ${nav('llm', I.chat, 'LLM', '대화 모델')}
    ${nav('stt', I.mic, 'STT', '음성 인식')}
    ${nav('tts', I.speaker, 'TTS', '음성 합성')}
    <div class="sep"></div>
    ${nav('models', I.folder, '내 모델')}
    ${nav('settings', I.gear, '설정')}
    <div class="grow"></div>
    <div class="gpu" id="gpu">${gpuBox()}</div>
  </nav>`;
}

function stepper() {
  const L = [['고르기', '모델과 녹음 데이터'], ['다듬기', '문장 자르고 받아쓰기'], ['학습', '내 목소리 익히기'], ['써보기', '듣고 내보내기']];
  return `<div class="steps" role="tablist" aria-label="학습 단계">${L.map(([l, d], i) => {
    const n = i + 1, on = S.step === n, done = n < S.step;
    return `<button class="step ${on ? 'on' : ''} ${done ? 'done' : ''}" role="tab" aria-selected="${on}" data-act="step" data-arg="${n}">
      <span class="dot">${done ? I.checkW : n}</span><span><b>${l}</b><small>${d}</small></span></button>`;
  }).join('')}</div>`;
}

function engineFit(e) {
  if (!e.ready) return ['off', e.note];
  if (e.fits_gpu === false) return ['warn', `메모리가 빠듯해요 (${e.vram_gb}GB 권장)`];
  if (e.can_train) return ['ok', '이 PC에서 학습 가능'];
  if (e.can_clone) return ['ok', e.note];
  return ['off', e.note];
}

function step1Block() {
  if (S.model === CUSTOM) {
    if (!S.custom.model) return '가중치 파일을 넣어 주세요';
    if (!S.custom.model.arch) return '이 파일이 어떤 모델인지 골라 주세요';
  }
  const e = engineById(effEngineId());
  if (!e) return '모델을 골라 주세요';
  if (!e.ready) return `${e.name}: ${e.note}`;
  if (!(S.model === CUSTOM && S.use === 'direct') && !S.picked.size) return '데이터를 하나 이상 골라 주세요';
  return '';
}

function step1() {
  const soon = S.engines.filter((e) => e.planned);
  const cards = S.engines.filter((e) => !e.planned).map((e) => {
    const [cls, txt] = engineFit(e);
    const on = S.model === e.id;
    return `<button class="pick ${on ? 'on' : ''}" role="radio" aria-checked="${on}" data-act="pickModel" data-arg="${e.id}">
      <span class="title"><span class="radio"></span>${esc(e.name)}${e.id === 'gpt_sovits' ? '<span class="badge">추천</span>' : ''}</span>
      <span class="desc">${esc(e.desc)}</span>
      <span class="tags">${e.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</span>
      <span class="fit ${cls}">${esc(txt)}</span></button>`;
  }).join('');
  const cm = S.custom.model;
  const customOn = S.model === CUSTOM;
  const customCard = `<button class="pick ${customOn ? 'on' : ''}" role="radio" aria-checked="${customOn}" data-act="pickModel" data-arg="${CUSTOM}">
    <span class="title"><span class="radio"></span>내 가중치 파일</span>
    <span class="desc">다른 곳에서 학습했거나 받은 모델 파일을 불러와서 이어서 학습하거나 바로 써요.</span>
    <span class="tags"><span class="tag">직접 불러오기</span><span class="tag">이어서 학습</span></span>
    <span class="fit ${cm ? 'ok' : 'off'}">${cm ? '불러옴 · ' + esc((engineById(cm.arch) || {}).name || '종류 선택 필요') : '파일을 넣어 주세요'}</span></button>`;

  let customPanel = '';
  if (customOn) {
    const rep = S.custom.report.map((r) => `<div class="listrow" style="background:#fff">${I.file}
        <span style="flex:1;min-width:0;display:flex;flex-direction:column"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(r.file)}</span>
        <span class="small">${r.ok ? (r.kind === 'config' ? '설정 파일' : `${r.size_mb}MB · 가중치 ${r.tensors}개 · ${r.params_m}M`) : esc(r.message)}</span></span>
        <span class="pill ${r.ok ? 'ok' : 'warn'}">${r.ok ? (r.kind === 'config' ? '읽음' : r.detected_label ? '자동 감지: ' + esc(r.detected_label) : '종류 모름') : '열지 않음'}</span></div>`).join('');
    const archs = S.engines.filter((e) => e.id !== 'demo').map((e) => {
      const on = cm && cm.arch === e.id;
      return `<button class="chip ${on ? 'on' : ''}" role="radio" aria-checked="${on}" data-act="pickArch" data-arg="${e.id}">${esc(e.name)}</button>`;
    }).join('');
    const uses = [['finetune', '내 데이터로 이어서 학습'], ['direct', '학습 없이 바로 써보기']].map(([id, l]) =>
      `<button class="chip ${S.use === id ? 'on' : ''}" role="radio" aria-checked="${S.use === id}" data-act="use" data-arg="${id}">${l}</button>`).join('');
    customPanel = `<div class="panel"><h3>가중치 파일 불러오기</h3>
      ${cm ? `<div style="display:flex;flex-direction:column;gap:8px">${rep}<div style="display:flex;justify-content:flex-end"><button class="btn ghost sm danger" data-act="clearCustom">다른 파일로 바꾸기</button></div></div>`
        : `<div class="drop inline" data-drop="weights"><span style="color:var(--accent)">${I.box}</span>
          <span style="flex:1 1 220px;display:flex;flex-direction:column;gap:2px"><b>${S.custom.uploading ? '파일을 확인하는 중…' : '모델 파일을 끌어다 놓으세요'}</b>
          <span class="small">.safetensors, .pth, .ckpt · 설정 파일(.json, .yaml)이 있으면 같이 넣어 주세요</span></span>
          <label class="btn">파일 선택<input type="file" multiple hidden accept=".safetensors,.pth,.ckpt,.pt,.bin,.json,.yaml,.yml" data-change="weightsFile"></label></div>
          ${rep ? `<div style="display:flex;flex-direction:column;gap:8px">${rep}</div>` : ''}`}
      ${cm ? `<div role="radiogroup" aria-label="모델 구조" style="display:flex;flex-direction:column;gap:6px"><span class="small">이 파일은 어떤 모델인가요?${cm.arch ? '' : ' <b style="color:var(--warn-ink)">자동으로 알아내지 못했어요. 골라 주세요.</b>'}</span><div class="chips">${archs}</div></div>
      <div role="radiogroup" aria-label="불러온 뒤 할 일" style="display:flex;flex-direction:column;gap:6px"><span class="small">불러와서 무엇을 할까요?</span><div class="chips">${uses}</div></div>` : ''}
      <div class="check" style="font-size:12px;color:var(--muted)">${I.shield}<span>.pth, .ckpt 파일 안에는 실행되는 코드가 숨어 있을 수 있어요. 이 앱은 숫자(가중치)만 꺼내는 안전한 방식으로만 열고, 그렇게 열리지 않는 파일은 거절해요. 가능하면 .safetensors 파일을 쓰세요.</span></div>
    </div>`;
  }

  const dsRows = S.datasets.length ? S.datasets.map((d) => {
    const on = S.picked.has(d.id);
    const st = d.status === 'prepared' ? ['ok', `정리 완료 · ${d.clip_count}문장`] : d.status === 'preparing' ? ['run', '정리 중'] : ['', '정리 필요'];
    if (S.confirm && S.confirm.id === d.id) {
      const used = d.used_by || [];
      return `<div class="ds confirm" role="group" aria-label="${esc(d.name)} 지우기 확인"><span class="meta"><b>‘${esc(d.name)}’를 지울까요?</b>
        <span class="small">녹음 파일과 정리한 문장${d.size_mb ? `(${fmtMB(d.size_mb)})` : ''}이 모두 지워지고 되돌릴 수 없어요.
        ${used.length ? `이 데이터로 만든 모델 ${used.length}개(${esc(used.slice(0, 3).join(', '))}${used.length > 3 ? ' 등' : ''})는 그대로 쓸 수 있지만, 이 데이터로 다시 학습하거나 이어서 학습할 수는 없어요.` : ''}</span></span>
        <button class="btn sm danger" data-act="doDeleteDs" data-arg="${d.id}">지우기</button><button class="btn ghost sm" data-act="cancelConfirm">취소</button></div>`;
    }
    return `<label class="ds ${on ? 'on' : ''}"><input type="checkbox" ${on ? 'checked' : ''} data-change="toggleDs" data-arg="${d.id}">
      <span class="meta"><b>${esc(d.name)}</b><span class="small">파일 ${d.files.length}개 · ${new Date(d.created * 1000).toLocaleDateString('ko-KR')} 만듦${d.size_mb ? ' · ' + fmtMB(d.size_mb) : ''}${(d.used_by || []).length ? ` · 모델 ${d.used_by.length}개에 씀` : ''}</span></span>
      <span class="pill ${st[0]}">${st[1]}</span><span class="len">${fmtLen(dsLen(d))}</span>
      ${d.status !== 'preparing' ? `<button class="iconbtn" data-act="askDeleteDs" data-arg="${d.id}" aria-label="${esc(d.name)} 지우기" title="이 데이터 지우기">${I.trash}</button>` : ''}</label>`;
  }).join('') : '<div class="empty">아직 올린 데이터가 없어요. 오른쪽 위 "새 데이터 올리기"로 녹음 파일을 넣어 주세요.</div>';

  const upload = S.showUpload ? `<div class="drop" data-drop="audio">
      <span style="color:var(--accent)">${I.upload}</span>
      <b>${S.uploading ? '올리는 중…' : '녹음 파일을 여기에 끌어다 놓으세요'}</b>
      <span class="small">WAV, MP3, M4A, FLAC · 긴 파일도 문장 단위로 자동으로 잘라 드려요</span>
      <div style="display:flex;gap:8px;flex-wrap:wrap;justify-content:center;align-items:center;margin-top:6px">
        <input id="new-ds-name" class="field" style="width:220px;height:44px" placeholder="데이터 이름 (예: 내 낭독 녹음)" aria-label="데이터 이름">
        <label class="btn">파일 선택<input type="file" multiple hidden accept="audio/*,.wav,.mp3,.m4a,.flac,.ogg" data-change="audioFile"></label>
      </div></div>` : '';

  // summary
  const e = engineById(effEngineId());
  const sel = pickedDs();
  const total = sel.reduce((a, d) => a + dsLen(d), 0);
  const rec = (e ? e.rec_min : 10) * 60;
  const enough = total >= rec;
  const direct = S.model === CUSTOM && S.use === 'direct';
  const checks = [];
  if (sel.some((d) => d.status === 'raw')) checks.push([true, '정리 전 데이터는 다음 단계에서 자동으로 자르고 받아써요']);
  if (sel.some((d) => d.status === 'prepared')) checks.push([true, '정리된 데이터는 확인한 문장만 학습에 써요']);
  if (S.model === CUSTOM && cm) checks.push([!!cm.arch, cm.arch ? `가중치 파일을 확인했어요 · ${engineById(cm.arch)?.name}` : '가중치 파일의 모델 종류를 골라 주세요']);
  if (e && e.fits_gpu === false) checks.push([false, `${e.name}은(는) 이 PC 메모리로는 빠듯해요. 느리거나 멈출 수 있어요.`]);
  if (e && !e.ready) checks.push([false, `${e.name}: ${e.note}`]);
  if (direct) checks.push([true, '바로 써보기는 데이터 없이도 할 수 있어요 (데이터가 있으면 목소리 참고용으로 써요)']);
  else if (!sel.length) checks.push([false, '아직 고른 데이터가 없어요']);
  const block = step1Block();

  return `<div class="row"><div class="col-main">
    <section class="card"><div><h2>어떤 모델로 학습할까요?</h2><p class="sub">모델마다 잘하는 게 달라요. 처음이라면 추천 모델 그대로 시작하면 돼요.</p></div>
      <div class="grid-cards" role="radiogroup" aria-label="기반 모델">${cards}${customCard}</div>${customPanel}
      ${soon.length ? `<details class="soon"><summary>곧 추가될 모델 ${soon.length}개</summary><div class="soonlist">${soon.map((e) => `<div><b>${esc(e.name)}</b><span class="small">${esc(e.desc)}</span></div>`).join('')}</div></details>` : ''}</section>
    <section class="card"><div class="head-row"><div><h2>어떤 데이터로 학습할까요?</h2><p class="sub">전에 올린 데이터를 다시 쓸 수 있어요. 여러 개를 함께 골라도 돼요.</p></div>
      <button class="btn" data-act="toggleUpload" aria-expanded="${S.showUpload}">${I.plus}새 데이터 올리기</button></div>
      ${upload}<div style="display:flex;flex-direction:column;gap:8px">${dsRows}</div></section>
  </div>
  <aside class="col-side">
    <section class="card tight"><h2>선택 요약</h2>
      <div><div class="small">모델</div><b style="font-size:16px">${S.model === CUSTOM ? '내 가중치' + (cm && cm.arch ? ` (${esc(engineById(cm.arch)?.name)})` : '') : esc(e ? e.name : '-')}</b></div>
      <div style="display:flex;flex-direction:column;gap:6px"><span class="small">데이터 ${sel.length}개</span>
        <div class="big-num"><b>${fmtLen(total)}</b><span class="small">/ 이 모델 권장 ${fmtLen(rec)} 이상</span></div>
        <div class="bar mid ${enough ? 'full' : 'low'}"><i style="width:${Math.min(100, Math.round((total / rec) * 100))}%"></i></div></div>
      <p class="sub" style="margin:0">${!sel.length ? (direct ? '데이터 없이 바로 써볼 수 있어요.' : '학습할 데이터를 골라 주세요.') : enough ? '충분해요. 고품질 학습을 할 수 있어요.' : `조금 부족해요. ${fmtLen(rec - total)} 정도 더 있으면 좋아요. 빠른 복제는 지금도 가능해요.`}</p></section>
    <section class="card tight"><h2>자동 점검</h2><div class="checks">${checks.map(([ok, t]) => `<div class="check">${ok ? I.check : I.warn}<span>${esc(t)}</span></div>`).join('')}</div></section>
  </aside></div>
  <div class="actions"><div class="right">${block ? `<span class="hint-warn">${esc(block)}</span>` : ''}
    <button class="btn primary" data-act="next1" ${block ? 'disabled' : ''}>${direct && !S.picked.size ? '바로 써보기' : '이걸로 정리 시작하기'}</button></div></div>`;
}

// recording cleanup (before cutting): uses the separation models that come with GPT-SoVITS
const cleanSteps = () => ['vocals', 'dereverb'].filter((k) => S.clean[k]);
function cleanBox() {
  const g = engineById('gpt_sovits');
  const ok = g && g.ready;
  const opt = (k, title, desc) => `<label class="cleanopt ${S.clean[k] && ok ? 'on' : ''}"><input type="checkbox" ${S.clean[k] && ok ? 'checked' : ''} ${ok ? '' : 'disabled'} data-act="toggleClean" data-arg="${k}">
    <span><b>${title}</b><span class="small">${desc}</span></span></label>`;
  return `<div class="cleanbox"><h3>녹음 다듬기 <span class="small">(선택)</span></h3>
    <div class="cleanopts">${opt('vocals', '목소리만 남기기', '배경음악, TV 소리, 웅성거림을 빼요. 방송이나 영상에서 가져온 녹음이라면 켜 주세요.')}
      ${opt('dereverb', '울림 줄이기', '욕실이나 빈방처럼 소리가 울리는 곳에서 녹음했다면 켜 주세요.')}</div>
    <p class="small">${ok ? '조용한 곳에서 마이크로 녹음했다면 끄는 게 더 좋아요. 목소리가 살짝 깎일 수 있어요. 켜면 녹음 1시간에 몇 분이 더 걸려요.'
      : 'GPT-SoVITS를 연결하면 쓸 수 있어요. 그 안에 들어 있는 분리 모델을 써요.'}</p></div>`;
}

// many clips marked noisy: offer to clean the recordings and prepare again
function reprepNote(d) {
  const cl = S.clips[d.id] || [];
  const noisy = cl.filter((c) => c.flags.includes('noise')).length;
  const g = engineById('gpt_sovits');
  if (!cl.length || noisy / cl.length < 0.15 || !(g && g.ready) || S.prepJobs[d.id]) return '';
  if (S.confirm && S.confirm.id === d.id && S.confirm.what === 'reprep') {
    return `<div class="note warnnote"><span><b>${esc(d.name)}</b>을 다시 정리해요. 고친 글자와 ‘학습에 포함’ 선택은 처음으로 돌아가요.</span>
      ${cleanBox()}<span class="row" style="gap:8px"><button class="btn primary sm" data-act="doReprep" data-arg="${d.id}" ${cleanSteps().length ? '' : 'disabled'}>다듬고 다시 정리</button>
      <button class="btn ghost sm" data-act="cancelConfirm">취소</button></span></div>`;
  }
  return `<div class="note"><span style="flex:1"><b>${esc(d.name)}</b>: 문장 ${cl.length}개 중 ${noisy}개에 잡음 표시가 있어요. 배경음악이나 잡음이 섞였다면 녹음을 다듬고 다시 정리해 보세요.</span>
    <button class="btn sm" data-act="askReprep" data-arg="${d.id}">다듬고 다시 정리</button></div>`;
}

function step2() {
  const sel = pickedDs();
  if (!sel.length) return `<div class="empty">고른 데이터가 없어요. 1단계에서 데이터를 골라 주세요.</div>`;
  const pending = sel.filter((d) => d.status !== 'prepared');
  let prepCard = '';
  if (pending.length) {
    const rows = pending.map((d) => {
      const j = S.prepJobs[d.id];
      const running = j && j.status;
      return `<div style="display:flex;flex-direction:column;gap:6px;padding:12px 14px;border:1px solid var(--line);border-radius:10px">
        <div style="display:flex;gap:10px;align-items:center"><b style="flex:1">${esc(d.name)}</b><span class="small">${fmtLen(d.raw_sec)}</span>
        <span class="pill ${running ? 'run' : ''}">${running ? (j.status === 'queued' ? '순서 기다리는 중' : `${Math.round(j.pct)}%`) : '정리 전'}</span></div>
        ${running ? `<div class="bar mid"><i style="width:${j.pct}%"></i></div><span class="small">${esc(j.stage)}${j.eta_sec != null ? ' · ' + fmtEta(j.eta_sec) : ''}</span>` : ''}
        ${j && j.status === 'failed' ? `<span class="hint-warn">${esc(j.error)}</span>` : ''}</div>`;
    }).join('');
    const anyRunning = pending.some((d) => S.prepJobs[d.id]);
    prepCard = `<section class="card"><div><h2>자동으로 정리하기</h2><p class="sub">녹음을 문장 단위로 자르고, 받아쓰기를 하고, 잡음이 많거나 너무 짧은 문장을 표시해요. 처음에는 받아쓰기 모델을 불러오느라 조금 걸려요.</p></div>
      ${rows}${anyRunning ? '' : cleanBox()}<div><button class="btn primary" data-act="prepare" ${anyRunning ? 'disabled' : ''}>${anyRunning ? '정리하는 중…' : '정리 시작'}</button></div></section>`;
  }
  const ready = sel.filter((d) => d.status === 'prepared');
  let clipCard = '';
  if (ready.length) {
    const all = [];
    for (const d of ready) for (const c of S.clips[d.id] || []) all.push({ ...c, ds: d.id });
    const warnN = all.filter((c) => c.flags.length).length;
    const shown = (S.filter === 'warn' ? all.filter((c) => c.flags.length) : all);
    const inc = all.filter((c) => c.include);
    const rows = shown.slice(0, S.clipLimit).map((c) => {
      const key = `${c.ds}|${c.id}`;
      const playing = S.playing === key;
      const warn = c.flags.length > 0;
      return `<div class="clip ${warn ? 'warn' : ''}">
        <button class="round" data-act="playClip" data-arg="${key}" aria-label="${playing ? '정지' : '듣기'}">${playing ? I.pause : I.play}</button>
        ${I.miniWave(playing ? 'var(--accent)' : '#AEB6C4')}
        <span class="dur">${c.dur.toFixed(1)}초</span>
        <label class="text"><span>${esc(c.label)}</span><input class="field" value="${esc(c.text)}" data-change="clipText" data-arg="${key}" id="clip-${esc(c.ds)}-${esc(c.id)}"></label>
        <span class="pill ${warn ? 'warn' : 'ok'}">${warn ? c.flags.map((f) => FLAG[f] || f).join(' · ') : '정상'}</span>
        <label class="inc"><input type="checkbox" ${c.include ? 'checked' : ''} data-change="clipInc" data-arg="${key}">학습에 포함</label></div>`;
    }).join('');
    const loading = ready.some((d) => !S.clips[d.id]);
    clipCard = `<section class="card">
      <div class="head-row"><div><h2>문장 확인하기</h2><p class="sub">${all.length}개 문장으로 잘라서 받아썼어요. 틀린 글자만 고치면 돼요. 노란색 표시만 확인해도 충분해요.</p></div>
        <div class="chips" role="group" aria-label="보기">
          <button class="chip ${S.filter === 'all' ? 'on' : ''}" aria-pressed="${S.filter === 'all'}" data-act="filter" data-arg="all">전체 ${all.length}</button>
          <button class="chip ${S.filter === 'warn' ? 'on' : ''}" aria-pressed="${S.filter === 'warn'}" data-act="filter" data-arg="warn">확인 필요 ${warnN}</button></div></div>
      ${loading ? '<div class="empty">문장을 불러오는 중…</div>' : rows || '<div class="empty">확인할 문장이 없어요.</div>'}
      ${shown.length > S.clipLimit ? `<div><button class="btn sm" data-act="more">더 보기 (${shown.length - S.clipLimit}개 남음)</button></div>` : ''}
      <div class="small">학습에 쓸 문장 <b style="color:var(--ink)">${inc.length}</b>개 · ${fmtLen(inc.reduce((a, c) => a + c.dur, 0))}</div>
      ${ready.map(reprepNote).join('')}</section>`;
  }
  const canNext = !pending.length && ready.length;
  return `${prepCard}${clipCard}<div class="actions"><button class="btn" data-act="step" data-arg="1">이전 단계</button>
    <div class="right">${canNext ? '' : '<span class="hint-warn">모든 데이터를 정리해야 다음으로 갈 수 있어요</span>'}<button class="btn primary" data-act="step" data-arg="3" ${canNext ? '' : 'disabled'}>학습 준비하기</button></div></div>`;
}

function contNote() {
  const b = S.cont && S.models.find((x) => x.id === S.cont);
  if (!b) return '';
  const from = b.preferred || (b.checkpoints || []).slice(-1).map((c) => c.name)[0] || '마지막';
  return `<div class="note" style="background:var(--accent-soft)"><span style="color:var(--accent)">↗</span><span><b>${esc(b.name)}</b>의 ‘${esc(from)}’ 결과에서 이어서 학습해요. 원래 모델은 그대로 두고 새 모델로 저장돼요.
    <button class="btn ghost sm" style="height:auto;padding:0;color:var(--accent);text-decoration:underline" data-act="clearCont">처음부터 학습하기</button></span></div>`;
}

function step3() {
  const e = engineById(effEngineId());
  if (S.trainJob) return trainProgress();
  if (!e) return '<div class="empty">1단계에서 모델을 골라 주세요.</div>';
  const direct = S.model === CUSTOM && S.use === 'direct';
  const modes = [
    { id: 'clone', title: '빠른 복제', desc: '학습 없이 짧은 문장 하나를 참고해서 바로 흉내 내요. 일단 들어보고 싶을 때 좋아요.', time: '1분 이내', q: '보통', ok: e.can_clone, why: e.note },
    { id: 'train', title: '고품질 학습', desc: '정리한 문장 전체로 목소리를 익혀요. 억양과 발음이 훨씬 자연스러워져요.', time: e.train_time || '데이터 양에 따라 다름', q: '높음', ok: e.can_train && !direct, why: direct ? '바로 써보기를 골랐어요' : e.note },
  ];
  if (!S.mode || !modes.find((m) => m.id === S.mode && m.ok)) S.mode = (modes.find((m) => m.id === 'train' && m.ok) || modes.find((m) => m.ok) || {}).id || null;
  const sel = pickedDs();
  const clipsN = sel.reduce((a, d) => a + (S.clips[d.id] || []).filter((c) => c.include).length, 0);
  const total = sel.reduce((a, d) => a + dsLen(d), 0);
  const cards = modes.map((m) => `<button class="pick ${S.mode === m.id ? 'on' : ''}" role="radio" aria-checked="${S.mode === m.id}" data-act="mode" data-arg="${m.id}" ${m.ok ? '' : 'disabled'}>
    <span class="title"><span class="radio"></span>${m.title}${m.id === 'train' && m.ok ? '<span class="badge">추천</span>' : ''}</span>
    <span class="desc">${m.desc}</span>
    <span class="small" style="display:flex;gap:16px">${m.ok ? `<span>소요 ${m.time}</span><span>품질 ${m.q}</span>` : `<span>지금은 못 해요 · ${esc(m.why)}</span>`}</span></button>`).join('');
  return `<section class="card"><h2>어떻게 만들까요?</h2>
    <div class="grid-cards" role="radiogroup" aria-label="만드는 방법">${cards}</div>
    <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--muted);max-width:420px">모델 이름
      <input class="field" style="height:40px" id="train-name" data-input="trainName" value="${esc(S.trainName)}" placeholder="${esc((datasetsLabel() || '내') + ' 목소리')}"></label>
    ${contNote()}
    <div class="note"><span style="color:var(--accent)">${I.info}</span><span>${esc(S.model === CUSTOM ? '불러온 가중치' : e.name)} 모델 · 문장 ${clipsN}개 (${fmtLen(total)})로 만들어요. 설정은 이 PC에 맞게 자동으로 정해 뒀으니 그대로 시작하면 돼요. <button class="btn ghost sm" style="height:auto;padding:0;color:var(--accent);text-decoration:underline" data-act="step" data-arg="1">바꾸기</button></span></div>
    ${S.mode === 'train' ? advanced(e) : ''}
  </section>
  <div class="actions"><button class="btn" data-act="step" data-arg="2">이전 단계</button>
    <div class="right"><button class="btn primary" data-act="start" ${S.mode ? '' : 'disabled'}>${S.mode === 'clone' ? '바로 만들기' : '학습 시작'}</button></div></div>`;
}

// Training settings, drawn from what the engine declares. Empty fields stay automatic.
const PRESETS = [[4, '빠르게', '빨리 들어보고 싶을 때'], [8, '보통', '대부분 이걸로 충분해요'], [15, '꼼꼼하게', '데이터가 30분 넘게 있을 때']];
function advanced(e) {
  const list = e.options || [];
  if (!list.length) return '';
  const mine = engOpts(e.id);
  const changed = Object.keys(mine).length + (S.epochs !== 8 ? 1 : 0);
  const head = `<button class="btn ghost adv-toggle" data-act="toggleAdv" aria-expanded="${S.adv}">${S.adv ? '▾' : '▸'} 고급 설정
    <span class="small">${changed ? `${changed}개 바꿈` : '몰라도 괜찮아요. 모두 자동이에요'}</span></button>`;
  if (!S.adv) return `<div>${head}</div>`;
  const ep = list.find((o) => o.key === 'epochs');
  const presets = ep ? `<div class="presets" role="radiogroup" aria-label="학습 정도">${PRESETS.map(([n, t, d]) =>
    `<button class="preset ${S.epochs === n ? 'on' : ''}" role="radio" aria-checked="${S.epochs === n}" data-act="preset" data-arg="${n}">
      <b>${t}</b><span>${ep.label.split(' (')[0]} ${n}회</span><span class="small">${d}</span></button>`).join('')}</div>` : '';
  const field = (o) => {
    const id = `opt-${o.key}`;
    const v = o.key === 'epochs' ? S.epochs : mine[o.key];
    const set = o.key === 'epochs' ? S.epochs !== o.default : v !== undefined;
    const input = o.type === 'bool'
      ? `<select class="field" id="${id}" data-change="opt" data-arg="${o.key}">
          <option value="" ${v === undefined ? 'selected' : ''}>자동 (${esc(o.auto || '')})</option>
          <option value="1" ${v === true ? 'selected' : ''}>켜기</option><option value="0" ${v === false ? 'selected' : ''}>끄기</option></select>`
      : `<input class="field" id="${id}" type="number" inputmode="decimal" min="${o.min}" max="${o.max}" step="${o.step}"
          value="${v === undefined || v === null ? '' : v}" placeholder="${o.auto ? '자동 · ' + esc(o.auto) : ''}" data-input="opt" data-change="opt" data-arg="${o.key}">`;
    return `<div class="opt ${set ? 'set' : ''}"><label for="${id}">${esc(o.label)}</label>${input}<p class="small">${esc(o.hint)}</p></div>`;
  };
  const groups = [...new Set(list.map((o) => o.group))];
  return `<div>${head}
    <div class="advset">${presets}
      ${groups.map((g) => `<fieldset class="optgroup"><legend>${esc(g)}</legend>${list.filter((o) => o.group === g).map(field).join('')}</fieldset>`).join('')}
      <div class="small advfoot"><span>비워 둔 칸은 이 PC와 데이터에 맞게 자동으로 정해요. 바꾼 값은 다음 학습에도 기억해 둬요.</span>
        ${changed ? '<button class="btn sm" data-act="resetOpts">모두 자동으로 되돌리기</button>' : ''}</div>
    </div></div>`;
}

// ------------------------------------------------------------------ metrics & report
// What each curve means, in words a first-time user can follow. Technical name kept for experts.
const METRIC = {
  sovits_mel: { label: '음색 차이', tech: 'SoVITS mel 손실', hint: '만든 소리가 원래 목소리와 얼마나 다른지예요. 낮을수록 좋아요.', low: true },
  gpt_loss: { label: '말투 오차', tech: 'GPT 손실', hint: '다음에 올 소리를 얼마나 틀리게 예상하는지예요. 낮을수록 좋아요.', low: true },
  gpt_acc: { label: '말투 정확도', tech: 'GPT top-3 정확도', hint: '다음 소리를 세 번 안에 맞히는 비율이에요. 높을수록 좋아요.', pct: true },
  loss: { label: '오차', tech: 'loss', hint: '학습이 잘될수록 낮아져요.', low: true },
  acc: { label: '정확도', tech: 'accuracy', hint: '학습이 잘될수록 높아져요.', pct: true },
};
const SETTING = [
  ['version', '엔진'], ['gpu_name', '그래픽카드'], ['lang', '언어'],
  ['base_sovits', '시작한 음색 모델'], ['base_gpt', '시작한 말투 모델'],
  ['epochs_sovits', '음색 학습 반복 (SoVITS epoch)'], ['epochs_gpt', '말투 학습 반복 (GPT epoch)'], ['epochs', '반복 횟수 (epoch)'], ['steps', '학습 단계 수'],
  ['batch', '한 번에 보는 문장 수 (batch)'], ['lr_sovits', '음색 학습률'], ['lr_gpt', '말투 학습률'], ['lr', '학습률'],
  ['text_low_lr_rate', '문장 부분 학습률 비율'], ['lora_rank', 'LoRA rank'],
  ['save_every_sovits', '음색 중간 저장 간격 (epoch)'], ['save_every_gpt', '말투 중간 저장 간격 (epoch)'],
  ['fp16', '반정밀도 (fp16)'], ['seed', '난수 시드'],
];
// which report row each 고급 설정 key ends up in, to mark the rows the user set by hand
const OPT_ROW = { saves_sovits: 'save_every_sovits', saves_gpt: 'save_every_gpt' };
const fmtNum = (v, pct) => (v == null ? '-' : pct ? (v * 100).toFixed(1) + '%' : Math.abs(v) >= 100 ? Math.round(v).toLocaleString('ko-KR') : Math.abs(v) >= 10 ? v.toFixed(1) : v.toFixed(3));
const fmtDur = (sec) => {
  sec = Math.max(0, Math.round(sec || 0));
  if (sec < 60) return `${sec}초`;
  if (sec < 3600) return `${Math.floor(sec / 60)}분 ${sec % 60}초`;
  return `${Math.floor(sec / 3600)}시간 ${Math.floor((sec % 3600) / 60)}분`;
};
const CHARTS = {};   // chart id -> {key, pts}, so hover can redraw one chart without a full render

function chartSvg(id) {
  const { key, pts } = CHARTS[id];
  const meta = METRIC[key] || { label: key };
  const W = 340, H = 132, L = 46, R = 10, T = 10, B = 20;
  if (pts.length < 2) return `<div class="empty small" style="height:${H}px;display:grid;place-items:center">점이 더 쌓이면 그래프가 그려져요</div>`;
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
  let y0 = Math.min(...ys), y1 = Math.max(...ys);
  const pad = (y1 - y0) * 0.08 || Math.abs(y1) * 0.05 || 1; y0 -= pad; y1 += pad;
  const X = (x) => L + ((x - x0) / (x1 - x0 || 1)) * (W - L - R);
  const Y = (y) => T + (1 - (y - y0) / (y1 - y0)) * (H - T - B);
  const path = (arr) => arr.map((p, i) => `${i ? 'L' : 'M'}${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join('');
  // single steps are noisy: draw the raw values faintly and a smoothed trend on top
  const smooth = pts.length > 8;
  let ema = ys[0];
  const a = Math.min(0.5, 4 / pts.length + 0.08);
  const trend = smooth ? pts.map((p) => [p[0], (ema = ema + a * (p[1] - ema))]) : pts;
  const d = path(trend);
  const raw = smooth ? `<path d="${path(pts)}" fill="none" stroke="var(--accent-line)" stroke-width="1.5" stroke-linejoin="round"/>` : '';
  const grid = [0, 0.5, 1].map((f) => {
    const v = y0 + (y1 - y0) * (1 - f), y = T + f * (H - T - B);
    return `<line x1="${L}" x2="${W - R}" y1="${y}" y2="${y}" stroke="var(--line)" stroke-width="1"/>
      <text x="${L - 6}" y="${y + 3.5}" text-anchor="end" font-size="10" fill="var(--faint)">${fmtNum(v, meta.pct)}</text>`;
  }).join('');
  const last = pts[pts.length - 1], lastT = trend[trend.length - 1];
  let hover = '';
  const h = S.hover && S.hover.id === id ? pts[Math.min(S.hover.i, pts.length - 1)] : null;
  if (h) {
    const hx = X(h[0]), hy = Y(h[1]), label = `${fmtNum(h[1], meta.pct)} · ${Math.round(h[0])}번째`;
    const tw = label.length * 6.4 + 14, tx = Math.min(Math.max(hx - tw / 2, L), W - R - tw);
    hover = `<line x1="${hx}" x2="${hx}" y1="${T}" y2="${H - B}" stroke="var(--line2)" stroke-width="1"/>
      <circle cx="${hx}" cy="${hy}" r="4.5" fill="var(--accent)" stroke="var(--card)" stroke-width="2"/>
      <rect x="${tx}" y="${T}" width="${tw}" height="20" rx="5" fill="var(--ink)"/>
      <text x="${tx + tw / 2}" y="${T + 14}" text-anchor="middle" font-size="11" fill="#fff">${label}</text>`;
  }
  return `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="${esc(meta.label)} 변화: ${fmtNum(pts[0][1], meta.pct)}에서 ${fmtNum(last[1], meta.pct)}">
    ${grid}${raw}<path d="${d}" fill="none" stroke="var(--accent)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    ${h ? '' : `<circle cx="${X(lastT[0])}" cy="${Y(lastT[1])}" r="4" fill="var(--accent)" stroke="var(--card)" stroke-width="2"/>`}
    <text x="${L}" y="${H - 5}" font-size="10" fill="var(--faint)">학습 시작</text>
    <text x="${W - R}" y="${H - 5}" font-size="10" fill="var(--faint)" text-anchor="end">${h ? '' : id.startsWith('l-') ? '지금' : '끝'}</text>${hover}</svg>`;
}

function metricCard(id, key, pts, sum) {
  const meta = METRIC[key];
  CHARTS[id] = { key, pts };
  const now = sum ? sum.last : pts.length ? pts[pts.length - 1][1] : null;
  const rows = pts.length > 1 ? pts.filter((_, i) => i % Math.ceil(pts.length / 12) === 0 || i === pts.length - 1)
    .map((p) => `<tr><td>${Math.round(p[0])}</td><td>${fmtNum(p[1], meta.pct)}</td></tr>`).join('') : '';
  return `<div class="metric">
    <div style="display:flex;align-items:baseline;gap:8px;flex-wrap:wrap"><b>${meta.label}</b><span class="small" style="font-size:11px">${meta.tech}</span>
      <span class="metric-now">${fmtNum(now, meta.pct)}</span></div>
    <div class="small">${meta.hint}${pts.length > 8 ? ' 진한 선은 흐름, 연한 선은 매 단계 값이에요.' : ''}</div>
    <div class="chart" data-chart="${id}">${chartSvg(id)}</div>
    ${rows ? `<details class="small"><summary>숫자로 보기</summary><table class="kv"><tr><th>학습 단계</th><th>값</th></tr>${rows}</table></details>` : ''}</div>`;
}

function metricGrid(prefix, metrics, summary) {
  const keys = Object.keys(METRIC).filter((k) => (metrics[k] || []).length);
  if (!keys.length) return '';
  return `<div class="metrics">${keys.map((k) => metricCard(prefix + k, k, metrics[k], summary && summary[k])).join('')}</div>`;
}

function liveTiles(j) {
  const g = S.gpu;
  const elapsed = j.started ? (Date.now() / 1000 - j.started) : 0;
  const tiles = [
    ['지난 시간', fmtDur(elapsed)],
    ['남은 시간', j.eta_sec == null ? '계산 중' : '약 ' + fmtDur(j.eta_sec)],
    ['지금 하는 일', esc(j.stage)],
    ['그래픽카드', g ? `${g.used_gb} / ${g.total_gb}GB${g.util != null ? ` · ${g.util}%` : ''}` : '-'],
  ];
  return `<div class="tiles">${tiles.map(([k, v]) => `<div class="tile"><span>${k}</span><b>${v}</b></div>`).join('')}</div>`;
}

function reportView(rep, prefix) {
  if (!rep) return '';
  const st = rep.settings || {};
  const totalSec = rep.duration_sec || 1;
  const reps = st.epochs_sovits != null ? `음색 ${st.epochs_sovits}회 · 말투 ${st.epochs_gpt}회` : st.epochs != null ? `${st.epochs}회` : '-';
  const tiles = [
    ['걸린 시간', fmtDur(rep.duration_sec)],
    ['학습한 데이터', `문장 ${rep.data.clips ?? '-'}개 · ${fmtLen(rep.data.sec || 0)}`],
    ['반복 횟수', reps],
    ['중간 결과', `${rep.checkpoints}개`],
    ['모델 크기', rep.size_mb ? (rep.size_mb >= 1024 ? (rep.size_mb / 1024).toFixed(1) + 'GB' : rep.size_mb + 'MB') : '-'],
    ['그래픽카드 메모리 최대 (다른 프로그램 포함)', rep.gpu ? `${rep.gpu.peak_gb} / ${rep.gpu.total_gb}GB · 평균 ${rep.gpu.avg_util}%` : '-'],
  ];
  const changes = Object.keys(METRIC).filter((k) => rep.summary[k]).map((k) => {
    const m = METRIC[k], s = rep.summary[k];
    const diff = s.last - s.first;
    const rel = s.first ? Math.abs(diff / s.first) * 100 : 0;
    const better = m.low ? diff < 0 : diff > 0;
    const flat = rel < 1;
    const word = flat ? '거의 그대로예요' : better ? '좋아졌어요' : '나빠졌어요';
    const amount = m.pct ? `${Math.abs(diff * 100).toFixed(1)}%p` : `${rel.toFixed(0)}%`;
    return `<div class="listrow"><span style="flex:1;display:flex;flex-direction:column"><b style="font-weight:500">${m.label}</b><span class="small">${m.low ? '낮을수록 좋아요' : '높을수록 좋아요'}</span></span>
      <span class="small" style="font-variant-numeric:tabular-nums">${fmtNum(s.first, m.pct)} → <b style="color:var(--ink)">${fmtNum(s.last, m.pct)}</b></span>
      <span class="pill ${flat ? '' : better ? 'ok' : 'warn'}">${flat ? '' : better ? '▲ ' : '▼ '}${flat ? word : `${amount} ${word}`}</span></div>`;
  }).join('');
  const stages = (rep.stages || []).map(([n, sec]) => `<div class="stagebar"><span>${esc(n)}</span><i><em style="width:${Math.max(1, (sec / totalSec) * 100)}%"></em></i><b>${fmtDur(sec)}</b></div>`).join('');
  const mine = new Set((st.changed || []).map((k) => OPT_ROW[k] || k));
  const shown = (v) => (v === true ? '켜짐' : v === false ? '꺼짐' : v);
  const settings = SETTING.filter(([k]) => st[k] != null && st[k] !== '').map(([k, l]) =>
    `<tr><th>${l}</th><td>${esc(shown(st[k]))}${mine.has(k) ? ' <span class="small">직접 정함</span>' : ''}</td></tr>`).join('');
  const when = rep.started ? new Date(rep.started * 1000).toLocaleString('ko-KR') : '';
  return `<section class="card"><div style="display:flex;align-items:baseline;gap:10px;flex-wrap:wrap"><h2>학습 결과</h2><span class="small">${when}${rep.status !== 'done' ? ' · 끝까지 하지 못했어요' : ''}</span></div>
    <div class="tiles">${tiles.map(([k, v]) => `<div class="tile"><span>${k}</span><b>${v}</b></div>`).join('')}</div>
    ${changes ? `<div><h3>얼마나 좋아졌나요</h3><div class="small" style="margin-bottom:6px">학습 처음과 끝 몇 단계의 평균을 비교했어요. 숫자는 참고용이고, 실제 품질은 직접 들어보는 게 가장 정확해요.</div>${changes}</div>` : ''}
    ${metricGrid(prefix, rep.metrics || {}, rep.summary)}
    <div class="row" style="gap:24px">
      ${stages ? `<div style="flex:1 1 280px"><h3>단계별 시간</h3>${stages}</div>` : ''}
      <div style="flex:1 1 280px"><h3>학습 설정</h3><table class="kv">${settings}
        <tr><th>사용한 데이터</th><td>${esc((rep.data.datasets || []).join(', ') || '-')}</td></tr>
        ${rep.continued_from ? `<tr><th>이어서 학습한 모델</th><td>${esc(rep.continued_from.name)} (‘${esc(rep.continued_from.checkpoint || '마지막')}’ 결과)</td></tr>` : ''}</table></div>
    </div></section>`;
}

function adviceView(m) {
  if (!m || m.source !== 'train' || m.status !== 'ready') return '';
  const ej = S.evalJobs[m.id];
  if (m.eval_job && !m.evaluation) {
    const pct = ej ? Math.floor(ej.pct) : 0;
    return `<section class="card"><h2>추천 만드는 중</h2>
      <div class="small">학습에 쓰지 않은 문장을 중간 결과마다 읽혀 보고, 발음이 또렷한지와 목소리가 얼마나 닮았는지 재고 있어요. 1~2분쯤 걸려요.</div>
      <div class="bar" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100" aria-label="점검 진행률"><i style="width:${pct}%"></i></div>
      <div class="small">${esc(ej ? ej.stage : '기다리는 중')} · ${pct}%</div></section>`;
  }
  const ev = m.evaluation;
  if (!ev) return m.checkpoints && m.checkpoints.length ? `<section class="card"><h2>추천 받기</h2><div class="small">중간 결과를 점검해서 더 학습할지, 이전 결과가 나은지 알려 드려요.</div><div><button class="btn primary" data-act="reEval" data-arg="${m.id}">점검하고 추천 받기</button></div></section>` : '';
  if (ev.error) return `<section class="card"><h2>추천을 만들지 못했어요</h2><div class="small">${esc(ev.error)}</div><div><button class="btn" data-act="reEval" data-arg="${m.id}">다시 점검하기</button></div></section>`;
  const ad = ev.advice || {};
  const pref = m.preferred || null;
  const icon = { earlier: '↩', more: '↗', done: '✓' }[ad.kind] || 'ⓘ';
  const actions = [];
  if (ad.kind === 'earlier' && ad.best) actions.push(pref === ad.best ? `<span class="pill ok">‘${esc(ad.best)}’ 결과로 말하는 중</span>` : `<button class="btn primary" data-act="prefer" data-arg="${m.id}|${esc(ad.best)}">‘${esc(ad.best)}’ 결과를 기본으로 쓰기</button>`);
  if (ad.kind === 'more') actions.push(`<button class="btn primary" data-act="cont" data-arg="${m.id}|${ad.suggest_epochs || 4}">이어서 ${ad.suggest_epochs || 4}회 더 학습하기</button>`);
  const onTry = S.view === 'tts' && S.step === 4 && S.active === m.id;
  if (!onTry && (ad.kind === 'done' || (ad.kind === 'earlier' && pref === ad.best))) actions.push(`<button class="btn" data-act="toTry" data-arg="${m.id}">써보기</button>`);
  if (ad.kind !== 'more') actions.push(`<button class="btn ghost" data-act="cont" data-arg="${m.id}|${Math.max(2, Math.round(((m.report || {}).settings || {}).epochs_sovits / 2 || 4))}">그래도 더 학습하기</button>`);
  actions.push(`<button class="btn ghost" data-act="reEval" data-arg="${m.id}">다시 점검</button>`);
  const rows = (ev.rows || []).map((r) => {
    const label = r.name === 'base' ? '학습 전' : r.name === '최종' ? '최종 결과' : r.name;
    const isPref = r.name !== 'base' && (pref ? pref === r.name : r.name === ad.final);
    const clar = r.cer == null ? '-' : `${Math.max(0, 100 - r.cer * 100).toFixed(0)}%`;
    const sim = r.sim == null ? '-' : `${(r.sim * 100).toFixed(0)}%`;
    const plays = (r.files || []).map((f, i) => {
      const file = f.split(/[\/]/).pop(), key = `ev:${m.id}|${file}`;
      return `<button class="round sm" data-act="playEval" data-arg="${m.id}|${esc(file)}" title="${esc((r.heard || [])[i] ? '받아쓴 내용: ' + r.heard[i] : ev.sentences[i])}" aria-label="${esc(label)} 문장 ${i + 1} 듣기">${S.playing === key ? I.pause : I.play}</button>`;
    }).join('');
    return `<tr class="${r.name === ad.best ? 'best' : ''}"><td><b style="font-weight:500">${esc(label)}</b>
        ${r.name === ad.best ? ' <span class="pill ok">추천</span>' : ''}${isPref ? ' <span class="pill run">지금 쓰는 중</span>' : ''}</td>
      <td class="num">${clar}</td><td class="num">${sim}</td><td><span class="plays">${plays}</span></td>
      <td>${r.name !== 'base' && !(m.checkpoints || []).some((c) => c.name === r.name) ? '<span class="small">정리됨</span>' : r.name !== 'base' && !isPref ? `<button class="btn ghost sm" data-act="prefer" data-arg="${m.id}|${r.name === ad.final && !pref ? '' : esc(r.name)}">이걸로 쓰기</button>` : ''}</td></tr>`;
  }).join('');
  return `<section class="card advice ${esc(ad.kind || '')}">
    <div style="display:flex;gap:12px;align-items:flex-start"><span class="advice-icon" aria-hidden="true">${icon}</span>
      <div style="display:flex;flex-direction:column;gap:6px"><h2 style="margin:0">${esc(ad.title || '')}</h2>
        ${(ad.detail || []).map((x) => `<div>${esc(x)}</div>`).join('')}</div></div>
    <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">${actions.join('')}</div>
    <details ${S.showEvalTable ? 'open' : ''}><summary class="small" data-act="toggleEvalTable" style="cursor:pointer">중간 결과별 점검 점수 보기</summary>
      <div class="small" style="margin:8px 0">학습에 쓰지 않은 문장 ${ev.sentences.length}개를 읽혔어요. <b>발음 정확도</b>는 받아쓰기로 들은 글자가 원래 문장과 얼마나 같은지, <b>닮은 정도</b>는 학습한 녹음과 목소리가 얼마나 비슷한지예요. 둘 다 높을수록 좋아요.</div>
      <div style="overflow-x:auto"><table class="kv evtable"><tr><th>중간 결과</th><th class="num">발음 정확도</th><th class="num">닮은 정도</th><th>들어보기</th><th></th></tr>${rows}</table></div></details>
    ${(ad.notes || []).length ? `<ul class="small notes">${ad.notes.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
  </section>`;
}

function trainProgress() {
  const j = S.trainJob;
  const done = j.status === 'done', failed = j.status === 'failed', canceled = j.status === 'canceled';
  const finished = done || failed || canceled;
  const rep = finished ? (S.models.find((x) => x.id === j.meta.model_id) || {}).report : null;
  const title = done ? '학습 완료' : failed ? '학습이 멈췄어요' : canceled ? '학습을 중단했어요' : j.status === 'paused' ? '일시정지됨' : j.status === 'queued' ? '순서를 기다리는 중' : '목소리를 익히는 중';
  const eng = engineById((j.meta && j.meta.engine) || effEngineId());
  const stages = ((eng && eng.stages) || [['준비', 0, 10], ['학습', 10, 100]]).map(([l, a, b]) => {
    const st = j.pct >= b ? 'done' : j.pct > a ? 'run' : '';
    return `<div class="stage ${st}"><i></i><span>${l}</span><em>${st === 'done' ? '완료' : st === 'run' ? '진행 중' : '대기'}</em></div>`;
  }).join('');
  const cks = (j.checkpoints || []).map((ck) => {
    const name = ck.name, key = 'ck:' + name;
    return `<div class="listrow">
      <button class="round" data-act="playCk" data-arg="${esc(name)}" aria-label="${esc(name)} 듣기">${S.playing === key ? I.pause : I.play}</button>
      <span style="flex:1">${name === '최종' ? '최종 결과' : esc(name) + ' 지점'}</span>
      <span class="small">${S.playing === key + ':loading' ? '만드는 중…' : S.playing === key ? '재생 중' : '들을 수 있음'}</span></div>`;
  }).join('') || `<div class="empty small">${done || failed || canceled ? '저장된 중간 결과가 없어요' : '첫 중간 결과가 저장되면 여기에 나타나요'}</div>`;
  return `<div class="row"><section class="card col-main" style="padding:24px">
      <div style="display:flex;align-items:baseline;gap:12px;flex-wrap:wrap"><h2>${title}</h2><span class="small">${done || failed || canceled ? '' : esc(j.stage) + ' · ' + fmtEta(j.eta_sec)}</span></div>
      <div class="pct"><b>${Math.floor(j.pct)}</b><span>%</span></div>
      <div class="bar big ${done ? 'full' : ''}" role="progressbar" aria-valuenow="${Math.floor(j.pct)}" aria-valuemin="0" aria-valuemax="100" aria-label="학습 진행률"><i style="width:${j.pct}%"></i></div>
      <div style="display:flex;flex-direction:column;gap:10px">${stages}</div>
      ${!done && !failed && !canceled ? liveTiles(j) : ''}
      ${done ? `<div class="banner">${I.checkW}<span style="flex:1 1 200px;font-weight:500">학습이 끝났어요. 이제 내 목소리로 말하게 해 보세요.</span><button class="btn ok" data-act="toTry" data-arg="${j.meta.model_id}">써보기</button></div>` : ''}
      ${failed ? `<div class="banner bad"><span style="flex:1">${esc(j.error || '알 수 없는 문제')}</span>${resumeBtn(j)}<button class="btn" data-act="resetTrain">설정으로 돌아가기</button></div>` : ''}
      ${canceled ? `<div class="row" style="gap:8px">${resumeBtn(j)}<button class="btn" data-act="resetTrain">설정으로 돌아가기</button></div>` : ''}
      ${!done && !failed && !canceled ? `<div style="display:flex;gap:8px;flex-wrap:wrap">
        ${j.status === 'running' ? '<button class="btn" data-act="jobAct" data-arg="pause">일시정지</button>' : ''}
        ${j.status === 'paused' ? '<button class="btn primary" style="height:44px" data-act="jobAct" data-arg="resume">이어서 학습</button>' : ''}
        <button class="btn danger" data-act="jobAct" data-arg="cancel">중단하기</button></div>` : ''}
      <div><button class="btn ghost sm" style="padding:0" data-act="toggleLog">${S.showLog ? '▾' : '▸'} 자세한 기록 보기</button>
        ${S.showLog ? `<div class="log" style="margin-top:8px">${esc(j.log_tail.join('\n')) || '아직 기록이 없어요'}</div>` : ''}</div>
    </section>
    <aside class="card tight col-side"><h2>중간 결과 들어보기</h2>
      <p class="sub" style="margin:0">학습 중간에 저장된 목소리를 미리 들어볼 수 있어요. 충분히 좋으면 일찍 멈춰도 돼요.</p>${cks}</aside></div>
    ${finished ? adviceView(S.models.find((x) => x.id === j.meta.model_id)) + reportView(rep, 'r-') : `<section class="card"><div style="display:flex;align-items:baseline;gap:10px;flex-wrap:wrap"><h2>실시간 지표</h2><span class="small">1초마다 새로 그려요 · 그래프 위에 마우스를 올리면 값이 보여요</span></div>
      ${metricGrid('l-', j.metrics || {}) || '<div class="empty small">데이터 분석이 끝나고 학습이 시작되면 그래프가 여기에 그려져요.</div>'}</section>`}`;
}

function step4() {
  const m = S.models.find((x) => x.id === S.active);
  if (!m) {
    const ready = S.models.filter((x) => x.status === 'ready' && x.source !== 'imported');
    return `<section class="card"><h2>어떤 모델을 써볼까요?</h2>${ready.length ? ready.map((x) => `<div class="listrow"><span style="flex:1"><b>${esc(x.name)}</b> <span class="small">${esc(engineById(x.engine)?.name || x.engine)}</span></span><button class="btn sm" data-act="toTry" data-arg="${x.id}">고르기</button></div>`).join('') : '<div class="empty">아직 만든 모델이 없어요. 1단계부터 시작해 주세요.</div>'}</section>`;
  }
  const speeds = [[0.8, '느리게'], [1.0, '보통'], [1.2, '빠르게']].map(([v, l]) =>
    `<button class="chip ${S.speed === v ? 'on' : ''}" aria-pressed="${S.speed === v}" data-act="speed" data-arg="${v}">${l}</button>`).join('');
  const isDemo = m.engine === 'demo';
  const cmp = [];
  if (engineById(m.engine)?.has_base && (isDemo || m.source === 'train')) cmp.push(['base', '원래 모델', '학습 전 기본 목소리']);
  const best = ((m.evaluation || {}).advice || {}).best;
  const using = m.preferred || (m.checkpoints || []).slice(-1).map((c) => c.name)[0];
  for (const c of m.checkpoints || []) cmp.push([c.name, c.name === '최종' ? '최종 모델' : esc(c.name) + ' 지점',
    [c.name === best ? '추천' : '', c.name === using ? '지금 쓰는 중' : ''].filter(Boolean).join(' · ') || '학습 중간 결과']);
  const cmpRows = cmp.map(([name, label, sub]) => {
    const key = 'cmp:' + name;
    return `<div class="listrow ${S.playing === key ? 'on' : ''}"><button class="round" data-act="compare" data-arg="${name}" aria-label="${label} 듣기">${S.playing === key ? I.pause : I.play}</button>
      <span style="flex:1;display:flex;flex-direction:column"><b style="font-weight:500">${label}</b><span class="small">${sub}</span></span>
      <span class="small" style="color:var(--accent)">${S.playing === key + ':loading' ? '만드는 중…' : S.playing === key ? '재생 중' : ''}</span></div>`;
  }).join('');
  const src = { train: '학습한 모델', clone: '빠른 복제', imported: '불러온 모델' }[m.source] || m.source;
  const repBlock = m.report ? `<div><button class="btn ghost sm" style="padding:0" data-act="toggleReport" aria-expanded="${S.showReport}">${S.showReport ? '▾' : '▸'} 학습 결과 보기 (설정 · 지표)</button></div>${S.showReport ? reportView(m.report, 'm-') : ''}` : '';
  return `${adviceView(m)}<div class="row"><section class="card col-main">
      <div><h2>${esc(m.name)}</h2><div class="small">${esc(engineById(m.engine)?.name || m.engine)}으로 만든 ${esc(src)}</div></div>
      ${isDemo ? `<div class="note"><span style="color:var(--accent)">${I.info}</span><span>데모 엔진은 진짜 목소리 대신 흐름 확인용 소리를 만들어요. 체크포인트가 뒤로 갈수록 소리가 깨끗해져요.</span></div>` : ''}
      <label style="display:flex;flex-direction:column;gap:6px;font-size:13px;color:var(--muted)">읽을 문장
        <textarea class="field" id="speak-text" rows="3" maxlength="500" data-input="text" data-enter="generate">${esc(S.text)}</textarea>
        <span class="small" id="speak-count" style="align-self:flex-end">${S.text.length} / 500자 · Ctrl+Enter로 바로 만들기</span></label>
      <div role="group" aria-label="말 빠르기" style="display:flex;flex-direction:column;gap:6px"><span class="small">말 빠르기</span><div class="chips">${speeds}</div></div>
      <div><button class="btn primary" data-act="generate" ${S.generating ? 'disabled' : ''}>${S.generating ? '만드는 중…' : '목소리 만들기'}</button></div>
      ${S.result ? `<div class="result"><button class="round fill" data-act="playResult" aria-label="결과 듣기">${S.playing === 'result' ? I.pause : I.play}</button>
        <svg class="wave" height="32" viewBox="0 0 200 32" preserveAspectRatio="none" fill="none" stroke="var(--accent)" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M4 14v4M12 9v14M20 12v8M28 4v24M36 10v12M44 7v18M52 13v6M60 8v16M68 3v26M76 11v10M84 6v20M92 13v6M100 9v14M108 5v22M116 12v8M124 8v16M132 14v4M140 6v20M148 10v12M156 4v24M164 12v8M172 9v14M180 13v6M188 11v10M196 15v2"/></svg>
        <span class="small">${S.playing === 'result' ? '재생 중…' : S.result.sec + '초'}</span>
        <a class="btn sm" href="${esc(S.result.url)}" download="${esc(S.result.file)}">저장</a></div>` : ''}
    </section>
    <aside class="col-side">
      ${cmpRows ? `<section class="card tight"><h2>같은 문장으로 비교하기</h2>${cmpRows}</section>` : ''}
      <section class="card tight"><h2>다른 곳에서 쓰기</h2>
        <button class="btn" style="justify-content:flex-start" data-act="reveal">${I.folder}만든 음성 폴더 열기</button>
        ${m.engine === 'gpt_sovits' && m.source !== 'imported' ? `<button class="btn" style="justify-content:flex-start" data-act="exportModel" data-arg="${m.id}">${I.folder}모델 파일 내보내기</button>
        <p class="small">지금 쓰는 결과의 가중치와 참고 음성을 zip 하나로 묶어요. GPT-SoVITS 웹 UI나 API에 바로 넣을 수 있고, 사용법이 함께 들어가요.</p>` : ''}
        <p class="small">다른 프로그램에서 바로 부르는 연결(로컬 서버)은 다음 업데이트에서 들어가요.</p></section>
    </aside></div>
  ${repBlock}
  <div class="actions"><button class="btn" data-act="step" data-arg="1">새로 만들기</button></div>`;
}

function ttsPage() {
  const body = [step1, step2, step3, step4][S.step - 1]();
  return `<div class="pagehead"><h1>내 목소리 TTS 만들기</h1>
    <p class="lead">녹음 파일만 있으면 돼요. 4단계를 따라가면 내 목소리로 말하는 모델이 만들어져요.</p></div>
    ${stepper()}${body}`;
}

const fmtMB = (mb) => (mb == null ? '' : mb >= 1024 ? `${(mb / 1024).toFixed(1)}GB` : `${mb}MB`);

const canResume = (engineId) => !!(engineById(engineId) || {}).can_resume;
const resumeBtn = (j) => (j.meta && j.meta.model_id && canResume(j.meta.engine)
  ? `<button class="btn primary" data-act="resume" data-arg="${j.meta.model_id}" title="마지막으로 저장한 지점부터 다시 시작해요">이어서 하기</button>` : '');

function modelsPage() {
  const total = S.models.reduce((a, m) => a + (m.size_mb || 0), 0);
  const rows = S.models.map((m) => {
    const st = { ready: ['ok', '사용 가능'], training: ['run', '학습 중'], failed: ['bad', '실패'], canceled: ['', '중단됨'], interrupted: ['warn', '중간에 꺼짐'] }[m.status] || ['', m.status];
    const src = { train: '학습한 모델', clone: '빠른 복제', imported: '불러온 가중치' }[m.source] || m.source;
    const cks = (m.checkpoints || []).length;
    const keepN = new Set([m.preferred || (m.checkpoints || []).slice(-1).map((c) => c.name)[0], ((m.evaluation || {}).advice || {}).best].filter(Boolean)).size;
    const canTidy = m.status === 'ready' && cks > keepN;
    const retryable = ['failed', 'canceled', 'interrupted'].includes(m.status) && m.source === 'train';
    let tail;
    if (S.confirm && S.confirm.id === m.id && S.confirm.what === 'rename') {
      return `<div class="listrow" style="padding:12px 14px;flex-wrap:wrap"><input class="field" style="flex:1 1 240px;height:36px" id="rename-${m.id}" value="${esc(m.name)}" aria-label="새 이름" data-enter="doRename" data-arg="${m.id}">
        <button class="btn sm primary" data-act="doRename" data-arg="${m.id}">저장</button><button class="btn ghost sm" data-act="cancelConfirm">취소</button></div>`;
    }
    if (S.confirm && S.confirm.id === m.id) {
      const del = S.confirm.what === 'del';
      tail = `<span class="small" style="color:var(--ink)">${del ? `정말 지울까요? 이 모델의 파일${m.size_mb ? `(${fmtMB(m.size_mb)})` : ''}과 만든 음성이 모두 지워지고 되돌릴 수 없어요.`
        : `지금 쓰는 결과${keepN > 1 ? '와 추천 결과' : ''}만 남기고 나머지 중간 결과 ${cks - keepN}개를 지워요. 되돌릴 수 없어요.`}</span>
        <button class="btn sm ${del ? 'danger' : 'primary'}" data-act="${del ? 'doDelete' : 'doTidy'}" data-arg="${m.id}">${del ? '지우기' : '정리하기'}</button>
        <button class="btn ghost sm" data-act="cancelConfirm">취소</button>`;
    } else {
      tail = `<span class="pill ${st[0]}">${st[1]}</span>
      ${m.status === 'training' && m.job_id ? `<button class="btn sm" data-act="watch" data-arg="${m.id}">진행 보기</button>` : ''}
      ${m.report ? `<button class="btn ghost sm" data-act="report" data-arg="${m.id}">학습 결과</button>` : ''}
      ${retryable && canResume(m.engine) ? `<button class="btn sm primary" data-act="resume" data-arg="${m.id}" title="마지막으로 저장한 지점부터 다시 시작해요">이어서 학습</button>` : ''}
      ${retryable ? `<button class="btn ${canResume(m.engine) ? 'ghost ' : ''}sm" data-act="retry" data-arg="${m.id}">${canResume(m.engine) ? '처음부터 다시' : '다시 학습'}</button>` : ''}
      ${canTidy ? `<button class="btn ghost sm" data-act="askTidy" data-arg="${m.id}" title="쓰지 않는 중간 결과를 지워 공간을 확보해요">정리</button>` : ''}
      ${m.status === 'ready' && m.engine === 'gpt_sovits' && m.source !== 'imported' ? `<button class="btn ghost sm" data-act="exportModel" data-arg="${m.id}">내보내기</button>` : ''}
      ${m.status === 'ready' && m.source !== 'imported' ? `<button class="btn sm" data-act="toTry" data-arg="${m.id}">써보기</button>` : ''}
      ${m.status !== 'training' ? `<button class="btn ghost sm" style="color:var(--bad)" data-act="askDelete" data-arg="${m.id}" aria-label="${esc(m.name)} 지우기">지우기</button>` : ''}`;
    }
    return `<div class="listrow" style="padding:12px 14px;flex-wrap:wrap"><span style="flex:1 1 240px;display:flex;flex-direction:column;gap:2px"><span style="display:flex;gap:6px;align-items:center"><b>${esc(m.name)}</b><button class="btn ghost sm" style="height:auto;padding:0 4px;font-size:12px;color:var(--muted)" data-act="askRename" data-arg="${m.id}" aria-label="${esc(m.name)} 이름 바꾸기">이름 바꾸기</button></span>
      <span class="small">${src} · ${esc(engineById(m.engine)?.name || m.engine || '종류 모름')} · ${new Date(m.created * 1000).toLocaleString('ko-KR')}${m.size_mb ? ' · ' + fmtMB(m.size_mb) : ''}${m.continued_from ? ` · ‘${esc(m.continued_from.name)}’에서 이어서` : ''}</span></span>
      ${tail}</div>`;
  }).join('');
  return `<div><h1>내 모델</h1><p class="lead">만들거나 불러온 모델이 모두 여기 있어요.${total ? ` 모두 합쳐 ${fmtMB(total)}를 쓰고 있어요.` : ''}</p></div>
    <section class="card">${rows || '<div class="empty">아직 모델이 없어요.</div>'}</section>`;
}

// ------------------------------------------------------------------ first-run setup
const LAMP = { ok: 'ok', warn: 'warn', todo: 'bad' };
function setupCard(where) {
  const st = S.setup;
  if (!st) return '';
  const todo = st.checks.some((c) => c.state === 'todo');
  if (where === 'home' && !todo && !st.job) return '';
  const rows = st.checks.map((c) => `<div class="chk"><span class="pill ${LAMP[c.state]}">${esc(c.title)}</span><span class="small">${esc(c.detail)}</span></div>`).join('');
  return `<section class="card setup"><h2>${todo ? '시작하기 전에 준비할 게 하나 있어요' : '이 PC 준비 상태'}</h2>
    <div class="checks">${rows}</div>${todo || st.job ? gsvSetup() : ''}</section>`;
}
function gsvSetup() {
  const st = S.setup, j = st.job;
  if (j) {
    const pct = Math.floor(j.pct || 0);
    return `<div class="setup-run"><div class="row" style="justify-content:space-between"><b>GPT-SoVITS 설치 중</b><span class="small">${esc(j.stage || '')}</span></div>
      <div class="bar mid" style="--fill:${pct}%" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100"></div>
      <div class="row" style="justify-content:space-between"><span class="small">창을 닫아도 받은 부분은 남아서 다음에 이어 받아요. 그동안 데이터 정리는 해 둘 수 있어요.</span>
        <button class="btn sm" data-act="cancelSetup">멈추기</button></div></div>`;
  }
  const found = S.setupFound;
  const list = found === 'busy' ? '<p class="small">찾는 중…</p>'
    : Array.isArray(found) ? (found.length ? found.map((f) => `<div class="listrow"><span style="flex:1;display:flex;flex-direction:column;min-width:0"><b class="path">${esc(f.path)}</b><span class="small">${esc(f.note)}</span></span>
        <button class="btn sm ${f.ready ? 'primary' : ''}" data-act="useGsv" data-arg="${esc(f.path)}" ${f.ready ? '' : 'disabled'}>이 폴더 쓰기</button></div>`).join('')
      : '<p class="small">이 PC에서 찾지 못했어요. 설치한 곳을 알고 있다면 아래에 직접 입력해 주세요.</p>') : '';
  const ask = S.setupAsk ? `<div class="note warnnote"><span>
      공식 배포 파일 <b>${esc(st.package.name)}</b>(${st.package.gb}GB)을 <b>${esc(st.default_dest)}</b>에 내려받아 풀어요.
      풀고 나면 20GB 정도를 차지하고, 인터넷 속도에 따라 30분에서 몇 시간 걸려요.</span>
      <span class="row"><button class="btn primary sm" data-act="startDownload">내려받기 시작</button><button class="btn sm" data-act="askDownload" data-arg="no">취소</button></span></div>` : '';
  return `<div class="setup-ways">
    <div class="way"><h3>이미 설치했다면</h3><p class="small">GPT-SoVITS 폴더(api_v2.py가 있는 곳)를 연결해요.</p>
      <div class="row"><button class="btn" data-act="findGsv">설치된 폴더 찾기</button></div>${list}
      <div class="row"><input class="field" id="setup-path" data-input="setupPath" data-enter="useGsv" value="${esc(S.setupPath)}" placeholder="예: C:\\GPT-SoVITS-v2pro-20250604"><button class="btn" data-act="useGsv">연결</button></div></div>
    <div class="way"><h3>처음이라면</h3><p class="small">공식 통합 패키지를 내려받아 바로 쓸 수 있게 풀어 둬요. 따로 설치할 건 없어요.</p>
      <div class="row"><button class="btn primary" data-act="askDownload">내려받아 설치하기 (${st.package.gb}GB)</button></div>${ask}
      <p class="small">기다리는 동안 ‘데모 엔진’으로 데이터 정리부터 써보기까지 흐름을 미리 해 볼 수 있어요.</p></div></div>`;
}

function settingsPage() {
  const s = S.settings || { engines: { gpt_sovits: {} } };
  const g = s.engines.gpt_sovits || {};
  const engRows = S.engines.map((e) => `<div class="listrow"><span style="flex:1;display:flex;flex-direction:column"><b>${esc(e.name)}</b><span class="small">${esc(e.note)}${e.license ? ' · 라이선스: ' + esc(e.license) : ''}</span></span>
    <span class="pill ${e.ready ? 'ok' : ''}">${e.ready ? '사용 가능' : '준비 안 됨'}</span></div>`).join('');
  return `<div><h1>설정</h1><p class="lead">대부분은 그대로 두면 돼요.</p></div>
    ${setupCard('settings')}
    <section class="card"><h2>모델 엔진</h2>${engRows}</section>
    <section class="card"><h2>GPT-SoVITS 연결</h2>
      <p class="sub" style="margin:0">GPT-SoVITS를 설치한 폴더(api_v2.py가 있는 곳)를 알려 주면 빠른 복제를 쓸 수 있어요. 통합 패키지라면 그 안의 runtime 폴더를 자동으로 써요.</p>
      <div class="form"><label>설치 폴더<input class="field" style="height:40px" id="set-sovits" value="${esc(g.path)}" placeholder="예: C:\\GPT-SoVITS"></label>
        <label>파이썬 경로 (비워 두면 자동)<input class="field" style="height:40px" id="set-sovits-py" value="${esc(g.python)}" placeholder="자동"></label></div></section>
    <section class="card"><h2>받아쓰기</h2>
      <div class="form"><label>받아쓰기 모델<input class="field" style="height:40px" id="set-whisper" value="${esc(s.whisper_model)}"></label>
        <label>언어<select class="field" style="height:40px" id="set-lang">${[['ko', '한국어'], ['en', 'English'], ['ja', '日本語'], ['zh', '中文']].map(([v, t]) => `<option value="${v}" ${s.language === v ? 'selected' : ''}>${t}</option>`).join('')}</select></label></div></section>
    <div class="actions"><div class="right"><button class="btn primary" data-act="saveSettings">저장</button></div></div>`;
}

function soonPage(title, what) {
  return `<div><h1>${title}</h1><p class="lead">${what}</p></div>
    <section class="card"><div class="empty">이 탭은 TTS 흐름을 다듬은 뒤 같은 4단계 방식으로 만들 예정이에요.</div></section>`;
}
function homePage() {
  const card = (v, icon, t, d) => `<button class="pick" data-act="view" data-arg="${v}" style="min-height:140px"><span class="title" style="color:var(--accent)">${icon}<span style="color:var(--ink)">${t}</span></span><span class="desc">${d}</span></button>`;
  return `<div><h1>무엇을 만들고 싶으세요?</h1><p class="lead">만들고 싶은 모델을 고르면 단계별로 안내해 드려요.</p></div>
    ${setupCard('home')}
    <div class="grid-cards">${card('llm', I.chat, 'LLM · 대화 모델', '내 말투나 업무에 맞는 대화 모델 (준비 중)')}${card('stt', I.mic, 'STT · 음성 인식', '내 목소리나 전문 용어를 잘 알아듣는 받아쓰기 (준비 중)')}${card('tts', I.speaker, 'TTS · 음성 합성', '내 목소리로 말하는 모델')}</div>`;
}

function render() {
  // keep focus and caret across redraws
  const a = document.activeElement;
  const focusId = a && a.id;
  const sel = a && 'selectionStart' in a ? [a.selectionStart, a.selectionEnd] : null;
  const page = { tts: ttsPage, models: modelsPage, settings: settingsPage, home: homePage,
    llm: () => soonPage('LLM · 대화 모델', '말투, 업무, 지식을 학습시키는 대화 모델'),
    stt: () => soonPage('STT · 음성 인식', '내 목소리와 전문 용어를 잘 알아듣는 받아쓰기 모델') }[S.view]();
  document.getElementById('app').innerHTML = `<div class="shell">${sidebar()}<main>${page}</main></div>`;
  const j = S.trainJob;
  document.title = j && j.status === 'running' ? `${Math.floor(j.pct)}% 학습 중 · 학습 스튜디오`
    : j && j.status === 'paused' ? `일시정지 · 학습 스튜디오`
    : j && j.status === 'done' ? '학습 완료 · 학습 스튜디오' : '학습 스튜디오';
  if (focusId) {
    const el = document.getElementById(focusId);
    if (el) { el.focus(); if (sel && 'setSelectionRange' in el) try { el.setSelectionRange(sel[0], sel[1]); } catch (e) { /* number inputs */ } }
  }
}

// typing only stores the value; leaving the field (change) clamps it and redraws
function setOpt(key, raw, commit) {
  const e = engineById(effEngineId());
  const o = e && (e.options || []).find((x) => x.key === key);
  if (!o) return;
  const mine = engOpts(e.id);
  let v = raw === '' ? undefined : o.type === 'bool' ? raw === '1' : Number(raw);
  if (v !== undefined && o.type !== 'bool') {
    if (!Number.isFinite(v)) v = undefined;
    else if (commit) v = Math.max(o.min, Math.min(o.max, o.type === 'int' ? Math.round(v) : v));
  }
  if (key === 'epochs') S.epochs = v === undefined ? o.default : v;
  else if (v === undefined) delete mine[key];
  else mine[key] = v;
  saveOpts();
  if (commit) render();
}

// ------------------------------------------------------------------ events
document.addEventListener('click', (ev) => {
  const t = ev.target.closest('[data-act]');
  if (!t || t.disabled) return;
  const fn = A[t.dataset.act];
  if (fn) { ev.preventDefault(); Promise.resolve(fn(t.dataset.arg)).catch(fail); }
});
document.addEventListener('input', (ev) => {
  const t = ev.target, k = t.dataset.input;
  if (k === 'text') { S.text = t.value; const c = document.getElementById('speak-count'); if (c) c.textContent = `${S.text.length} / 500자 · Ctrl+Enter로 바로 만들기`; }
  else if (k === 'trainName') S.trainName = t.value;
  else if (k === 'setupPath') S.setupPath = t.value;
  else if (k === 'opt') setOpt(t.dataset.arg, t.value, false);
});
document.addEventListener('change', async (ev) => {
  const t = ev.target, k = t.dataset.change;
  if (!k) return;
  if (k === 'toggleDs') return A.toggleDs(t.dataset.arg);
  if (k === 'opt') return setOpt(t.dataset.arg, t.value, true);
  if (k === 'audioFile') return uploadAudio([...t.files]);
  if (k === 'weightsFile') return uploadWeights([...t.files]);
  if (k === 'clipText' || k === 'clipInc') {
    const [ds, cid] = t.dataset.arg.split('|');
    const body = k === 'clipText' ? { text: t.value } : { include: t.checked };
    try {
      const c = await api(`/api/datasets/${ds}/clips/${cid}`, { method: 'PATCH', body });
      const list = S.clips[ds];
      list[list.findIndex((x) => x.id === cid)] = c;
      if (k === 'clipInc') render();
    } catch (e) { fail(e); }
  }
});
// Enter in a one-line field / Ctrl+Enter in a text box runs its action
document.addEventListener('keydown', (ev) => {
  const t = ev.target, act = t.dataset && t.dataset.enter;
  if (!act || ev.key !== 'Enter' || ev.isComposing) return;
  if (t.tagName === 'TEXTAREA' && !(ev.ctrlKey || ev.metaKey)) return;
  if (act === 'generate' && S.generating) return;
  ev.preventDefault();
  Promise.resolve(A[act](t.dataset.arg)).catch(fail);
});
for (const type of ['dragover', 'dragleave', 'drop']) {
  document.addEventListener(type, (ev) => {
    const zone = ev.target.closest && ev.target.closest('[data-drop]');
    if (!zone) return;
    ev.preventDefault();
    zone.classList.toggle('hot', type === 'dragover');
    if (type === 'drop') {
      const files = [...ev.dataTransfer.files];
      zone.dataset.drop === 'weights' ? uploadWeights(files) : uploadAudio(files);
    }
  });
}
// chart hover: redraw only the chart under the mouse
document.addEventListener('mousemove', (ev) => {
  const el = ev.target.closest && ev.target.closest('[data-chart]');
  const id = el && el.dataset.chart;
  if (!id) { if (S.hover) { const prev = document.querySelector(`[data-chart="${S.hover.id}"]`); S.hover = null; if (prev && CHARTS[prev.dataset.chart]) prev.innerHTML = chartSvg(prev.dataset.chart); } return; }
  const c = CHARTS[id];
  if (!c || c.pts.length < 2) return;
  const r = el.getBoundingClientRect();
  const f = Math.max(0, Math.min(1, ((ev.clientX - r.left) / r.width * 340 - 46) / (340 - 46 - 10)));
  const xs = c.pts.map((p) => p[0]), x = xs[0] + f * (xs[xs.length - 1] - xs[0]);
  let i = 0; for (let k = 1; k < xs.length; k++) if (Math.abs(xs[k] - x) < Math.abs(xs[i] - x)) i = k;
  if (S.hover && S.hover.id === id && S.hover.i === i) return;
  S.hover = { id, i };
  el.innerHTML = chartSvg(id);
});
window.addEventListener('dragover', (e) => e.preventDefault());
window.addEventListener('drop', (e) => e.preventDefault());

// ------------------------------------------------------------------ boot
(async () => {
  try { await loadAll(); } catch (e) { fail(e); }
  render();
  pollGpu();
  setInterval(pollJobs, 1000);
  setInterval(pollGpu, 3000);
})();
