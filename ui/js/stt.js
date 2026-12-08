'use strict';
/* 학습 스튜디오 UI · STT tab: teach Whisper the user's voice and words, then compare and use it.
   Shares data, clips, charts and the report with the TTS tab (see tts-steps.js, tts-results.js). */

const STT_STEPS = [['고르기', '녹음 데이터'], ['확인', '받아쓰기 고치기'], ['학습', '내 말 익히기'], ['써보기', '받아쓰기 비교']];
const sttEngine = () => engineById('whisper');
const sttModels = () => S.models.filter((m) => kindOf(m) === 'stt');
const pctText = (v) => (v == null ? '-' : `${(v * 100).toFixed(1)}%`);

function sttPage() {
  const st = S.stt;
  const body = [sttStep1, sttStep2, sttStep3, sttStep4][st.step - 1]();
  return `<div class="pagehead"><h1>내 말을 잘 알아듣는 STT 만들기</h1>
    <p class="lead">내 목소리, 말버릇, 자주 쓰는 단어를 받아쓰기 모델에 가르쳐요. TTS용으로 올린 녹음도 그대로 쓸 수 있어요.</p></div>
    ${stepper(STT_STEPS, st.step, 'sttStep')}${body}`;
}

// the training tools are not part of a first install: offer to add them
function sttToolsCard() {
  const e = sttEngine();
  if (!e || e.ready) return '';
  const j = S.stt.install;
  const running = j && ['queued', 'running'].includes(j.status);
  return `<section class="card setup"><h2>받아쓰기 학습 도구가 필요해요</h2>
    <p class="sub" style="margin:0">Whisper를 학습시키려면 transformers와 peft라는 파이썬 도구가 있어야 해요. 이 앱 전용 폴더(.venv)에만 설치되고, 몇 분 걸려요.</p>
    ${running ? `<div class="setup-run"><div class="row" style="justify-content:space-between"><b>설치하는 중</b><span class="small">${esc((j.log_tail || []).slice(-1)[0] || '')}</span></div><div class="bar mid"><i style="width:60%" class="indet"></i></div></div>`
      : `<div class="row">${j && j.status === 'failed' ? `<span class="hint-warn">설치하지 못했어요. 인터넷 연결을 확인하고 다시 해 주세요.</span>` : ''}<button class="btn primary" data-act="sttInstall">학습 도구 설치하기</button></div>`}
  </section>`;
}

