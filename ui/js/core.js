'use strict';
/* 학습 스튜디오 UI · Helpers, icons, state and small lookups shared by every other file. */

// ------------------------------------------------------------------ helpers
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmtLen = (sec) => {
  sec = Math.round(sec || 0);
  if (sec < 60) return `${sec}초`;
  const m = Math.round(sec / 60);
  return m >= 60 ? `${Math.floor(m / 60)}시간${m % 60 ? ' ' + (m % 60) + '분' : ''}` : `${m}분`;
};
const fmtEta = (s) => (s == null ? '남은 시간 계산 중' : s < 60 ? '1분 안에 끝납니다' : `남은 시간 약 ${Math.ceil(s / 60)}분`);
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
  download: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4v11M7 10l5 5 5-5"/><path d="M5 20h14"/></svg>',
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
  active: null, text: '안녕하세요. 제 목소리로 만든 첫 번째 문장입니다.', speed: 1.0, result: null, generating: false,
  playing: null, cache: {}, showReport: false, hover: null,
  cont: null, evalJobs: {}, confirm: null,   // cont: model id we continue training from
  clean: { vocals: false, dereverb: false },   // recording cleanup before preparing (needs GPT-SoVITS)
  setup: null, setupFound: null, setupAsk: false, setupPath: '',   // first-run checks (/api/setup)
  opts: {},                                  // engine id -> {setting key: value} changed under 고급 설정 (kept in settings.json)
  jobs: [],                                  // everything queued or running, for the list under the menu
  // STT tab: its own steps, data choice and training, sharing datasets and clips with TTS
  stt: { step: 1, picked: new Set(), name: '', epochs: 5, job: null, install: null, active: null,
    hot: '', busy: false, tries: [], showReport: false, filter: 'all' },
  // LLM tab: text data of its own (conversations, Q&A sheets), training, chat and export
  llmAdd: { source: 'hub', where: '', name: '', res: null, busy: false },
  llm: { step: 1, model: 'qwen3_4b', data: [], picked: new Set(), samples: {}, limit: {}, uploading: false,
    name: '', system: '', epochs: null, job: null, active: null, ck: null, chat: [], msg: '', busy: false,
    compare: false, temp: 0.7, showReport: false, gguf: {}, ollamaBusy: false },
};
// what the window remembers between launches: the server keeps it, the window's own storage does not last
let prefsT;
function savePrefs() {
  clearTimeout(prefsT);
  prefsT = setTimeout(() => api('/api/settings/ui', { method: 'PUT', body: {
    view: S.view, tts_model: S.model === CUSTOM ? null : S.model, llm_model: S.llm.model, opts: S.opts } }).catch(() => {}), 400);
}
function applyPrefs(ui) {
  ui = ui || {};
  let old = null;   // 고급 설정 saved by earlier versions in the window's storage
  try { old = JSON.parse(localStorage.getItem('trainOpts') || 'null'); } catch (e) { /* none */ }
  S.opts = ui.opts || old || {};
  const has = (id) => id && S.engines.some((e) => e.id === id);
  if (['home', 'llm', 'stt', 'tts', 'library', 'models', 'settings'].includes(ui.view)) S.view = ui.view;
  if (has(ui.tts_model)) S.model = ui.tts_model;
  if (has(ui.llm_model)) S.llm.model = ui.llm_model;
}
const saveOpts = savePrefs;
const engOpts = (id) => (S.opts[id] = S.opts[id] || {});
const player = new Audio();
player.onended = () => { S.playing = null; render(); };

const engineById = (id) => S.engines.find((e) => e.id === id);
const isStt = () => S.view === 'stt';
const isLlm = () => S.view === 'llm';
const kindOf = (m) => (m && m.kind) || 'tts';
const ttsEngines = () => S.engines.filter((e) => (e.kind || 'tts') === 'tts');
const effEngineId = () => (isStt() ? 'whisper' : isLlm() ? S.llm.model : S.model === CUSTOM ? (S.custom.model && S.custom.model.arch) || '' : S.model);
// the data picked on the page in front (TTS and STT each keep their own choice)
const pickedSet = () => (isStt() ? S.stt.picked : S.picked);
const pickedDs = () => S.datasets.filter((d) => pickedSet().has(d.id));
// training rounds: each tab remembers its own
const curEpochs = () => (isStt() ? S.stt.epochs : isLlm() ? S.llm.epochs : S.epochs);
const setEpochs = (n) => { if (isStt()) S.stt.epochs = n; else if (isLlm()) S.llm.epochs = n; else S.epochs = n; };
const dsLen = (d) => (d.status === 'prepared' ? d.used_sec : d.raw_sec);
