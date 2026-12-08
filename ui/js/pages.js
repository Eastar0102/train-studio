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
    const stt = kindOf(m) === 'stt', llm = kindOf(m) === 'llm';
    const src = stt ? '받아쓰기 (STT)' : llm ? '대화 모델 (LLM)' : { train: '학습한 모델', clone: '빠른 복제', imported: '불러온 가중치' }[m.source] || m.source;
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
      ${m.report ? `<button class="btn ghost sm" data-act="${stt ? 'sttReport' : llm ? 'llmReport' : 'report'}" data-arg="${m.id}">학습 결과</button>` : ''}
      ${retryable && canResume(m.engine) ? `<button class="btn sm primary" data-act="resume" data-arg="${m.id}" title="마지막으로 저장한 지점부터 다시 시작해요">멈춘 곳부터 이어 하기</button>` : ''}
      ${retryable ? `<button class="btn ${canResume(m.engine) ? 'ghost ' : ''}sm" data-act="retry" data-arg="${m.id}">${canResume(m.engine) ? '처음부터 다시' : '다시 학습'}</button>` : ''}
      ${canTidy ? `<button class="btn ghost sm" data-act="askTidy" data-arg="${m.id}" title="쓰지 않는 중간 결과를 지워 공간을 확보해요">정리</button>` : ''}
      ${m.status === 'ready' && m.engine === 'gpt_sovits' && m.source !== 'imported' ? `<button class="btn ghost sm" data-act="exportModel" data-arg="${m.id}">내보내기</button>` : ''}
      ${m.status === 'ready' && m.source !== 'imported' ? `<button class="btn sm" data-act="${stt ? 'sttTry' : llm ? 'llmTry' : 'toTry'}" data-arg="${m.id}">써보기</button>` : ''}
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
  return `<section class="card setup"><h2>${todo ? '시작하기 전에 모델을 하나 준비해 주세요' : '이 PC 준비 상태'}</h2>
    <div class="checks lamps">${rows}</div>
    <div class="row"><span class="small">${st.job ? 'GPT-SoVITS를 준비하는 중이에요.' : '모델 다운로드에서 쓰고 싶은 모델의 ‘준비하기’를 누르면 돼요. 처음이라면 GPT-SoVITS를 추천해요.'}</span><span style="flex:1"></span>
      <button class="btn primary sm" data-act="view" data-arg="library">모델 다운로드로 가기</button></div></section>`;
}
function gsvLinkBox() {
  const found = S.setupFound;
  const list = found === 'busy' ? '<p class="small">찾는 중…</p>'
    : Array.isArray(found) ? (found.length ? found.map((f) => `<div class="listrow"><span style="flex:1;display:flex;flex-direction:column;min-width:0"><b class="path">${esc(f.path)}</b><span class="small">${esc(f.note)}</span></span>
        <button class="btn sm ${f.ready ? 'primary' : ''}" data-act="useGsv" data-arg="${esc(f.path)}" ${f.ready ? '' : 'disabled'}>이 폴더 쓰기</button></div>`).join('')
      : '<p class="small">이 PC에서 찾지 못했어요. 설치한 곳을 알고 있다면 아래에 직접 입력해 주세요.</p>') : '';
  return `<div class="way"><p class="small" style="margin:0">GPT-SoVITS 폴더(api_v2.py가 있는 곳)를 연결하면 따로 받지 않아도 돼요.</p>
    <div class="row"><button class="btn sm" data-act="findGsv">설치된 폴더 찾기</button></div>${list}
    <div class="row"><input class="field" id="setup-path" data-input="setupPath" data-enter="useGsv" value="${esc(S.setupPath)}" placeholder="예: C:\\GPT-SoVITS-v2pro-20250604"><button class="btn sm" data-act="useGsv">연결</button></div></div>`;
}

// ------------------------------------------------------------------ a model's files and its environment (shown under 파일 관리)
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
      라이선스는 <b>${esc(f.license)}</b>예요.${f.commercial === false ? ' 개인 용도나 연구에만 쓸 수 있고, 돈을 받는 일에는 쓸 수 없어요.' : f.commercial == null ? ' 돈을 받는 일에 써도 되는지는 모델 카드에서 확인해 주세요.' : ''}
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