function sttStep1() {
  const e = sttEngine();
  const sel = pickedDs();
  const total = sel.reduce((a, d) => a + dsLen(d), 0);
  const rec = (e ? e.rec_min : 10) * 60;
  const clips = sel.flatMap((d) => (S.clips[d.id] || []).filter((c) => c.include));
  const checked = clips.filter((c) => c.checked).length;
  const checks = [];
  if (e && !e.ready) checks.push([false, `${e.name}: ${e.note}`]);
  if (e && e.fits_gpu === false) checks.push([false, `그래픽카드 메모리가 빠듯해요 (${e.vram_gb}GB 권장). 느리거나 멈출 수 있어요.`]);
  if (!S.gpu) checks.push([false, '그래픽카드가 없으면 학습이 아주 오래 걸려요.']);
  if (sel.some((d) => d.status !== 'prepared')) checks.push([true, '정리 전 데이터는 다음 단계에서 자동으로 자르고 받아써요']);
  if (sel.length) checks.push([checked >= 6, checked >= 6 ? `확인한 문장 ${checked}개로 학습 전후를 비교해요` : '다음 단계에서 받아쓰기가 맞는지 확인해 주세요. 확인한 문장이 정답이 돼요.']);
  else checks.push([false, '아직 고른 데이터가 없어요']);
  const block = !e ? '받아쓰기 엔진을 찾지 못했어요' : !e.ready ? '먼저 학습 도구를 설치해 주세요' : !sel.length ? '데이터를 하나 이상 골라 주세요' : '';
  return `${sttToolsCard()}<div class="row"><div class="col-main">
    <section class="card"><h2>무엇을 가르칠 수 있나요?</h2>
      <div class="grid-cards sttwhy">
        <div class="why"><b>내 목소리와 말투</b><span class="small">사투리, 빠른 말, 발음 습관이 있어도 더 정확하게 받아써요.</span></div>
        <div class="why"><b>자주 쓰는 단어</b><span class="small">회사 이름, 전문 용어, 사람 이름처럼 기본 모델이 자주 틀리는 말을 익혀요.</span></div>
        <div class="why"><b>받아쓰는 방식</b><span class="small">숫자를 어떻게 쓸지, 띄어쓰기, 문장 부호처럼 내가 고친 방식을 따라 해요.</span></div></div>
      <p class="small" style="margin:0">기본 모델은 OpenAI Whisper large-v3-turbo예요. 처음 학습할 때 1.6GB를 한 번 내려받아요.</p></section>
    ${dataCard('받아쓰기를 가르칠 녹음을 골라요. TTS를 만들려고 올린 데이터도 그대로 쓸 수 있어요.')}
  </div>
  <aside class="col-side">
    <section class="card tight"><h2>선택 요약</h2>
      <div style="display:flex;flex-direction:column;gap:6px"><span class="small">데이터 ${sel.length}개</span>
        <div class="big-num"><b>${fmtLen(total)}</b><span class="small">/ 권장 ${fmtLen(rec)} 이상</span></div>
        <div class="bar mid ${total >= rec ? 'full' : 'low'}"><i style="width:${Math.min(100, Math.round((total / rec) * 100))}%"></i></div></div>
      <p class="sub" style="margin:0">${!sel.length ? '학습할 데이터를 골라 주세요.' : total >= rec ? '충분해요.' : `5분만 있어도 해 볼 수 있어요. ${fmtLen(rec - total)} 정도 더 있으면 더 좋아요.`}</p></section>
    <section class="card tight"><h2>자동 점검</h2><div class="checks">${checks.map(([ok, t]) => `<div class="check">${ok ? I.check : I.warn}<span>${esc(t)}</span></div>`).join('')}</div></section>
  </aside></div>
  <div class="actions"><div class="right">${block ? `<span class="hint-warn">${esc(block)}</span>` : ''}
    <button class="btn primary" data-act="sttStep" data-arg="2" ${block ? 'disabled' : ''}>받아쓰기 확인하러 가기</button></div></div>`;
}

function sttStep2() {
  const sel = pickedDs();
  if (!sel.length) return `<div class="empty">고른 데이터가 없어요. 1단계에서 데이터를 골라 주세요.</div>`;
  const pending = sel.filter((d) => d.status !== 'prepared');
  const ready = sel.filter((d) => d.status === 'prepared');
  const canNext = !pending.length && ready.length;
  return `${prepCard(pending)}${clipCard(ready)}<div class="actions"><button class="btn" data-act="sttStep" data-arg="1">이전 단계</button>
    <div class="right">${canNext ? '' : '<span class="hint-warn">모든 데이터를 정리해야 다음으로 갈 수 있어요</span>'}<button class="btn primary" data-act="sttStep" data-arg="3" ${canNext ? '' : 'disabled'}>학습 준비하기</button></div></div>`;
}

function sttStep3() {
  const st = S.stt, e = sttEngine();
  if (st.job) return sttProgress();
  if (!e) return '<div class="empty">받아쓰기 엔진을 찾지 못했어요.</div>';
  const sel = pickedDs();
  const clips = sel.flatMap((d) => (S.clips[d.id] || []).filter((c) => c.include));
  const checked = clips.filter((c) => c.checked).length;
  const long = clips.filter((c) => c.dur > 29.5).length;
  return `<section class="card"><h2>학습 준비</h2>
    <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--muted);max-width:420px">모델 이름
      <input class="field" style="height:40px" id="stt-name" data-input="sttName" value="${esc(st.name)}" placeholder="${esc((datasetsLabel() || '내') + ' 받아쓰기')}"></label>
    <div class="note"><span style="color:var(--accent)">${I.info}</span><span>문장 ${clips.length}개(${fmtLen(clips.reduce((a, c) => a + c.dur, 0))})로 학습해요.
      ${checked >= 6 ? `확인한 문장 ${checked}개 중 일부는 학습에 쓰지 않고 남겨 두었다가, 학습 전후 실력을 재는 시험 문제로 써요.`
        : '확인한 문장이 적어서, 자동으로 받아쓴 글자를 정답으로 놓고 학습 전후를 비교해요. 숫자는 참고만 해 주세요.'}
      ${long ? ` 30초보다 긴 문장 ${long}개는 빼요.` : ''}</span></div>
    ${!e.ready ? `<div class="note warnnote"><span>${esc(e.note)}</span><button class="btn sm" data-act="sttStep" data-arg="1">설치하러 가기</button></div>` : ''}
    ${advanced(e)}
  </section>
  <div class="actions"><button class="btn" data-act="sttStep" data-arg="2">이전 단계</button>
    <div class="right"><button class="btn primary" data-act="sttStart" ${e.ready && clips.length ? '' : 'disabled'}>학습 시작</button></div></div>`;
}

