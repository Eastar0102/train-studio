'use strict';
/* 학습 스튜디오 UI · 내 모델, first-run setup, 설정, 홈. */

const fmtMB = (mb) => (mb == null ? '' : mb >= 1024 ? `${(mb / 1024).toFixed(1)}GB` : `${mb}MB`);

const canResume = (engineId) => !!(engineById(engineId) || {}).can_resume;
const resumeBtn = (j) => (j.meta && j.meta.model_id && canResume(j.meta.engine)
  ? `<button class="btn primary" data-act="resume" data-arg="${j.meta.model_id}" title="마지막으로 저장한 지점부터 다시 시작해요">멈춘 곳부터 이어 하기</button>` : '');

function modelsPage() {
  const total = S.models.reduce((a, m) => a + (m.size_mb || 0), 0);
  const rows = S.models.map((m) => {
    const st = { ready: ['ok', '사용 가능'], training: ['run', '학습 중'], failed: ['bad', '실패'], canceled: ['', '중단됨'], interrupted: ['warn', '중간에 꺼짐'] }[m.status] || ['', m.status];
    const stt = kindOf(m) === 'stt';
    const src = stt ? '받아쓰기 (STT)' : { train: '학습한 모델', clone: '빠른 복제', imported: '불러온 가중치' }[m.source] || m.source;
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
      ${stt && m.for_prep ? '<span class="pill ok">데이터 정리에 씀</span>' : ''}
      ${m.report ? `<button class="btn ghost sm" data-act="${stt ? 'sttReport' : 'report'}" data-arg="${m.id}">학습 결과</button>` : ''}
      ${retryable && canResume(m.engine) ? `<button class="btn sm primary" data-act="resume" data-arg="${m.id}" title="마지막으로 저장한 지점부터 다시 시작해요">멈춘 곳부터 이어 하기</button>` : ''}
      ${retryable ? `<button class="btn ${canResume(m.engine) ? 'ghost ' : ''}sm" data-act="retry" data-arg="${m.id}">${canResume(m.engine) ? '처음부터 다시' : '다시 학습'}</button>` : ''}
      ${canTidy ? `<button class="btn ghost sm" data-act="askTidy" data-arg="${m.id}" title="쓰지 않는 중간 결과를 지워 공간을 확보해요">정리</button>` : ''}
      ${m.status === 'ready' && m.engine === 'gpt_sovits' && m.source !== 'imported' ? `<button class="btn ghost sm" data-act="exportModel" data-arg="${m.id}">내보내기</button>` : ''}
      ${m.status === 'ready' && m.source !== 'imported' ? `<button class="btn sm" data-act="${stt ? 'sttTry' : 'toTry'}" data-arg="${m.id}">써보기</button>` : ''}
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
    <div class="checks lamps">${rows}</div>${todo || st.job ? gsvSetup() : ''}</section>`;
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

// ------------------------------------------------------------------ model files for engines not connected yet
// one engine's downloaded model files: progress, confirm before download or delete, state.
// live: the engine is connected (otherwise the files are only kept for a later update)
const gbOf = (mb) => `${(mb / 1024).toFixed(2)}GB`;
function mfileBody(f, live) {
  const j = f.job;
  if (j) {
    const pct = Math.floor(j.pct || 0);
    return `<div class="setup-run"><div class="row" style="justify-content:space-between"><b>${j.status === 'queued' ? '순서 기다리는 중' : `받는 중 ${pct}%`}</b><span class="small">${esc(j.stage || '')}</span></div>
      <div class="bar mid" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100" aria-label="${esc(f.name)} 받는 중"><i style="width:${pct}%"></i></div>
      <div class="row" style="justify-content:space-between"><span class="small">멈추거나 앱을 닫아도 받은 부분은 남아서 다음에 이어 받아요.</span>
        <button class="btn sm" data-act="mfStop" data-arg="${j.id}">멈추기</button></div></div>`;
  }
  if (S.confirm && S.confirm.id === f.id && S.confirm.what === 'mfdel') {
    return `<div class="note warnnote"><span>받아 둔 ${esc(f.name)} 파일(${gbOf(f.size_mb)})을 지울까요? 되돌릴 수 없고, 다시 쓰려면 처음부터 받아야 해요.${live ? ' 지우면 이 모델로 학습하거나 말할 수 없어요.' : ''}</span>
      <span class="row"><button class="btn sm danger" data-act="mfDelete" data-arg="${f.id}">지우기</button><button class="btn ghost sm" data-act="cancelConfirm">취소</button></span></div>`;
  }
  if (S.confirm && S.confirm.id === f.id && S.confirm.what === 'mfget') {
    return `<div class="note warnnote"><span><b>${esc(f.repo)}</b>에서 약 <b>${f.gb}GB</b>를 <b class="path">${esc(f.folder)}</b>에 받아요. ${esc(f.about)}
      라이선스는 <b>${esc(f.license)}</b>예요.${f.commercial ? '' : ' 개인 용도나 연구에만 쓸 수 있고, 돈을 받는 일에는 쓸 수 없어요.'}
      ${live ? '' : '지금은 받아 두기만 하고, 학습과 말하기는 다음 업데이트에서 연결해요.'}</span>
      <span class="row"><button class="btn primary sm" data-act="mfGet" data-arg="${f.id}">받기 시작</button><button class="btn ghost sm" data-act="cancelConfirm">취소</button></span></div>`;
  }
  if (f.state === 'ready') {
    return `<div class="row"><span class="pill ok">받아 둠 · ${gbOf(f.size_mb)}</span><span class="small">파일 ${f.files.length}개</span>
      <span style="flex:1"></span><button class="btn ghost sm" data-act="mfReveal" data-arg="${f.id}">폴더 열기</button>
      <button class="btn ghost sm" style="color:var(--bad)" data-act="mfAskDelete" data-arg="${f.id}">지우기</button></div>`;
  }
  if (f.state === 'partial') {
    return `<div class="row"><span class="pill warn">받다 멈춤 · ${gbOf(f.size_mb)}</span>
      <span style="flex:1"></span><button class="btn sm primary" data-act="mfGet" data-arg="${f.id}">이어 받기</button>
      <button class="btn ghost sm" style="color:var(--bad)" data-act="mfAskDelete" data-arg="${f.id}">지우기</button></div>`;
  }
  return `<div class="row"><span class="small">아직 받지 않았어요</span><span style="flex:1"></span>
    <button class="btn sm ${live ? 'primary' : ''}" data-act="mfAsk" data-arg="${f.id}">내려받기 (약 ${f.gb}GB)</button></div>`;
}

// one engine's own Python environment (its packages): install, progress, remove
function envBody(v) {
  const j = v.job;
  if (j) {
    const pct = Math.floor(j.pct || 0);
    return `<div class="setup-run"><div class="row" style="justify-content:space-between"><b>${j.status === 'queued' ? '순서 기다리는 중' : `설치하는 중 ${pct}%`}</b><span class="small">${esc(j.stage || '')}</span></div>
      <div class="bar mid" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100" aria-label="${esc(v.name)} 설치하는 중"><i style="width:${pct}%"></i></div>
      <div class="row" style="justify-content:space-between"><span class="small">멈춰도 받은 부분은 남아서 다음에 이어서 설치해요.</span>
        <button class="btn sm" data-act="envStop" data-arg="${j.id}">멈추기</button></div></div>`;
  }
  if (S.confirm && S.confirm.id === v.id && S.confirm.what === 'envdel') {
    return `<div class="note warnnote"><span>${esc(v.name)}를 지울까요? 다시 쓰려면 처음부터 설치해야 해요. 학습한 모델은 지워지지 않아요.</span>
      <span class="row"><button class="btn sm danger" data-act="envDelete" data-arg="${v.id}">지우기</button><button class="btn ghost sm" data-act="cancelConfirm">취소</button></span></div>`;
  }
  if (S.confirm && S.confirm.id === v.id && S.confirm.what === 'envget') {
    return `<div class="note warnnote"><span>이 모델만 쓰는 파이썬 환경을 <b class="path">${esc(v.folder)}</b>에 만들고 약 <b>${v.gb}GB</b>를 받아서 설치해요
      (${v.packages.map(esc).join(', ')}). 앱이나 다른 모델의 환경은 건드리지 않아요. 인터넷 속도에 따라 10~30분 걸려요.</span>
      <span class="row"><button class="btn primary sm" data-act="envGet" data-arg="${v.id}">설치 시작</button><button class="btn ghost sm" data-act="cancelConfirm">취소</button></span></div>`;
  }
  if (v.state === 'ready') {
    return `<div class="row"><span class="pill ok">설치됨</span><span style="flex:1"></span>
      <button class="btn ghost sm" style="color:var(--bad)" data-act="envAskDelete" data-arg="${v.id}">지우기</button></div>`;
  }
  return `<div class="row"><span class="small">${v.state === 'partial' ? '설치하다 멈췄어요' : '아직 설치하지 않았어요'}</span><span style="flex:1"></span>
    <button class="btn sm primary" data-act="envAsk" data-arg="${v.id}">${v.state === 'partial' ? '이어서 설치' : `설치 (약 ${v.gb}GB)`}</button></div>`;
}

// what a connected engine needs on this PC (docs/ENGINES.md ① and ②), each with its own button
function partsBox(e) {
  const f = e.files && (S.mfiles || []).find((x) => x.id === e.files);
  const v = e.env && (S.envs || []).find((x) => x.id === e.env);
  const part = (n, title, sub, body) => `<div class="part"><div class="row" style="gap:8px"><span class="num">${n}</span><b>${title}</b><span class="small">${sub}</span></div>${body}</div>`;
  let n = 0;
  return `<div class="parts">${f ? part(++n, '모델 파일', `${esc(f.repo)} · ${esc(f.license)}`, mfileBody(f, true)) : ''}
    ${v ? part(++n, '실행 도구', '이 모델 전용 파이썬 환경', envBody(v)) : ''}</div>`;
}

function modelFilesCard() {
  const list = (S.mfiles || []).filter((f) => (engineById(f.id) || {}).planned);
  if (!list.length) return '';
  const rows = list.map((f) => {
    const lic = `<span class="pill ${f.commercial ? 'ok' : 'warn'}" title="${esc(f.license)}">${f.commercial ? '상업 이용 가능' : '비상업용'}</span>`;
    const e = engineById(f.id) || {};
    return `<div class="mfile" id="mf-${f.id}"><div class="row" style="gap:8px;flex-wrap:wrap"><b>${esc(f.name)}</b><span class="tag">${(e.kind || 'tts').toUpperCase()}</span>${lic}</div>
      ${e.desc ? `<span class="small">${esc(e.desc)}</span>` : ''}<span class="small">${esc(f.repo)} · ${esc(f.license)}</span>${mfileBody(f, false)}</div>`;
  }).join('');
  const total = list.reduce((a, f) => a + (f.size_mb || 0), 0);
  return `<section class="card" id="set-soon"><h2>곧 연결할 모델</h2>
    <p class="sub" style="margin:0">아직 학습과 말하기를 연결하지 않은 모델이에요. 공식 파일을 미리 받아 두면 연결된 뒤 바로 쓸 수 있어요. 받기만 하고 파일을 열거나 실행하지는 않아요.${total ? ` 지금 ${fmtMB(total)}를 쓰고 있어요.` : ''}</p>
    ${rows}</section>`;
}

// connected engines, grouped by what they do; each says what to do when it is not usable yet
const KIND = { tts: ['음성 합성 (TTS)', '문장을 목소리로 읽어 주는 모델이에요.'], stt: ['음성 인식 (STT)', '말을 글자로 받아쓰는 모델이에요.'] };
function engineRow(e) {
  let pill = ['ok', '사용 가능'], action = '';
  if (!e.ready && e.id === 'gpt_sovits') {
    pill = ['warn', '연결 필요'];
    action = '<button class="btn ghost sm" data-act="scrollTo" data-arg="set-gsv">연결하러 가기</button>';
  } else if (!e.ready && e.kind === 'stt') {
    const j = S.stt.install, busy = j && ['queued', 'running'].includes(j.status);
    pill = ['warn', busy ? '설치 중' : '학습 도구 필요'];
    action = busy ? '' : '<button class="btn ghost sm" data-act="sttInstall">학습 도구 설치</button>';
  } else if (!e.ready && (e.files || e.env)) pill = ['warn', '준비 필요'];
  else if (!e.ready) pill = ['', '준비 안 됨'];
  return `<div class="listrow"><span style="flex:1;display:flex;flex-direction:column;gap:4px">
      <span class="row" style="gap:8px;flex-wrap:wrap"><b>${esc(e.name)}</b>${e.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</span>
      <span class="small">${esc(e.desc)}</span>
      <span class="small">${esc(e.note)}${e.license ? ' · 라이선스: ' + esc(e.license) : ''}</span>
      ${e.files || e.env ? partsBox(e) : ''}</span>
    ${action}<span class="pill ${pill[0]}">${pill[1]}</span></div>`;
}

function settingsPage() {
  const s = S.settings || { engines: { gpt_sovits: {} } };
  const g = s.engines.gpt_sovits || {};
  const groups = Object.entries(KIND).map(([kind, [title, about]]) => {
    const list = S.engines.filter((e) => !e.planned && (e.kind || 'tts') === kind);
    return list.length ? `<div class="enggroup"><h3>${title}</h3><p class="small" style="margin:0">${about}</p>${list.map(engineRow).join('')}</div>` : '';
  }).join('');
  return `<div><h1>설정</h1><p class="lead">대부분은 그대로 두면 돼요.</p></div>
    ${setupCard('settings')}
    <section class="card"><h2>모델 엔진</h2><p class="sub" style="margin:0">지금 학습하고 쓸 수 있는 엔진이에요. 아직 연결하지 않은 모델은 아래 ‘곧 연결할 모델’에 있어요.</p>${groups}</section>
    <section class="card" id="set-gsv"><h2>GPT-SoVITS 연결 <span class="small">(TTS)</span></h2>
      <p class="sub" style="margin:0">GPT-SoVITS를 설치한 폴더(api_v2.py가 있는 곳)를 알려 주면 빠른 복제와 학습을 쓸 수 있어요. 통합 패키지라면 그 안의 runtime 폴더를 자동으로 써요.</p>
      <div class="form"><label>설치 폴더<input class="field" style="height:40px" id="set-sovits" value="${esc(g.path)}" placeholder="예: C:\GPT-SoVITS"></label>
        <label>파이썬 경로 (비워 두면 자동)<input class="field" style="height:40px" id="set-sovits-py" value="${esc(g.python)}" placeholder="자동"></label></div></section>
    <section class="card"><h2>받아쓰기 <span class="small">(데이터 정리 · STT)</span></h2>
      <p class="sub" style="margin:0">녹음을 문장으로 자르고 받아쓸 때 쓰는 모델과 언어예요. STT 탭에서 학습한 모델로 바꿀 수도 있어요.</p>
      <div class="form"><label>받아쓰기 모델<input class="field" style="height:40px" id="set-whisper" value="${esc(s.whisper_model)}"></label>
        <label>언어<select class="field" style="height:40px" id="set-lang">${[['ko', '한국어'], ['en', 'English'], ['ja', '日本語'], ['zh', '中文']].map(([v, t]) => `<option value="${v}" ${s.language === v ? 'selected' : ''}>${t}</option>`).join('')}</select></label></div></section>
    <div class="actions"><div class="right"><span class="small">GPT-SoVITS 연결과 받아쓰기 설정을 저장해요</span><button class="btn primary" data-act="saveSettings">저장</button></div></div>
    ${modelFilesCard()}`;
}

function soonPage(title, what) {
  return `<div><h1>${title}</h1><p class="lead">${what}</p></div>
    <section class="card"><div class="empty">이 탭은 TTS 흐름을 다듬은 뒤 같은 4단계 방식으로 만들 예정이에요.</div></section>`;
}
function homePage() {
  const card = (v, icon, t, d) => `<button class="pick" data-act="view" data-arg="${v}" style="min-height:140px"><span class="title" style="color:var(--accent)">${icon}<span style="color:var(--ink)">${t}</span></span><span class="desc">${d}</span></button>`;
  return `<div><h1>무엇을 만들고 싶으세요?</h1><p class="lead">만들고 싶은 모델을 고르면 단계별로 안내해 드려요.</p></div>
    ${setupCard('home')}
    <div class="grid-cards">${card('llm', I.chat, 'LLM · 대화 모델', '내 말투나 업무에 맞는 대화 모델 (준비 중)')}${card('stt', I.mic, 'STT · 음성 인식', '내 목소리나 전문 용어를 잘 알아듣는 받아쓰기')}${card('tts', I.speaker, 'TTS · 음성 합성', '내 목소리로 말하는 모델')}</div>`;
}
