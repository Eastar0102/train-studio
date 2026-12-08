'use strict';
/* 학습 스튜디오 UI · Layout (sidebar, stepper) and TTS steps 1-3, including 고급 설정. */

// ------------------------------------------------------------------ views
function gpuBox() {
  const g = S.gpu;
  if (!g) return `<div style="display:flex;gap:8px;align-items:center">${I.chip}<b>그래픽카드</b></div><div class="small">찾지 못했어요 · CPU로 동작해요</div>`;
  const pct = Math.round((g.used_gb / g.total_gb) * 100);
  const busy = S.jobs.some((j) => j.status === 'running' && ['train', 'qa', 'export', 'eval', 'prepare'].includes(j.kind));
  return `<div style="display:flex;gap:8px;align-items:center">${I.chip}<b>그래픽카드</b><span style="margin-left:auto;color:${busy ? 'var(--accent)' : 'var(--ok)'}">${busy ? '학습 중' : '사용 가능'}</span></div>
    <div class="small">${esc(g.name.replace('NVIDIA GeForce ', ''))} · ${g.total_gb}GB</div>
    <div class="bar"><i style="width:${pct}%"></i></div>
    <div class="small" style="font-size:11px">메모리 ${g.used_gb} / ${g.total_gb}GB 사용 중</div>`;
}

// work that is queued or running, under the menu: one line each, click to open its page
const RUN_LABEL = { train: '학습', prepare: '정리', qa: '문답 만들기', export: 'GGUF', eval: '점검', download: '받기', install: '설치', setup: '설치' };
function runsBox() {
  if (!S.jobs.length) return '';
  return `<div class="nav-label">진행 중</div>${S.jobs.map((j) => {
    const name = j.title.includes(': ') ? j.title.split(': ').slice(1).join(': ') : j.title;
    const pct = j.status === 'running' ? `${Math.floor(j.pct)}%` : j.status === 'paused' ? '멈춤' : '대기';
    return `<button class="run" data-act="openJob" data-arg="${j.id}" title="${esc(j.title)}${j.stage ? ' · ' + esc(j.stage) : ''}">
      <span><b>${esc(RUN_LABEL[j.kind] || '')} · ${esc(name)}</b><em>${pct}</em></span>
      <span class="bar"><i style="width:${j.status === 'running' ? j.pct : 0}%"></i></span></button>`;
  }).join('')}`;
}

function sidebar() {
  const nav = (v, icon, label) => `<button class="nav ${S.view === v ? 'on' : ''}" data-act="view" data-arg="${v}" ${S.view === v ? 'aria-current="page"' : ''}>${icon}<span>${label}</span></button>`;
  return `<nav class="side" aria-label="메뉴">
    <div class="brand"><span class="mark">${I.wave}</span>학습 스튜디오</div>
    ${nav('home', I.home, '처음')}
    <div class="nav-label">만들기</div>
    ${nav('llm', I.chat, '대화 (LLM)')}
    ${nav('stt', I.mic, '받아쓰기 (STT)')}
    ${nav('tts', I.speaker, '목소리 (TTS)')}
    <div class="sep"></div>
    ${nav('library', I.download, '모델 받기')}
    ${nav('models', I.folder, '내 모델')}
    ${nav('settings', I.gear, '설정')}
    <div class="runs" id="runs">${runsBox()}</div>
    <div class="grow"></div>
    <div class="gpu" id="gpu">${gpuBox()}</div>
  </nav>`;
}

const TTS_STEPS = ['모델·데이터', '문장 정리', '학습', '써보기'];
function stepper(L = TTS_STEPS, cur = S.step, act = 'step') {
  return `<div class="steps" role="tablist" aria-label="학습 단계">${L.map((l, i) => {
    const n = i + 1, on = cur === n, done = n < cur;
    return `<button class="step ${on ? 'on' : ''} ${done ? 'done' : ''}" role="tab" aria-selected="${on}" data-act="${act}" data-arg="${n}">
      <span class="dot">${done ? I.checkW : n}</span><b>${l}</b></button>`;
  }).join('')}</div>`;
}