function sttProgress() {
  const j = S.stt.job;
  const done = j.status === 'done', failed = j.status === 'failed', canceled = j.status === 'canceled';
  const finished = done || failed || canceled;
  const m = S.models.find((x) => x.id === j.meta.model_id);
  const title = done ? '학습 완료' : failed ? '학습이 멈췄어요' : canceled ? '학습을 중단했어요' : j.status === 'paused' ? '일시정지됨' : j.status === 'queued' ? '순서를 기다리는 중' : '내 말을 익히는 중';
  const stages = ((sttEngine() || {}).stages || []).map(([l, a, b]) => {
    const s = j.pct >= b ? 'done' : j.pct > a ? 'run' : '';
    return `<div class="stage ${s}"><i></i><span>${l}</span><em>${s === 'done' ? '완료' : s === 'run' ? '진행 중' : '대기'}</em></div>`;
  }).join('');
  const base = (j.info || {}).base_cer;
  const cks = (j.checkpoints || []).map((ck) => {
    const pts = (j.metrics || {}).cer || [];
    const i = (j.checkpoints || []).indexOf(ck) + 1;
    const v = pts[i] ? pts[i][1] : null;
    return `<div class="listrow"><span style="flex:1">${esc(ck.name)}</span><span class="small" style="font-variant-numeric:tabular-nums">틀린 글자 ${pctText(v)}</span></div>`;
  }).join('') || `<div class="empty small">${finished ? '저장된 중간 결과가 없어요' : '한 번 다 보고 나면 실력을 재서 여기에 적어요'}</div>`;
  return `<div class="row"><section class="card col-main" style="padding:24px">
      <div style="display:flex;align-items:baseline;gap:12px;flex-wrap:wrap"><h2>${title}</h2><span class="small">${finished ? '' : esc(j.stage) + ' · ' + fmtEta(j.eta_sec)}</span></div>
      <div class="pct"><b>${Math.floor(j.pct)}</b><span>%</span></div>
      <div class="bar big ${done ? 'full' : ''}" role="progressbar" aria-valuenow="${Math.floor(j.pct)}" aria-valuemin="0" aria-valuemax="100" aria-label="학습 진행률"><i style="width:${j.pct}%"></i></div>
      <div style="display:flex;flex-direction:column;gap:10px">${stages}</div>
      ${!finished ? liveTiles(j) : ''}
      ${done ? `<div class="banner">${I.checkW}<span style="flex:1 1 200px;font-weight:500">학습이 끝났어요. 내 녹음으로 받아쓰기를 비교해 보세요.</span><button class="btn ok" data-act="sttTry" data-arg="${j.meta.model_id}">써보기</button></div>` : ''}
      ${failed ? `<div class="banner bad"><span style="flex:1">${esc(j.error || '알 수 없는 문제')}</span>${resumeBtn(j)}<button class="btn" data-act="sttReset">설정으로 돌아가기</button></div>` : ''}
      ${canceled ? `<div class="row" style="gap:8px">${resumeBtn(j)}<button class="btn" data-act="sttReset">설정으로 돌아가기</button></div>` : ''}
      ${!finished ? `<div style="display:flex;gap:8px;flex-wrap:wrap">
        ${j.status === 'running' ? '<button class="btn" data-act="sttJob" data-arg="pause">일시정지</button>' : ''}
        ${j.status === 'paused' ? '<button class="btn primary" style="height:44px" data-act="sttJob" data-arg="resume">계속하기</button>' : ''}
        <button class="btn danger" data-act="sttJob" data-arg="cancel">중단하기</button></div>` : ''}
      <div><button class="btn ghost sm" style="padding:0" data-act="toggleLog">${S.showLog ? '▾' : '▸'} 자세한 기록 보기</button>
        ${S.showLog ? `<div class="log" style="margin-top:8px">${esc(j.log_tail.join('\n')) || '아직 기록이 없어요'}</div>` : ''}</div>
    </section>
    <aside class="card tight col-side"><h2>회차별 실력</h2>
      <p class="sub" style="margin:0">시험 문장을 받아써서 틀린 글자 비율을 재요.${base != null ? ` 학습 전에는 <b>${pctText(base)}</b>였어요.` : ''}</p>${cks}</aside></div>
    ${finished && m ? sttResult(m) + reportView(m.report, 'r-') : `<section class="card"><div style="display:flex;align-items:baseline;gap:10px;flex-wrap:wrap"><h2>실시간 지표</h2><span class="small">1초마다 새로 그려요</span></div>
      ${metricGrid('l-', j.metrics || {}) || '<div class="empty small">학습이 시작되면 그래프가 여기에 그려져요.</div>'}</section>`}`;
}