// ------------------------------------------------------------------ 모델 다운로드: one card and one button per model
const KIND = { tts: ['음성 합성 (TTS)', '문장을 목소리로 읽어 주는 모델이에요.'], stt: ['음성 인식 (STT)', '말을 글자로 받아쓰는 모델이에요.'],
  llm: ['대화 모델 (LLM)', '내 말투나 업무 답변을 가르치는 대화 모델이에요. 실행 도구는 모든 LLM이 같이 써서, 두 번째 모델부터는 모델 파일만 받아요.'] };
const USE_IN = { stt: 'STT에서 쓰기', llm: 'LLM에서 쓰기', tts: 'TTS에서 쓰기' };
const live = (j) => !!j && ['queued', 'running', 'paused'].includes(j.status);

// where a model stands on this PC: ready, being prepared (with its parts and their jobs), or what it still needs
function prepOf(e) {
  if (e.id === 'demo') return { state: 'ready', parts: [] };
  if (e.id === 'gpt_sovits') {
    const j = S.setup && S.setup.job;
    return { state: e.ready ? 'ready' : live(j) ? 'running' : 'todo', gb: S.setup ? S.setup.package.gb : 8,
      parts: [{ label: 'GPT-SoVITS 통합 패키지', job: j, done: e.ready }] };
  }
  if (e.id === 'whisper') {
    const j = S.stt.install;
    return { state: e.ready ? 'ready' : live(j) ? 'running' : 'todo', gb: 0.5,
      parts: [{ label: '학습 도구', job: j, done: e.ready }] };
  }
  const f = e.files && (S.mfiles || []).find((x) => x.id === e.files);
  const v = e.env && (S.envs || []).find((x) => x.id === e.env);
  const parts = [];
  if (f) parts.push({ label: '모델 파일', job: f.job, done: f.state === 'ready', gb: Math.max(0, f.gb - (f.size_mb || 0) / 1024), half: f.state === 'partial' });
  if (v) parts.push({ label: '실행 도구', job: v.job, done: v.state === 'ready', gb: v.gb, half: v.state === 'partial' });
  const gb = parts.filter((x) => !x.done).reduce((a, x) => a + x.gb, 0);
  return { state: e.ready ? 'ready' : parts.some((x) => live(x.job)) ? 'running' : 'todo', gb, parts, f, v };
}

function prepConfirm(e, pr) {
  const lines = [];
  if (e.id === 'gpt_sovits') lines.push(`공식 통합 패키지 <b>${esc(S.setup.package.name)}</b>(${S.setup.package.gb}GB)를 <b class="path">${esc(S.setup.default_dest)}</b>에 받아서 풀어요. 풀고 나면 20GB 정도를 차지해요.`);
  if (e.id === 'whisper') lines.push('받아쓰기 모델을 학습하는 도구(transformers, peft)를 앱의 파이썬에 설치해요. 몇백 MB예요.');
  if (pr.f && pr.f.state !== 'ready') lines.push(`<b>모델 파일</b> · ${esc(pr.f.repo)}에서 약 ${pr.f.gb}GB. ${esc(pr.f.about)} 라이선스는 <b>${esc(pr.f.license)}</b>예요.${pr.f.commercial === false ? ' 개인 용도나 연구에만 쓸 수 있고, 돈을 받는 일에는 쓸 수 없어요.' : pr.f.commercial == null ? ' 돈을 받는 일에 써도 되는지는 모델 카드에서 확인해 주세요.' : ''}`);
  if (pr.v && pr.v.state !== 'ready') lines.push(`<b>실행 도구</b> · 이 모델만 쓰는 파이썬 환경에 약 ${pr.v.gb}GB를 설치해요 (${pr.v.packages.map(esc).join(', ')}${pr.v.sources.length ? ` · 공식 코드 ${pr.v.sources.map((x) => esc(x.name)).join(', ')}` : ''}). 앱이나 다른 모델은 건드리지 않아요.`);
  return `<div class="note warnnote"><span style="display:flex;flex-direction:column;gap:6px">${lines.map((l) => `<span>${l}</span>`).join('')}
      <span class="small">차례대로 받아요. 멈추거나 앱을 닫아도 받은 부분은 남아서 다음에 이어서 해요. 인터넷 속도에 따라 10~30분쯤 걸려요.</span></span>
    <span class="row"><button class="btn primary sm" data-act="prepGo" data-arg="${e.id}">준비 시작</button><button class="btn ghost sm" data-act="cancelConfirm">취소</button></span></div>`;
}