function engineFit(e) {
  if (!e.ready) return ['off', '준비 필요'];
  if (e.fits_gpu === false) return ['warn', `메모리 빠듯함 (${e.vram_gb}GB 권장)`];
  if (e.can_train) return ['ok', '학습 가능'];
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
  const soon = ttsEngines().filter((e) => e.planned);
  const cards = ttsEngines().filter((e) => !e.planned).map((e) => {
    const [cls, txt] = engineFit(e);
    const on = S.model === e.id;
    return `<button class="pick ${on ? 'on' : ''}" role="radio" aria-checked="${on}" data-act="pickModel" data-arg="${e.id}">
      <span class="title"><span class="radio"></span>${esc(e.name)}</span>
      <span class="desc">${esc(e.desc)}</span>
      <span class="fit ${cls}">${esc(txt)}</span></button>`;
  }).join('');
  const cm = S.custom.model;
  const customOn = S.model === CUSTOM;
  const customCard = `<button class="pick ${customOn ? 'on' : ''}" role="radio" aria-checked="${customOn}" data-act="pickModel" data-arg="${CUSTOM}">
    <span class="title"><span class="radio"></span>내 가중치 파일</span>
    <span class="desc">다른 곳에서 만든 모델 파일로 이어서 학습하거나 바로 써요.</span>
    <span class="fit ${cm ? 'ok' : 'off'}">${cm ? '불러옴 · ' + esc((engineById(cm.arch) || {}).name || '종류 선택 필요') : '파일 필요'}</span></button>`;

  let customPanel = '';
  if (customOn) {
    const rep = S.custom.report.map((r) => `<div class="listrow" style="background:#fff">${I.file}
        <span style="flex:1;min-width:0;display:flex;flex-direction:column"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(r.file)}</span>
        <span class="small">${r.ok ? (r.kind === 'config' ? '설정 파일' : `${r.size_mb}MB · 가중치 ${r.tensors}개 · ${r.params_m}M`) : esc(r.message)}</span></span>
        <span class="pill ${r.ok ? 'ok' : 'warn'}">${r.ok ? (r.kind === 'config' ? '읽음' : r.detected_label ? '자동 감지: ' + esc(r.detected_label) : '종류 모름') : '열지 않음'}</span></div>`).join('');
    const archs = ttsEngines().filter((e) => e.id !== 'demo').map((e) => {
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
    <section class="card"><div><h2>기본 모델</h2><p class="sub">잘 모르겠으면 GPT-SoVITS로 시작하세요.</p></div>
      <div class="grid-cards" role="radiogroup" aria-label="기반 모델">${cards}${customCard}</div>${customPanel}
      ${S.model !== CUSTOM && e && !e.ready ? `<div class="panel"><h3>${esc(e.name)} 준비</h3>
        <p class="small" style="margin:0">처음 한 번만 받아요. 받는 동안 다른 일을 해도 돼요.</p>${prepBody(e, 'step')}</div>` : ''}
      ${soon.length ? `<p class="small" style="margin:0">다른 모델은 <button class="btn ghost sm" style="height:auto;padding:0;color:var(--accent);text-decoration:underline" data-act="view" data-arg="library">모델 받기</button>에서 준비해요.</p>` : ''}</section>
    ${dataCard('여러 개를 함께 골라도 돼요.')}
  </div>
  <aside class="col-side">
    <section class="card tight"><h2>고른 것</h2>
      <div><div class="small">모델</div><b style="font-size:16px">${S.model === CUSTOM ? '내 가중치' + (cm && cm.arch ? ` (${esc(engineById(cm.arch)?.name)})` : '') : esc(e ? e.name : '-')}</b></div>
      <div style="display:flex;flex-direction:column;gap:6px"><span class="small">데이터 ${sel.length}개</span>
        <div class="big-num"><b>${fmtLen(total)}</b><span class="small">/ 이 모델 권장 ${fmtLen(rec)} 이상</span></div>
        <div class="bar mid ${enough ? 'full' : 'low'}"><i style="width:${Math.min(100, Math.round((total / rec) * 100))}%"></i></div></div>
      <p class="sub" style="margin:0">${!sel.length ? (direct ? '데이터 없이 바로 써볼 수 있어요.' : '학습할 데이터를 골라 주세요.') : enough ? '충분해요.' : `${fmtLen(rec - total)} 더 있으면 좋아요. 빠른 복제는 지금도 돼요.`}</p></section>
    <section class="card tight"><h2>확인할 것</h2><div class="checks">${checks.map(([ok, t]) => `<div class="check">${ok ? I.check : I.warn}<span>${esc(t)}</span></div>`).join('')}</div></section>
  </aside></div>
  <div class="actions"><div class="right">${block ? `<span class="hint-warn">${esc(block)}</span>` : ''}
    <button class="btn primary" data-act="next1" ${block ? 'disabled' : ''}>${direct && !S.picked.size ? '바로 써보기' : '다음: 문장 정리'}</button></div></div>`;
}

// the list of uploaded data with checkboxes, and the upload box (TTS and STT both pick from it)
function dataCard(sub) {
  const dsRows = S.datasets.length ? S.datasets.map((d) => {
    const on = pickedSet().has(d.id);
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
  }).join('') : '<div class="empty">올린 데이터가 없어요. ‘새 데이터 올리기’로 녹음 파일을 넣어 주세요.</div>';

  const upload = S.showUpload ? `<div class="drop" data-drop="audio">
      <span style="color:var(--accent)">${I.upload}</span>
      <b>${S.uploading ? '올리는 중…' : '녹음 파일을 여기에 끌어다 놓으세요'}</b>
      <span class="small">WAV, MP3, M4A, FLAC. 긴 파일은 문장 단위로 잘라요.</span>
      <div style="display:flex;gap:8px;flex-wrap:wrap;justify-content:center;align-items:center;margin-top:6px">
        <input id="new-ds-name" class="field" style="width:220px;height:44px" placeholder="데이터 이름 (예: 내 낭독 녹음)" aria-label="데이터 이름">
        <label class="btn">파일 선택<input type="file" multiple hidden accept="audio/*,.wav,.mp3,.m4a,.flac,.ogg" data-change="audioFile"></label>
      </div></div>` : '';

  return `<section class="card"><div class="head-row"><div><h2>학습 데이터</h2><p class="sub">${sub}</p></div>
      <button class="btn" data-act="toggleUpload" aria-expanded="${S.showUpload}">${I.plus}새 데이터 올리기</button></div>
      ${upload}<div style="display:flex;flex-direction:column;border-top:1px solid var(--line)">${dsRows}</div></section>`;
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
  const ready = sel.filter((d) => d.status === 'prepared');
  const canNext = !pending.length && ready.length;
  return `${prepCard(pending)}${clipCard(ready)}<div class="actions"><button class="btn" data-act="step" data-arg="1">이전 단계</button>
    <div class="right">${canNext ? '' : '<span class="hint-warn">모든 데이터를 정리해야 다음으로 갈 수 있어요</span>'}<button class="btn primary" data-act="step" data-arg="3" ${canNext ? '' : 'disabled'}>다음: 학습</button></div></div>`;
}

// cutting and transcribing the recordings that are not prepared yet
function prepCard(pending) {
  if (!pending.length) return '';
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
  return `<section class="card"><div><h2>정리</h2><p class="sub">녹음을 문장으로 자르고 받아써요. 잡음이 많거나 너무 짧은 문장은 표시해 둬요.</p></div>
    ${rows}${anyRunning ? '' : cleanBox()}<div><button class="btn primary" data-act="prepare" ${anyRunning ? 'disabled' : ''}>${anyRunning ? '정리하는 중…' : '정리 시작'}</button></div></section>`;
}

// the sentences of prepared data: listen, fix the text, choose what to train on.
// On the STT tab each one can also be marked as checked: its text is then trusted as the right answer.
function clipCard(ready) {
  if (!ready.length) return '';
  const stt = isStt();
  const filter = stt ? S.stt.filter : S.filter;
  const all = [];
  for (const d of ready) for (const c of S.clips[d.id] || []) all.push({ ...c, ds: d.id });
  const warnN = all.filter((c) => c.flags.length).length;
  const todoN = all.filter((c) => c.include && !c.checked).length;
  const shown = filter === 'warn' ? all.filter((c) => c.flags.length) : filter === 'todo' ? all.filter((c) => c.include && !c.checked) : all;
  const inc = all.filter((c) => c.include);
  const rows = shown.slice(0, S.clipLimit).map((c) => {
    const key = `${c.ds}|${c.id}`;
    const playing = S.playing === key;
    const warn = c.flags.length > 0;
    return `<div class="clip ${warn ? 'warn' : ''} ${stt && c.checked ? 'checked' : ''}">
      <button class="round" data-act="playClip" data-arg="${key}" aria-label="${playing ? '정지' : '듣기'}">${playing ? I.pause : I.play}</button>
      ${I.miniWave(playing ? 'var(--accent)' : '#AEB6C4')}
      <span class="dur">${c.dur.toFixed(1)}초</span>
      <label class="text"><span>${esc(c.label)}</span><input class="field" value="${esc(c.text)}" data-change="clipText" data-arg="${key}" id="clip-${esc(c.ds)}-${esc(c.id)}"></label>
      <span class="pill ${warn ? 'warn' : 'ok'}">${warn ? c.flags.map((f) => FLAG[f] || f).join(' · ') : '정상'}</span>
      ${stt ? `<label class="inc"><input type="checkbox" ${c.checked ? 'checked' : ''} data-change="clipChk" data-arg="${key}">글자가 맞아요</label>` : ''}
      <label class="inc"><input type="checkbox" ${c.include ? 'checked' : ''} data-change="clipInc" data-arg="${key}">학습에 포함</label></div>`;
  }).join('');
  const loading = ready.some((d) => !S.clips[d.id]);
  const chip = (id, label) => `<button class="chip ${filter === id ? 'on' : ''}" aria-pressed="${filter === id}" data-act="filter" data-arg="${id}">${label}</button>`;
  const checkedN = inc.filter((c) => c.checked).length;
  const sub = stt
    ? `받아쓰기 모델은 이 글자를 정답으로 배워요. 문장을 들어 보고, 틀린 글자는 고치고, 맞으면 ‘글자가 맞아요’를 눌러 주세요. 고친 문장은 자동으로 확인한 것으로 쳐요.`
    : `${all.length}개 문장으로 잘랐어요. 틀린 글자만 고치세요. 노란색 표시만 봐도 충분해요.`;
  return `<section class="card">
    <div class="head-row"><div><h2>${stt ? '받아쓰기 확인' : '문장 확인'}</h2><p class="sub">${sub}</p></div>
      <div class="chips" role="group" aria-label="보기">${chip('all', `전체 ${all.length}`)}${stt ? chip('todo', `아직 확인 안 함 ${todoN}`) : ''}${chip('warn', `확인 필요 ${warnN}`)}</div></div>
    ${stt && inc.length ? `<div class="checkmeter"><div class="row" style="justify-content:space-between"><span class="small">확인한 문장 <b style="color:var(--ink)">${checkedN}</b> / ${inc.length}개</span>
      <span class="small">${checkedN >= 30 ? '충분해요. 학습 전후 비교도 믿을 만해요.' : checkedN >= 6 ? '30개쯤 확인하면 학습 전후 비교가 더 정확해져요.' : '6개 이상 확인해야 학습 전후를 제대로 비교할 수 있어요.'}</span></div>
      <div class="bar mid ${checkedN >= 30 ? 'full' : ''}"><i style="width:${Math.min(100, Math.round(checkedN / Math.min(30, inc.length) * 100))}%"></i></div></div>` : ''}
    ${loading ? '<div class="empty">문장을 불러오는 중…</div>' : rows || '<div class="empty">확인할 문장이 없어요.</div>'}
    ${shown.length > S.clipLimit ? `<div><button class="btn sm" data-act="more">더 보기 (${shown.length - S.clipLimit}개 남음)</button></div>` : ''}
    <div class="small">학습에 쓸 문장 <b style="color:var(--ink)">${inc.length}</b>개 · ${fmtLen(inc.reduce((a, c) => a + c.dur, 0))}</div>
    ${ready.map(reprepNote).join('')}</section>`;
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
    { id: 'train', title: '고품질 학습', desc: '정리한 문장 전체로 목소리를 익혀요. 억양과 발음이 훨씬 자연스러워져요.', time: e.train_time || '데이터 양에 따라 다름', q: '높음', ok: e.can_train && !direct, why: direct ? '바로 써보기를 골랐어요' : e.ready && !e.can_train ? '이 모델은 아직 빠른 복제만 돼요' : e.note },
  ];
  if (!S.mode || !modes.find((m) => m.id === S.mode && m.ok)) S.mode = (modes.find((m) => m.id === 'train' && m.ok) || modes.find((m) => m.ok) || {}).id || null;
  const sel = pickedDs();
  const clipsN = sel.reduce((a, d) => a + (S.clips[d.id] || []).filter((c) => c.include).length, 0);
  const total = sel.reduce((a, d) => a + dsLen(d), 0);
  const cards = modes.map((m) => `<button class="pick ${S.mode === m.id ? 'on' : ''}" role="radio" aria-checked="${S.mode === m.id}" data-act="mode" data-arg="${m.id}" ${m.ok ? '' : 'disabled'}>
    <span class="title"><span class="radio"></span>${m.title}</span>
    <span class="desc">${m.desc}</span>
    <span class="small" style="display:flex;gap:16px">${m.ok ? `<span>소요 ${m.time}</span><span>품질 ${m.q}</span>` : `<span>지금은 못 해요 · ${esc(m.why)}</span>`}</span></button>`).join('');
  return `<section class="card"><h2>만드는 방법</h2>
    <div class="grid-cards" role="radiogroup" aria-label="만드는 방법">${cards}</div>
    <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--muted);max-width:420px">모델 이름
      <input class="field" style="height:40px" id="train-name" data-input="trainName" value="${esc(S.trainName)}" placeholder="${esc((datasetsLabel() || '내') + ' 목소리')}"></label>
    ${contNote()}
    <div class="note"><span style="color:var(--accent)">${I.info}</span><span>${esc(S.model === CUSTOM ? '불러온 가중치' : e.name)} 모델 · 문장 ${clipsN}개 (${fmtLen(total)})로 만들어요. 설정은 이 PC에 맞춰 자동으로 정했어요. <button class="btn ghost sm" style="height:auto;padding:0;color:var(--accent);text-decoration:underline" data-act="step" data-arg="1">바꾸기</button></span></div>
    ${S.mode === 'train' ? advanced(e) : ''}
  </section>
  <div class="actions"><button class="btn" data-act="step" data-arg="2">이전 단계</button>
    <div class="right"><button class="btn primary" data-act="start" ${S.mode ? '' : 'disabled'}>${S.mode === 'clone' ? '바로 만들기' : '학습 시작'}</button></div></div>`;
}

// Training settings, drawn from what the engine declares. Empty fields stay automatic.
const PRESETS = {
  tts: [[4, '빠르게', '빨리 들어보고 싶을 때'], [8, '보통', '대부분 이걸로 충분해요'], [15, '꼼꼼하게', '데이터가 30분 넘게 있을 때']],
  stt: [[3, '빠르게', '빨리 확인해 보고 싶을 때'], [5, '보통', '대부분 이걸로 충분해요'], [10, '꼼꼼하게', '데이터가 30분 넘게 있을 때']],
  llm: [[2, '가볍게', '말투만 살짝 입히고 싶을 때'], [4, '보통', '대부분 이걸로 충분해요'], [8, '꼼꼼하게', '대화가 100개보다 적을 때']],
};
const epochDefault = (e) => ((e.options || []).find((o) => o.key === 'epochs') || {}).default || 8;
function advanced(e) {
  const list = e.options || [];
  if (!list.length) return '';
  const mine = engOpts(e.id);
  const ep0 = epochDefault(e), cur = curEpochs();
  const changed = Object.keys(mine).length + (cur !== ep0 ? 1 : 0);
  const head = `<button class="btn ghost adv-toggle" data-act="toggleAdv" aria-expanded="${S.adv}">${S.adv ? '▾' : '▸'} 고급 설정
    <span class="small">${changed ? `${changed}개 바꿈` : '모두 자동'}</span></button>`;
  if (!S.adv) return `<div>${head}</div>`;
  const ep = list.find((o) => o.key === 'epochs');
  const presets = ep ? `<div class="presets" role="radiogroup" aria-label="학습 정도">${(PRESETS[e.kind] || PRESETS.tts).map(([n, t, d]) =>
    `<button class="preset ${cur === n ? 'on' : ''}" role="radio" aria-checked="${cur === n}" data-act="preset" data-arg="${n}">
      <b>${t}</b><span>${ep.label.split(' (')[0]} ${n}회</span><span class="small">${d}</span></button>`).join('')}</div>` : '';
  const field = (o) => {
    const id = `opt-${o.key}`;
    const v = o.key === 'epochs' ? cur : mine[o.key];
    const set = o.key === 'epochs' ? cur !== o.default : v !== undefined;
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