// before and after, in numbers and in the test sentences themselves
function sttResult(m) {
  const r = m.stt;
  if (!r) return '';
  const better = r.base_cer - r.cer;
  const rel = r.base_cer ? better / r.base_cer : 0;
  const verdict = better > 0.0005 ? `틀린 글자가 ${Math.round(rel * 100)}% 줄었어요.` : Math.abs(better) <= 0.0005 ? '학습 전과 거의 같아요.' : '학습 전보다 조금 더 틀려요. 학습 전 모델을 계속 쓰는 게 나아요.';
  const rows = (r.examples || []).map(([ref, before, after]) => {
    const same = (a) => norm(a) === norm(ref);
    return `<tr><td>${esc(ref)}</td><td class="${same(before) ? '' : 'miss'}">${esc(before)}</td><td class="${same(after) ? '' : 'miss'}">${esc(after)}</td></tr>`;
  }).join('');
  return `<section class="card"><h2>얼마나 좋아졌나요</h2>
    <div class="tiles"><div class="tile"><span>학습 전 틀린 글자</span><b>${pctText(r.base_cer)}</b></div>
      <div class="tile"><span>학습 후 (${esc(r.best)})</span><b>${pctText(r.cer)}</b></div>
      <div class="tile"><span>한 줄 평가</span><b style="font-size:15px">${verdict}</b></div></div>
    <p class="small" style="margin:0">${r.test_checked ? '직접 확인한 문장 가운데 학습에 쓰지 않은 것을 시험 문제로 썼어요.' : '확인한 문장이 적어서 자동 받아쓰기를 정답으로 놓고 비교했어요. 숫자보다 아래 예시와 직접 써 본 결과를 믿어 주세요.'}
      가장 잘한 ${esc(r.best)} 결과를 받아쓰기 모델로 저장했어요.</p>
    ${rows ? `<details open><summary class="small" style="cursor:pointer">시험 문장 예시</summary><div style="overflow-x:auto"><table class="kv sttex"><tr><th>정답</th><th>학습 전</th><th>학습 후</th></tr>${rows}</table></div>
      <p class="small">정답과 다른 결과는 색으로 표시했어요 (띄어쓰기와 문장 부호는 따지지 않아요).</p></details>` : ''}</section>`;
}
const norm = (s) => String(s || '').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');