// the part of a model card that changes: one button, its confirm, progress, or where to use it
function prepBody(e, where) {
  const pr = prepOf(e);
  if (pr.state === 'running') {
    const i = pr.parts.findIndex((x) => live(x.job));
    const j = pr.parts[i].job, pct = Math.floor(j.pct || 0);
    const n = pr.parts.length > 1 ? `${i + 1}/${pr.parts.length} · ` : '';
    return `<div class="setup-run"><div class="row" style="justify-content:space-between"><b>${n}${esc(pr.parts[i].label)} ${j.status === 'queued' ? '차례 기다리는 중' : `${pct}%`}</b><span class="small">${esc(j.stage || '')}</span></div>
      <div class="bar mid" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100" aria-label="${esc(e.name)} 준비하는 중"><i style="width:${pct}%"></i></div>
      <div class="row" style="justify-content:space-between"><span class="small">${pr.parts.map((x) => `${x.done ? '✓' : live(x.job) ? '…' : '○'} ${esc(x.label)}`).join(' · ')}</span>
        <button class="btn sm" data-act="prepStop" data-arg="${e.id}">멈추기</button></div></div>`;
  }
  if (pr.state === 'ready') {
    if (where === 'step' || e.id === 'demo') return '';
    return `<div class="row"><span class="small">${esc(e.note)}</span><span style="flex:1"></span>
      <button class="btn sm primary" data-act="useEngine" data-arg="${e.id}">${USE_IN[e.kind] || USE_IN.tts}</button></div>`;
  }
  if (S.confirm && S.confirm.id === e.id && S.confirm.what === 'prep') return prepConfirm(e, pr);
  const half = pr.parts.some((x) => x.done || x.half);
  const link = e.id === 'gpt_sovits' ? `<button class="btn ghost sm" data-act="gsvLink" aria-expanded="${!!S.gsvLink}">이미 설치했어요</button>` : '';
  return `<div class="row"><span class="small">${half ? '준비하다 멈췄어요. 이어서 할 수 있어요.' : '이 PC에 아직 준비하지 않았어요.'}</span><span style="flex:1"></span>${link}
      <button class="btn sm primary" data-act="prepAsk" data-arg="${e.id}">${half ? '이어서 준비하기' : '준비하기'}${pr.gb >= 0.05 ? ` (약 ${pr.gb.toFixed(1)}GB)` : ''}</button></div>
    ${e.id === 'gpt_sovits' && S.gsvLink ? gsvLinkBox() : ''}`;
}

function modelCard(e) {
  const pr = prepOf(e);
  const pill = { ready: ['ok', '사용 가능'], running: ['run', '준비하는 중'], todo: ['warn', '준비 필요'] }[pr.state];
  const manage = pr.state === 'ready' && (pr.f || pr.v) ? `<details class="manage"><summary>파일 관리${pr.f && pr.f.size_mb ? ` · ${fmtMB(pr.f.size_mb)}` : ''}</summary>
      ${pr.f ? `<div class="part"><b>모델 파일</b><span class="small">${esc(pr.f.repo)} · ${esc(pr.f.license)}</span>${mfileBody(pr.f, true)}</div>` : ''}
      ${pr.v ? `<div class="part"><b>실행 도구</b><span class="small">이 모델 전용 파이썬 환경</span>${envBody(pr.v)}</div>` : ''}</details>` : '';
  return `<div class="mcard ${pr.state}" id="eng-${e.id}"><div class="row" style="gap:8px;flex-wrap:wrap"><b style="font-size:16px">${esc(e.name)}</b>
      <span style="flex:1"></span><span class="pill ${pill[0]}">${pill[1]}</span></div>
    <span class="small">${esc(e.desc)}</span>
    <span class="tags">${e.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</span>
    ${e.license ? `<span class="small">라이선스 · ${esc(e.license)}</span>` : ''}
    ${e.custom ? `<span class="small">${e.custom.source === 'folder' ? `폴더 · <span class="path">${esc(e.custom.path)}</span>` : `<a href="${esc(e.custom.url)}" target="_blank" rel="noopener">${esc(e.custom.repo)}</a>`}</span>` : ''}
    ${prepBody(e, 'library')}${manage}${e.custom ? llmBaseRemove(e) : ''}</div>`;
}

