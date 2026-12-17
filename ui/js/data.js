'use strict';
/* 학습 스튜디오 UI · Loading from the server and polling running jobs. */

// ------------------------------------------------------------------ data
async function loadAll() {
  const [engines, datasets, models, settings] = await Promise.all([
    api('/api/engines'), api('/api/datasets'), api('/api/models'), api('/api/settings'),
  ]);
  Object.assign(S, { engines, datasets, models, settings });
  S.setup = await api('/api/setup').catch(() => S.setup);
  await Promise.all([refreshModelFiles(), refreshEnvs(), refreshLlmData()]).catch(() => {});
  if (!S.booted) applyPrefs(settings.ui);
  // first run with nothing usable yet: start on the page that says what to set up
  if (!S.booted && S.setup && S.setup.checks.some((c) => c.state === 'todo') && !models.length) S.view = 'home';
  S.booted = true;
  if (!S.model) {
    const ready = engines.find((e) => e.ready && e.id !== 'demo' && (e.kind || 'tts') === 'tts');
    S.model = (ready || engineById('demo') || engines[0]).id;
  }
  for (const d of datasets) if (d.status === 'preparing' && d.prepare_job) S.prepJobs[d.id] = { id: d.prepare_job };
  // a training still running (the window was reloaded): show its progress again
  for (const running of models.filter((m) => m.status === 'training' && m.job_id)) {
    const stt = kindOf(running) === 'stt', llm = kindOf(running) === 'llm';
    if (stt ? S.stt.job : llm ? S.llm.job : S.trainJob) continue;
    const job = await api(`/api/jobs/${running.job_id}`).catch(() => null);
    if (!job || !['queued', 'running', 'paused'].includes(job.status)) continue;
    if (stt) Object.assign(S.stt, { job, step: 3 });
    else if (llm) Object.assign(S.llm, { job, step: 3, model: running.engine });
    else Object.assign(S, { trainJob: job, step: 3, model: running.engine });
  }
  if (!S.stt.install) S.stt.install = (await api('/api/jobs').catch(() => [])).find((j) => j.kind === 'install' && !(j.meta || {}).engine && !(j.meta || {}).tool && ['queued', 'running'].includes(j.status)) || null;
}
async function refreshModelFiles() { S.mfiles = await api('/api/model-files'); }
async function refreshEnvs() { S.envs = await api('/api/envs'); }
async function refreshDatasets() { S.datasets = await api('/api/datasets'); }
async function refreshModels() { S.models = await api('/api/models'); }
async function refreshLlmData() { S.llm.data = await api('/api/llm/data'); }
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
      if (job.status === 'done') { await loadClips(dsId); toast('정리가 끝났습니다. 노란색 표시만 확인해 주세요.'); }
      else toast(job.error || '정리하지 못했습니다');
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
  const sj = S.stt.job;
  if (sj && ['queued', 'running', 'paused'].includes(sj.status)) {
    const job = await api(`/api/jobs/${sj.id}`).catch(() => null);
    if (job) {
      S.stt.job = job;
      changed = true;
      if (['done', 'failed', 'canceled'].includes(job.status)) {
        await refreshModels();
        setTimeout(async () => { await refreshModels().catch(() => {}); render(); }, 1500);
      }
    }
  }
  const lj = S.llm.job;
  if (lj && ['queued', 'running', 'paused'].includes(lj.status)) {
    const job = await api(`/api/jobs/${lj.id}`).catch(() => null);
    if (job) {
      S.llm.job = job;
      changed = true;
      if (['done', 'failed', 'canceled'].includes(job.status)) {
        await Promise.all([refreshModels(), refreshLlmData()]);
        setTimeout(async () => { await refreshModels().catch(() => {}); render(); }, 1500);
      }
    }
  }
  for (const m of S.models) {   // GGUF exports: one job per model
    const gid = m.gguf_job;
    const known = S.llm.gguf[m.id];
    if (!gid || (known && known.id === gid && !['queued', 'running', 'paused'].includes(known.status))) continue;
    const job = await api(`/api/jobs/${gid}`).catch(() => null);
    if (!job) continue;
    S.llm.gguf[m.id] = job;
    changed = true;
    if (job.status === 'done') { await refreshModels(); toast('GGUF 파일을 만들었습니다.'); }
    else if (job.status === 'failed') toast(job.error || 'GGUF 파일을 만들지 못했습니다');
  }
  for (const d of S.llm.data || []) {   // documents: question-answer pairs being written
    const j = d.qa_job;
    if (!j || !['queued', 'running', 'paused'].includes(j.status)) continue;
    const job = await api(`/api/jobs/${j.id}`).catch(() => null);
    if (!job) continue;
    d.qa_job = job;
    changed = true;
    if (!['queued', 'running', 'paused'].includes(job.status)) {
      await refreshLlmData();
      delete S.llm.samples[d.id];
      if (S.llm.step === 2) await llmLoadSamples();
      if (job.status === 'done') toast(`‘${d.name}’ 문서로 문답을 만들었습니다. 미리 보기에서 확인해 주세요.`);
      else if (job.status === 'failed') toast(job.error || '문답을 만들지 못했습니다');
    }
  }
  const ij = S.stt.install;
  if (ij && ['queued', 'running'].includes(ij.status)) {
    const job = await api(`/api/jobs/${ij.id}`).catch(() => null);
    if (job) {
      S.stt.install = job;
      changed = true;
      if (job.status === 'done') { S.engines = await api('/api/engines'); toast('학습 도구를 설치했습니다. 이제 받아쓰기 모델을 학습할 수 있습니다.'); }
      else if (job.status === 'failed') toast(job.error || '설치하지 못했습니다');
    }
  }
  if ((S.mfiles || []).some((f) => f.job)) {
    const was = S.mfiles.filter((f) => f.job).map((f) => f.job.id);
    await refreshModelFiles().catch(() => {});
    changed = true;
    for (const id of was) {
      if (S.mfiles.some((f) => f.job && f.job.id === id)) continue;
      const job = await api(`/api/jobs/${id}`).catch(() => null);
      if (!job) continue;
      if (job.status === 'done') { toast(`${job.title.replace('모델 파일 받기: ', '')} 파일을 모두 받았습니다.`); S.engines = await api('/api/engines'); }
      else if (job.status === 'failed') toast(job.error || '받지 못했습니다. 다시 누르면 이어서 받습니다.');
    }
  }
  if ((S.envs || []).some((v) => v.job)) {
    const was = S.envs.filter((v) => v.job).map((v) => v.job.id);
    await refreshEnvs().catch(() => {});
    changed = true;
    for (const id of was) {
      if (S.envs.some((v) => v.job && v.job.id === id)) continue;
      const job = await api(`/api/jobs/${id}`).catch(() => null);
      if (!job) continue;
      if (job.status === 'done') { toast(`${job.title.replace('실행 도구 설치: ', '')}를 설치했습니다.`); S.engines = await api('/api/engines'); }
      else if (job.status === 'failed') toast(job.error || '설치하지 못했습니다. 다시 누르면 이어서 설치합니다.');
    }
  }
  if (S.setup && S.setup.job) {
    const was = S.setup.job;
    S.setup = await api('/api/setup').catch(() => S.setup);
    changed = true;
    if (!S.setup.job) {
      const job = await api(`/api/jobs/${was.id}`).catch(() => null);
      await loadAll();
      if (job && job.status === 'done') toast('GPT-SoVITS를 설치했습니다. 이제 학습할 수 있습니다.');
      else if (job && job.status === 'failed') toast(job.error || '설치하지 못했습니다');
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
// the list of running work under the menu
async function pollRuns() {
  const list = await api('/api/jobs?active=1').catch(() => null);
  if (!list) return;
  const same = JSON.stringify(list) === JSON.stringify(S.jobs);
  S.jobs = list;
  const box = document.getElementById('runs');
  if (box && !same) box.innerHTML = runsBox();
}
async function pollGpu() {
  try { S.gpu = (await api('/api/system')).gpu; } catch (e) { S.gpu = null; }
  const box = document.getElementById('gpu');
  if (box) box.innerHTML = gpuBox();
}