function sttStep4() {
  const st = S.stt;
  const m = S.models.find((x) => x.id === st.active && kindOf(x) === 'stt');
  if (!m) {
    const ready = sttModels().filter((x) => x.status === 'ready');
    return `<section class="card"><h2>어떤 모델을 써볼까요?</h2>${ready.length ? ready.map((x) => `<div class="listrow"><span style="flex:1"><b>${esc(x.name)}</b> <span class="small">${x.stt ? `틀린 글자 ${pctText(x.stt.base_cer)} → ${pctText(x.stt.cer)}` : ''}</span></span><button class="btn sm" data-act="sttTry" data-arg="${x.id}">고르기</button></div>`).join('') : '<div class="empty">아직 만든 받아쓰기 모델이 없어요. 1단계부터 시작해 주세요.</div>'}</section>`;
  }
  const tries = st.tries.map((t) => `<div class="tryrow">
      <div class="row" style="justify-content:space-between"><b>${esc(t.file)}</b><span class="small">${t.sec != null ? fmtLen(t.sec) : ''}</span></div>
      <div class="sttcmp"><div><span class="small">기본 모델</span><p>${t.base ? esc(t.base.text) || '<span class="small">(들리는 말이 없었어요)</span>' : t.err || '받아쓰는 중…'}</p>${t.base ? `<span class="small">${t.base.took}초 · ${t.base.device}</span>` : ''}</div>
        <div class="mine"><span class="small">${esc(m.name)}</span><p>${t.mine ? esc(t.mine.text) || '<span class="small">(들리는 말이 없었어요)</span>' : t.err || '받아쓰는 중…'}</p>${t.mine ? `<span class="small">${t.mine.took}초 · ${t.mine.device}</span>` : ''}</div></div></div>`).join('');
  const onPrep = m.for_prep;
  const repBlock = m.report ? `<div><button class="btn ghost sm" style="padding:0" data-act="sttToggleReport" aria-expanded="${st.showReport}">${st.showReport ? '▾' : '▸'} 학습 결과 보기 (설정 · 지표)</button></div>${st.showReport ? reportView(m.report, 'm-') : ''}` : '';
  return `${sttResult(m)}<div class="row"><section class="card col-main">
      <div><h2>${esc(m.name)}</h2><div class="small">학습 전 모델과 같은 녹음을 받아써서 나란히 보여 드려요.</div></div>
      <div class="drop inline" data-drop="stt"><span style="color:var(--accent)">${I.upload}</span>
        <span style="flex:1 1 220px;display:flex;flex-direction:column;gap:2px"><b>${st.busy ? '받아쓰는 중…' : '받아쓸 녹음을 끌어다 놓으세요'}</b>
        <span class="small">학습에 쓰지 않은 새 녹음으로 해 봐야 정확해요 · WAV, MP3, M4A</span></span>
        <label class="btn">파일 선택<input type="file" hidden accept="audio/*,.wav,.mp3,.m4a,.flac,.ogg" data-change="sttFile"></label></div>
      <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--muted)">자주 나오는 단어 (선택)
        <input class="field" style="height:40px" id="stt-hot" data-input="sttHot" value="${esc(st.hot)}" placeholder="예: 학습 스튜디오, LoRA, 김민지"></label>
      <p class="small" style="margin:0">쉼표로 나눠 적으면 받아쓸 때 그 단어를 먼저 떠올려요. 학습 없이도 효과가 있어서, 기본 모델과 내 모델 모두에 같이 써요.</p>
      ${tries || ''}
    </section>
    <aside class="col-side">
      <section class="card tight"><h2>앱 안에서 쓰기</h2>
        <p class="small" style="margin:0">새 녹음을 정리할 때(문장 자르고 받아쓰기) 이 모델로 받아쓰게 할 수 있어요. TTS 데이터를 만들 때 고칠 글자가 줄어요.</p>
        ${onPrep ? `<span class="pill ok">데이터 정리에 쓰는 중</span><button class="btn ghost sm" data-act="sttUseForPrep" data-arg="off">기본 모델로 되돌리기</button>`
          : `<button class="btn" data-act="sttUseForPrep" data-arg="on">데이터 정리에 이 모델 쓰기</button>`}</section>
      <section class="card tight"><h2>다른 곳에서 쓰기</h2>${sttApiBox(m)}</section>
    </aside></div>
  ${repBlock}
  <div class="actions"><button class="btn" data-act="sttStep" data-arg="1">새로 만들기</button></div>`;
}

