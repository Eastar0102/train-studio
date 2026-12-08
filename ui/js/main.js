'use strict';
/* 학습 스튜디오 UI · render(), input handling and boot. Loaded last. */

function render() {
  // keep focus and caret across redraws
  const a = document.activeElement;
  const focusId = a && a.id;
  const sel = a && 'selectionStart' in a ? [a.selectionStart, a.selectionEnd] : null;
  const page = { tts: ttsPage, models: modelsPage, settings: settingsPage, home: homePage, library: libraryPage,
    llm: llmPage,
    stt: sttPage }[S.view]();
  document.getElementById('app').innerHTML = `<div class="shell">${sidebar()}<main>${page}</main></div>`;
  const j = isStt() ? S.stt.job : isLlm() ? S.llm.job : S.trainJob;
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
  if (key === 'epochs') setEpochs(v === undefined ? o.default : v);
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
  else if (k === 'sttName') S.stt.name = t.value;
  else if (k === 'sttHot') S.stt.hot = t.value;
  else if (k === 'llmName') S.llm.name = t.value;
  else if (k === 'llmSystem') S.llm.system = t.value;
  else if (k === 'llmMsg') S.llm.msg = t.value;
  else if (k === 'llmAddWhere') S.llmAdd.where = t.value;
  else if (k === 'llmAddName') S.llmAdd.name = t.value;
  else if (k === 'opt') setOpt(t.dataset.arg, t.value, false);
});
document.addEventListener('change', async (ev) => {
  const t = ev.target, k = t.dataset.change;
  if (!k) return;
  if (k === 'toggleDs') return A.toggleDs(t.dataset.arg);
  if (k === 'opt') return setOpt(t.dataset.arg, t.value, true);
  if (k === 'audioFile') return uploadAudio([...t.files]);
  if (k === 'weightsFile') return uploadWeights([...t.files]);
  if (k === 'sttFile') { const f = [...t.files]; t.value = ''; return sttTranscribe(f); }
  if (k === 'llmFile') { const f = [...t.files]; t.value = ''; return llmUpload(f, t.dataset.arg); }
  if (k === 'llmToggleDs') { const s = S.llm.picked; if (t.checked) s.add(t.dataset.arg); else s.delete(t.dataset.arg); return render(); }
  if (k === 'llmCompare') { S.llm.compare = t.checked; return render(); }
  if (k === 'llmMask') {
    try { llmSetDs(await api(`/api/llm/data/${t.dataset.arg}`, { method: 'PATCH', body: { mask: t.checked } })); await llmLoadSamples(true); } catch (e) { fail(e); }
    return;
  }
  if (k === 'llmInc') {
    const [did, sid] = t.dataset.arg.split('|');
    try {
      const r = await api(`/api/llm/data/${did}/samples/${sid}`, { method: 'PATCH', body: { include: t.checked } });
      const list = S.llm.samples[did] || [];
      list[list.findIndex((x) => x.id === sid)] = r.sample;
      llmSetDs(r.dataset); render();
    } catch (e) { fail(e); }
    return;
  }
  if (k === 'clipText' || k === 'clipInc' || k === 'clipChk') {
    const [ds, cid] = t.dataset.arg.split('|');
    const body = k === 'clipText' ? { text: t.value } : k === 'clipChk' ? { checked: t.checked } : { include: t.checked };
    try {
      const c = await api(`/api/datasets/${ds}/clips/${cid}`, { method: 'PATCH', body });
      const list = S.clips[ds];
      list[list.findIndex((x) => x.id === cid)] = c;
      if (k !== 'clipText' || isStt()) render();
    } catch (e) { fail(e); }
  }
});
// Esc closes the ‘지울까요?’ question that is open
document.addEventListener('keydown', (ev) => {
  if (ev.key !== 'Escape' || !S.confirm || ev.isComposing) return;
  S.confirm = null;
  render();
});
// Enter in a one-line field / Ctrl+Enter in a text box runs its action
document.addEventListener('keydown', (ev) => {
  const t = ev.target, act = t.dataset && t.dataset.enter;
  if (!act || ev.key !== 'Enter' || ev.isComposing) return;
  if (t.tagName === 'TEXTAREA' && (t.dataset.plain ? ev.shiftKey : !(ev.ctrlKey || ev.metaKey))) return;   // chat boxes send on Enter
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
      const k = zone.dataset.drop;
      if (k.startsWith('llm')) llmUpload(files, k);
      else ({ weights: uploadWeights, stt: sttTranscribe }[k] || uploadAudio)(files);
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
// <details> boxes would close on every redraw: remember which are open
document.addEventListener('toggle', (ev) => { if (ev.target.classList && ev.target.classList.contains('apibox')) S.showApi = ev.target.open; }, true);
window.addEventListener('dragover', (e) => e.preventDefault());
window.addEventListener('drop', (e) => e.preventDefault());

// ------------------------------------------------------------------ boot
(async () => {
  try { await loadAll(); } catch (e) { fail(e); }
  render();
  pollGpu(); pollRuns();
  setInterval(pollJobs, 1000);
  setInterval(pollRuns, 2000);
  setInterval(pollGpu, 3000);
})();
