'use strict';
/* 학습 스튜디오 UI · What buttons do: the A map (data-act="name") and the flows behind it. */

// ------------------------------------------------------------------ actions
const A = {
  view: (v) => { S.view = v; savePrefs(); render(); window.scrollTo(0, 0); },
  // a line in the running list: open the page where that work shows
  openJob: (id) => {
    const j = S.jobs.find((x) => x.id === id);
    if (!j) return;
    const m = j.meta || {}, e = engineById(m.engine) || {};
    const kind = e.kind || 'tts';
    if (j.kind === 'train') {
      S.view = kind;
      if (kind === 'stt') S.stt.step = 3; else if (kind === 'llm') S.llm.step = 3; else S.step = 3;
    } else if (j.kind === 'prepare') { S.view = isStt() ? 'stt' : 'tts'; if (isStt()) S.stt.step = 2; else S.step = 2; }
    else if (j.kind === 'qa') { S.view = 'llm'; S.llm.step = 2; S.llm.picked.add(m.dataset); llmLoadSamples(); }
    else if (j.kind === 'export') { S.view = 'llm'; S.llm.step = 4; }
    else if (j.kind === 'eval') S.view = 'models';
    else S.view = 'library';
    savePrefs(); render(); window.scrollTo(0, 0);
  },
  step: (n) => { S.step = Number(n); if (S.step === 2) ensureClips(); render(); },
  pickModel: (id) => { S.model = id; S.cont = null; savePrefs(); render(); },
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
      toast('GPT-SoVITS를 연결했습니다.'); render();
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
    try { await api(`/api/jobs/${S.setup.job.id}/cancel`, { method: 'POST' }); S.setup = await api('/api/setup'); render(); toast('멈췄습니다. 받은 부분은 남겨 둬서 다음에 이어서 받습니다.'); } catch (e) { fail(e); }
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
      toast(name ? `이제 ‘${name}’ 결과로 말합니다.` : '이제 마지막 결과로 말합니다.');
      render();
    } catch (e) { fail(e); }
  },
  reEval: async (mid) => {
    try { await api(`/api/models/${mid}/evaluate`, { method: 'POST' }); await refreshModels(); render(); } catch (e) { fail(e); }
  },
  playEval: (arg) => { const [mid, file] = arg.split('|'); play(`/api/models/${mid}/eval/${file}`, 'ev:' + arg); },
  toggleDs: (id) => { const p = pickedSet(); p.has(id) ? p.delete(id) : p.add(id); if (isStt()) ensureClips(); render(); },
  copySnippet: async (k) => {
    const text = (S.apiSnippets || {})[k] || '';
    try { await navigator.clipboard.writeText(text); toast('복사했습니다.'); }
    catch (e) { toast('복사하지 못했습니다. 글자를 직접 선택해서 복사해 주세요.'); }
  },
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
  filter: (f) => { if (isStt()) S.stt.filter = f; else S.filter = f; render(); },
  more: () => { S.clipLimit += 200; render(); },
  playClip: (key) => { const [ds, cid] = key.split('|'); play(`/api/datasets/${ds}/clips/${cid}/audio`, key); },
  toggleAdv: () => { S.adv = !S.adv; render(); },
  preset: (n) => { setEpochs(Number(n)); render(); },
  resetOpts: () => { const e = engineById(effEngineId()); S.opts[e.id] = {}; setEpochs(epochDefault(e)); saveOpts(); render(); },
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
  playCk: (name) => speakAndPlay(name, '안녕하세요. 학습 중간에 저장된 목소리입니다.', 'ck:' + name),
  sttReport: (mid) => { A.sttTry(mid); S.stt.showReport = true; render(); },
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
      const job = await api(`/api/jobs/${m.job_id}`);
      if (kindOf(m) === 'stt') { Object.assign(S.stt, { job, step: 3 }); S.view = 'stt'; return render(); }
      if (kindOf(m) === 'llm') { Object.assign(S.llm, { job, step: 3, model: m.engine }); S.view = 'llm'; return render(); }
      S.trainJob = job;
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
      S.picked.delete(id); S.stt.picked.delete(id); delete S.clips[id];
      S.confirm = null; await Promise.all([refreshDatasets(), refreshModels()]);
      toast((r.freed_mb >= 1 ? `지웠습니다. ${fmtMB(r.freed_mb)}를 비웠습니다.` : '지웠습니다.') + (r.models_kept ? ` 이 데이터로 만든 모델 ${r.models_kept}개는 그대로 쓸 수 있습니다.` : ''));
      render();
    } catch (e) { S.confirm = null; render(); fail(e); }
  },
  doDelete: async (mid) => {
    try {
      const r = await api(`/api/models/${mid}`, { method: 'DELETE' });
      if (S.active === mid) S.active = null;
      S.confirm = null; await refreshModels(); toast(r.freed_mb >= 1 ? `지웠습니다. ${fmtMB(r.freed_mb)}를 비웠습니다.` : '지웠습니다.'); render();
    } catch (e) { S.confirm = null; render(); fail(e); }
  },
  doTidy: async (mid) => {
    try {
      const r = await api(`/api/models/${mid}/tidy`, { method: 'POST' });
      S.confirm = null; await refreshModels(); toast(r.freed_mb >= 1 ? `정리했습니다. ${fmtMB(r.freed_mb)}를 비웠습니다.` : '정리했습니다.'); render();
    } catch (e) { S.confirm = null; render(); fail(e); }
  },
  exportModel: async (mid) => {
    toast('내보낼 파일을 묶는 중입니다…');
    try {
      const r = await api(`/api/models/${mid}/export`, { body: {} });
      toast(`내보냈습니다 (${fmtMB(r.size_mb)}). 폴더를 열었습니다: ${r.path}`);
    } catch (e) { fail(e); }
  },
  retry: (mid) => {
    const m = S.models.find((x) => x.id === mid);
    if (!m) return;
    const st = (m.report || {}).settings || {};
    const known = new Set(S.datasets.map((d) => d.id));
    if (kindOf(m) === 'llm') {
      const have = new Set(S.llm.data.map((d) => d.id));
      Object.assign(S.llm, { step: 3, job: null, name: m.name, model: m.engine, system: m.system || '', epochs: (m.options || {}).epochs ?? null,
        picked: new Set((m.datasets || []).filter((d) => have.has(d))) });
      if (m.options) { const { epochs, ...rest } = m.options; S.opts[m.engine] = rest; saveOpts(); }
      S.view = 'llm'; S.adv = true; return render();
    }
    if (kindOf(m) === 'stt') {
      Object.assign(S.stt, { step: 3, job: null, name: m.name, epochs: (m.options || {}).epochs || S.stt.epochs,
        picked: new Set((m.datasets || []).filter((d) => known.has(d))) });
      if (m.options) { const { epochs, ...rest } = m.options; S.opts.whisper = rest; saveOpts(); }
      S.view = 'stt'; S.adv = true; ensureClips(); return render();
    }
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
      if (kindOf(r.model) === 'stt') { Object.assign(S.stt, { job: r.job, step: 3 }); S.view = 'stt'; }
      else if (kindOf(r.model) === 'llm') { Object.assign(S.llm, { job: r.job, step: 3, model: r.model.engine }); S.view = 'llm'; }
      else Object.assign(S, { view: 'tts', step: 3, model: r.model.engine, trainJob: r.job });
      toast('마지막으로 저장한 지점부터 이어서 학습합니다.'); render();
    } catch (e) { fail(e); }
  },
  reveal: async () => { try { const r = await api(`/api/models/${S.active}/reveal`, { method: 'POST' }); toast('폴더를 열었습니다: ' + r.path); } catch (e) { fail(e); } },
  scrollTo: (id) => { const el = document.getElementById(id); if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' }); },
  // 모델 받기: one button per model
  prepAsk: (eid) => { S.confirm = { id: eid, what: 'prep' }; render(); },
  prepGo: async (eid) => {
    try {
      const r = await api(`/api/engines/${eid}/prepare`, { method: 'POST' });
      S.confirm = null;
      if (eid === 'whisper') S.stt.install = r.jobs[0];
      if (eid === 'gpt_sovits') S.setup = await api('/api/setup');
      await Promise.all([refreshModelFiles(), refreshEnvs()]);
      render();
    } catch (e) { S.confirm = null; render(); fail(e); }
  },
  prepStop: async (eid) => {
    const e = engineById(eid), pr = prepOf(e);
    try {
      for (const x of pr.parts) if (live(x.job)) await api(`/api/jobs/${x.job.id}/cancel`, { method: 'POST' });
      if (eid === 'gpt_sovits') S.setup = await api('/api/setup');
      await Promise.all([refreshModelFiles(), refreshEnvs()]);
      toast('멈췄습니다. 받은 부분은 남겨 둬서 다음에 이어서 합니다.'); render();
    } catch (err) { fail(err); }
  },
  useEngine: (eid) => {
    const e = engineById(eid);
    if (e.kind === 'stt') { S.view = 'stt'; render(); return; }
    if (e.kind === 'llm') { S.view = 'llm'; S.llm.model = eid; if (!S.llm.job && S.llm.step > 1) S.llm.step = 1; render(); return; }
    Object.assign(S, { view: 'tts', model: eid, cont: null });
    if (!S.trainJob) S.step = 1;
    render();
  },
  gsvLink: () => { S.gsvLink = !S.gsvLink; render(); },
  envAsk: (id) => { S.confirm = { id, what: 'envget' }; render(); },
  envAskDelete: (id) => { S.confirm = { id, what: 'envdel' }; render(); },
  envGet: async (id) => {
    try { await api(`/api/envs/${id}/install`, { method: 'POST' }); S.confirm = null; await refreshEnvs(); render(); } catch (e) { S.confirm = null; render(); fail(e); }
  },
  envStop: async (jid) => {
    try { await api(`/api/jobs/${jid}/cancel`, { method: 'POST' }); await refreshEnvs(); toast('멈췄습니다. 다시 누르면 이어서 설치합니다.'); render(); } catch (e) { fail(e); }
  },
  envDelete: async (id) => {
    try {
      const r = await api(`/api/envs/${id}`, { method: 'DELETE' }); S.confirm = null;
      await refreshEnvs(); S.engines = await api('/api/engines');
      toast(r.freed_mb >= 1 ? `지웠습니다. ${fmtMB(r.freed_mb)}를 비웠습니다.` : '지웠습니다.'); render();
    } catch (e) { S.confirm = null; render(); fail(e); }
  },
  mfAsk: (eid) => { S.confirm = { id: eid, what: 'mfget' }; render(); },
  mfAskDelete: (eid) => { S.confirm = { id: eid, what: 'mfdel' }; render(); },

  mfGet: async (eid) => {
    try { await api(`/api/model-files/${eid}/download`, { method: 'POST' }); S.confirm = null; await refreshModelFiles(); render(); } catch (e) { S.confirm = null; render(); fail(e); }
  },
  mfStop: async (jid) => {
    try { await api(`/api/jobs/${jid}/cancel`, { method: 'POST' }); await refreshModelFiles(); toast('멈췄습니다. 받은 부분은 남겨 둬서 다음에 이어 받습니다.'); render(); } catch (e) { fail(e); }
  },
  mfDelete: async (eid) => {
    try { const r = await api(`/api/model-files/${eid}`, { method: 'DELETE' }); S.confirm = null; await refreshModelFiles(); S.engines = await api('/api/engines'); toast(r.freed_mb >= 1 ? `지웠습니다. ${fmtMB(r.freed_mb)}를 비웠습니다.` : '지웠습니다.'); render(); }
    catch (e) { S.confirm = null; render(); fail(e); }
  },
  mfReveal: async (eid) => { try { const r = await api(`/api/model-files/${eid}/reveal`, { method: 'POST' }); toast('폴더를 열었습니다: ' + r.path); } catch (e) { fail(e); } },
  saveSettings: async () => {
    const v = (id) => document.getElementById(id).value.trim();
    try {
      S.settings = await api('/api/settings', { method: 'PUT', body: {
        whisper_model: v('set-whisper'), language: v('set-lang'),
        engines: { gpt_sovits: { path: v('set-sovits'), python: v('set-sovits-py') } },
      } });
      S.engines = await api('/api/engines');
      toast('저장했습니다');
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
    toast('준비됐습니다. 문장을 입력해서 들어 보세요.');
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
    if (r.skipped.length) toast(`소리 파일이 아니라서 뺐습니다: ${r.skipped.join(', ')}`);
    await refreshDatasets();
    if (r.dataset.files.length) { pickedSet().add(ds.id); S.showUpload = false; }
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
    if (!r.model) toast('불러올 수 있는 가중치 파일이 없었습니다');
  } catch (e) { fail(e); }
  S.custom.uploading = false; render();
}