function sttApiBox(m) {
  const base = location.origin;
  const py = `from openai import OpenAI
client = OpenAI(base_url="${base}/v1", api_key="studio")
with open("meeting.m4a", "rb") as f:
    r = client.audio.transcriptions.create(model="${m.id}", file=f)
print(r.text)`;
  const curl = `curl ${base}/v1/audio/transcriptions -F file=@meeting.m4a -F model=${m.id}`;
  S.apiSnippets = { py, curl };
  return `<details class="apibox" ${S.showApi ? 'open' : ''}><summary>다른 프로그램에서 부르기</summary>
    <p class="small">학습 스튜디오가 켜져 있는 동안 이 PC의 다른 프로그램에서 이 모델로 받아쓸 수 있어요. OpenAI의 받아쓰기 API와 같은 모양이라 그 라이브러리를 그대로 쓸 수 있어요.</p>
    <div class="snip"><div class="row"><b>Python (openai 라이브러리)</b><button class="btn ghost sm" data-act="copySnippet" data-arg="py">복사</button></div><pre>${esc(py)}</pre></div>
    <div class="snip"><div class="row"><b>curl</b><button class="btn ghost sm" data-act="copySnippet" data-arg="curl">복사</button></div><code>${esc(curl)}</code></div>
    <p class="small"><code>model</code>에 <code>base</code>를 주면 기본 모델로 받아써요. <code>prompt</code>에는 자주 나오는 단어를, <code>response_format</code>에는 <code>text</code>나 <code>verbose_json</code>(시간 포함)을 줄 수 있어요.</p></details>`;
}

async function sttTranscribe(files) {
  const f = files[0];
  const st = S.stt;
  if (!f || st.busy) return;
  const t = { file: f.name, sec: null, base: null, mine: null, err: null };
  st.tries = [t, ...st.tries].slice(0, 5);
  st.busy = true; render();
  const run = (model) => {
    const fd = new FormData();
    fd.append('file', f); fd.append('model_id', model); fd.append('hotwords', st.hot);
    return api('/api/stt/transcribe', { body: fd });
  };
  try {
    t.mine = await run(st.active); t.sec = t.mine.sec; render();
    t.base = await run('base');
  } catch (e) { t.err = esc(e.message); fail(e); }
  st.busy = false; render();
}

Object.assign(A, {
  sttStep: (n) => { S.stt.step = Number(n); if (S.stt.step >= 2) ensureClips(); render(); },
  sttInstall: async () => {
    try { S.stt.install = await api('/api/stt/install', { method: 'POST' }); render(); } catch (e) { fail(e); }
  },
  sttStart: async () => {
    const st = S.stt;
    try {
      const r = await api('/api/train', { body: {
        name: st.name || `${datasetsLabel()} 받아쓰기`, engine: 'whisper', mode: 'train', epochs: st.epochs,
        options: { ...engOpts('whisper'), epochs: st.epochs }, dataset_ids: [...st.picked],
      } });
      st.job = r.job; await refreshModels(); render();
    } catch (e) { fail(e); }
  },
  sttJob: async (act) => {
    try { S.stt.job = await api(`/api/jobs/${S.stt.job.id}/${act}`, { method: 'POST' }); render(); } catch (e) { fail(e); }
  },
  sttReset: () => { S.stt.job = null; render(); },
  sttTry: (mid) => { Object.assign(S.stt, { active: mid, step: 4, tries: [] }); S.view = 'stt'; render(); },
  sttToggleReport: () => { S.stt.showReport = !S.stt.showReport; render(); },
  sttUseForPrep: async (on) => {
    try {
      S.settings = await api(`/api/models/${S.stt.active}/use-for-prep`, { body: { on: on === 'on' } });
      await refreshModels();
      toast(on === 'on' ? '이제 새 녹음을 정리할 때 이 모델로 받아써요.' : '데이터 정리를 기본 받아쓰기 모델로 되돌렸어요.');
      render();
    } catch (e) { fail(e); }
  },
});