function libraryPage() {
  const groups = Object.entries(KIND).map(([kind, [title, about]]) => {
    const list = S.engines.filter((e) => !e.planned && (e.kind || 'tts') === kind);
    return list.length ? `<section class="card"><div><h2>${title}</h2><p class="sub" style="margin:0">${about}</p></div>
      <div class="mgrid">${list.map(modelCard).join('')}</div>${kind === 'llm' ? llmAddBox() : ''}</section>` : '';
  }).join('');
  const used = (S.mfiles || []).reduce((a, f) => a + (f.size_mb || 0), 0);
  return `<div><h1>모델 다운로드</h1><p class="lead">쓰고 싶은 모델의 ‘준비하기’를 누르면 필요한 파일과 도구를 받아서 바로 쓸 수 있게 해 둬요.${used ? ` 받아 둔 모델 파일은 ${fmtMB(used)}예요.` : ''}</p></div>
    ${groups}`;
}

function settingsPage() {
  const s = S.settings || { engines: { gpt_sovits: {} } };
  const g = s.engines.gpt_sovits || {};
  return `<div><h1>설정</h1><p class="lead">대부분은 그대로 두면 돼요. 모델을 받거나 지우는 건 <button class="btn ghost sm" style="height:auto;padding:0;color:var(--accent);text-decoration:underline" data-act="view" data-arg="library">모델 다운로드</button>에서 해요.</p></div>
    <section class="card"><h2>언어와 받아쓰기</h2>
      <p class="sub" style="margin:0">녹음을 받아쓰고 모델이 말할 때 쓰는 언어예요. 받아쓰기 모델은 STT 탭에서 학습한 모델로 바꿀 수도 있어요.</p>
      <div class="form"><label>언어<select class="field" style="height:40px" id="set-lang">${[['ko', '한국어'], ['en', 'English'], ['ja', '日本語'], ['zh', '中文']].map(([v, t]) => `<option value="${v}" ${s.language === v ? 'selected' : ''}>${t}</option>`).join('')}</select></label>
        <label>받아쓰기 모델<input class="field" style="height:40px" id="set-whisper" value="${esc(s.whisper_model)}"></label></div></section>
    <section class="card" id="set-gsv"><h2>GPT-SoVITS 폴더 <span class="small">(고급)</span></h2>
      <p class="sub" style="margin:0">모델 다운로드에서 준비했거나 ‘이미 설치했어요’로 연결하면 저절로 채워져요. 직접 바꿀 때만 고치세요.</p>
      <div class="form"><label>설치 폴더<input class="field" style="height:40px" id="set-sovits" value="${esc(g.path)}" placeholder="예: C:\\GPT-SoVITS"></label>
        <label>파이썬 경로 (비워 두면 자동)<input class="field" style="height:40px" id="set-sovits-py" value="${esc(g.python)}" placeholder="자동"></label></div></section>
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
    <div class="grid-cards">${card('llm', I.chat, 'LLM · 대화 모델', '카카오톡 대화나 질문·답변으로 내 말투와 업무 답변을 배운 대화 모델')}${card('stt', I.mic, 'STT · 음성 인식', '내 목소리나 전문 용어를 잘 알아듣는 받아쓰기')}${card('tts', I.speaker, 'TTS · 음성 합성', '내 목소리로 말하는 모델')}</div>`;
}
