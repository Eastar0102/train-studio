'use strict';
/* 학습 스튜디오 UI · LLM tab: teach a chat model the user's way of talking and answering, then talk to it,
   compare it with the model before training, and take it to Ollama / LM Studio or other programs. */

const LLM_STEPS = [['고르기', '모델과 대화 데이터'], ['다듬기', '배울 대화 확인'], ['학습', '말투와 답변 익히기'], ['써보기', '대화하고 내보내기']];
const llmEngines = () => S.engines.filter((e) => e.kind === 'llm');
const llmModels = () => S.models.filter((m) => kindOf(m) === 'llm');
const llmPicked = () => (S.llm.data || []).filter((d) => S.llm.picked.has(d.id));
const LLM_REC = 100;   // conversations that make a noticeable difference
const KIND_LABEL = { chat: '카카오톡 대화', table: '질문·답변 표', jsonl: 'JSONL', doc: '문서' };

function llmPage() {
  const L = S.llm;
  const body = [llmStep1, llmStep2, llmStep3, llmStep4][L.step - 1]();
  return `<div class="pagehead"><h1>내 말투로 대답하는 LLM 만들기</h1>
    <p class="lead">카카오톡 대화, 자주 받는 질문과 답변, 회사 문서를 넣으면 그 말투와 답하는 방식, 문서 내용을 대화 모델에 가르쳐요.</p></div>
    ${stepper(LLM_STEPS, L.step, 'llmStep')}${body}`;
}

// ------------------------------------------------------------------ step 1
function llmBlock() {
  const e = engineById(S.llm.model);
  if (!e) return '모델을 골라 주세요';
  if (!e.ready) return `${e.name}: ${e.note}`;
  if (!S.llm.picked.size) return '대화 데이터를 하나 이상 골라 주세요';
  return '';
}

function llmStep1() {
  const L = S.llm, e = engineById(L.model);
  const cards = llmEngines().map((x) => {
    const [cls, txt] = engineFit(x);
    const on = L.model === x.id;
    return `<button class="pick ${on ? 'on' : ''}" role="radio" aria-checked="${on}" data-act="llmPick" data-arg="${x.id}">
      <span class="title"><span class="radio"></span>${esc(x.name)}${x.tags.includes('추천') ? '<span class="badge">추천</span>' : ''}</span>
      <span class="desc">${esc(x.desc)}</span>
      <span class="tags">${x.tags.filter((t) => t !== '추천').map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</span>
      <span class="fit ${cls}">${esc(txt)}</span></button>`;
  }).join('');
  const sel = llmPicked();
  const used = sel.reduce((a, d) => a + (d.used || 0), 0);
  const needMe = sel.some((d) => (d.need_me || []).length);
  const checks = [];
  if (e && !e.ready) checks.push([false, `${e.name}: ${e.note}`]);
  if (e && e.fits_gpu === false) checks.push([false, `${e.name}은(는) 이 PC 그래픽카드로는 빠듯해요 (${e.vram_gb}GB 권장). 더 작은 모델을 추천해요.`]);
  if (!S.gpu) checks.push([false, 'NVIDIA 그래픽카드가 있어야 학습할 수 있어요.']);
  if (needMe) checks.push([false, '카카오톡 대화에서 누가 나인지 다음 단계에서 골라 주세요']);
  if (sel.some((d) => d.files.some((f) => f.kind === 'doc' && (f.qa_done || 0) < f.count))) checks.push([true, '문서는 다음 단계에서 기본 모델이 질문과 답을 만들어서 배워요']);
  if (sel.length) checks.push([used >= 10, used >= LLM_REC ? `대화 ${used}개로 학습해요` : used >= 10 ? `대화 ${used}개로도 해 볼 수 있어요. ${LLM_REC}개 넘게 있으면 더 닮아요.` : '대화가 10개 이상 필요해요']);
  else checks.push([false, '아직 고른 데이터가 없어요']);
  checks.push([true, '전화번호·이메일 같은 개인 번호는 자동으로 가려요 (다음 단계에서 끌 수 있어요)']);
  const block = llmBlock();
  return `<div class="row"><div class="col-main">
    <section class="card"><div><h2>어떤 모델에 가르칠까요?</h2><p class="sub">클수록 똑똑하지만 학습이 오래 걸려요. 처음이라면 추천 모델로 시작하세요.</p></div>
      <div class="grid-cards" role="radiogroup" aria-label="기반 모델">${cards}</div>
      <p class="small" style="margin:0">다른 모델을 쓰고 싶다면 <button class="btn ghost sm" style="height:auto;padding:0;color:var(--accent);text-decoration:underline" data-act="view" data-arg="library">모델 다운로드</button>에서 Hugging Face 주소나 PC의 모델 폴더로 추가할 수 있어요.</p>
      ${e && !e.ready ? `<div class="panel"><h3>${esc(e.name)}을(를) 쓰려면 먼저 준비해야 해요</h3>
        <p class="small" style="margin:0">한 번만 하면 돼요. LLM 실행 도구는 모든 LLM이 같이 쓰니, 두 번째 모델부터는 모델 파일만 받아요.</p>${prepBody(e, 'step')}</div>` : ''}</section>
    ${llmDataCard()}
  </div>
  <aside class="col-side">
    <section class="card tight"><h2>선택 요약</h2>
      <div><div class="small">모델</div><b style="font-size:16px">${esc(e ? e.name : '-')}</b></div>
      <div style="display:flex;flex-direction:column;gap:6px"><span class="small">데이터 ${sel.length}개</span>
        <div class="big-num"><b>대화 ${used}개</b><span class="small">/ 권장 ${LLM_REC}개 이상</span></div>
        <div class="bar mid ${used >= LLM_REC ? 'full' : 'low'}"><i style="width:${Math.min(100, Math.round((used / LLM_REC) * 100))}%"></i></div></div></section>
    <section class="card tight"><h2>자동 점검</h2><div class="checks">${checks.map(([ok, t]) => `<div class="check">${ok ? I.check : I.warn}<span>${esc(t)}</span></div>`).join('')}</div></section>
  </aside></div>
  <div class="actions"><div class="right">${block ? `<span class="hint-warn">${esc(block)}</span>` : ''}
    <button class="btn primary" data-act="llmStep" data-arg="2" ${block ? 'disabled' : ''}>배울 대화 확인하러 가기</button></div></div>`;
}

function llmDrop(target) {
  return `<div class="drop inline" data-drop="${target}"><span style="color:var(--accent)">${I.upload}</span>
    <span style="flex:1 1 240px;display:flex;flex-direction:column;gap:2px"><b>${S.llm.uploading ? '파일을 읽는 중…' : '대화나 문서 파일을 끌어다 놓으세요'}</b>
      <span class="small">카카오톡 대화 내보내기(.txt) · 질문·답변 표(.csv, .xlsx) · JSONL · 문서(.pdf, .docx, .md, .txt)</span></span>
    <label class="btn">파일 선택<input type="file" multiple hidden accept=".txt,.csv,.tsv,.xlsx,.jsonl,.json,.pdf,.docx,.md,.markdown" data-change="llmFile" data-arg="${target}"></label></div>
    ${S.llm.needPdf ? llmPdfTool() : ''}`;
}

function llmDataCard() {
  const L = S.llm;
  const rows = (L.data || []).map((d) => {
    const on = L.picked.has(d.id);
    const kinds = [...new Set(d.files.map((f) => KIND_LABEL[f.kind] || f.kind))].join(', ');
    if (S.confirm && S.confirm.id === d.id && S.confirm.what === 'llmds') {
      return `<div class="listrow" style="flex-wrap:wrap"><span class="small" style="flex:1 1 240px;color:var(--ink)">‘${esc(d.name)}’를 지울까요? 넣은 파일이 모두 지워지고 되돌릴 수 없어요.${(d.used_by || []).length ? ` 이 데이터로 만든 모델(${d.used_by.map(esc).join(', ')})은 그대로 쓸 수 있어요.` : ''}</span>
        <button class="btn sm danger" data-act="llmDsDelete" data-arg="${d.id}">지우기</button><button class="btn ghost sm" data-act="cancelConfirm">취소</button></div>`;
    }
    return `<label class="listrow ${on ? 'on' : ''}" style="cursor:pointer;flex-wrap:wrap"><input type="checkbox" ${on ? 'checked' : ''} data-change="llmToggleDs" data-arg="${d.id}">
      <span style="flex:1 1 220px;display:flex;flex-direction:column;gap:2px"><b>${esc(d.name)}</b>
        <span class="small">${esc(kinds) || '파일 없음'} · 파일 ${d.files.length}개 · ${new Date(d.created * 1000).toLocaleDateString('ko-KR')}${(d.used_by || []).length ? ` · 모델 ${d.used_by.length}개에 씀` : ''}</span></span>
      ${(d.need_me || []).length ? '<span class="pill warn">누가 나인지 골라야 해요</span>' : `<span class="pill ${d.used ? 'ok' : ''}">대화 ${d.used}개</span>`}
      <button class="btn ghost sm" style="color:var(--bad)" data-act="llmDsAsk" data-arg="${d.id}" aria-label="${esc(d.name)} 지우기">지우기</button></label>`;
  }).join('');
  return `<section class="card"><div><h2>어떤 대화로 가르칠까요?</h2><p class="sub">여러 개를 함께 골라도 돼요. 넣은 파일은 이 PC 안에만 있어요.</p></div>
    ${rows ? `<div style="display:flex;flex-direction:column;gap:8px">${rows}</div>` : ''}
    ${llmDrop('llm')}
    <details class="apibox"><summary>어떤 파일을 넣을 수 있나요?</summary>
      <p class="small"><b>카카오톡 대화</b>: 대화방 오른쪽 위 메뉴(≡) → 설정(톱니바퀴) → 대화 내용 내보내기 → 텍스트만 보내기. PC·안드로이드·아이폰에서 저장한 파일 모두 돼요. 내가 보낸 메시지가 ‘배울 답’이 되고, 그 앞의 대화가 ‘질문’이 돼요.</p>
      <p class="small"><b>질문·답변 표</b>: 첫 줄에 ‘질문’, ‘답변’이라고 쓴 CSV나 엑셀 파일. 자주 받는 문의와 내 답변처럼 업무용으로 좋아요.</p>
      <p class="small"><b>JSONL</b>: 이미 학습용으로 만든 파일 ({"messages": [...]}, {"instruction", "output"} 같은 형식).</p>
      <p class="small">사실이나 지식을 외우게 하는 데는 학습이 잘 맞지 않아요. 말투, 답하는 방식, 자주 하는 답을 가르치는 데 좋아요.</p></details></section>`;
}

// ------------------------------------------------------------------ step 2
function llmStep2() {
  const sel = llmPicked();
  if (!sel.length) return `<div class="empty">고른 데이터가 없어요. 1단계에서 골라 주세요.</div>`;
  if (sel.some((d) => !S.llm.samples[d.id])) setTimeout(llmLoadSamples);   // came here from another page
  const used = sel.reduce((a, d) => a + (d.used || 0), 0);
  const needMe = sel.some((d) => (d.need_me || []).length);
  const ok = !needMe && used >= 10;
  return `${sel.map(llmDsCard).join('')}
    <div class="actions"><button class="btn" data-act="llmStep" data-arg="1">이전 단계</button>
      <div class="right">${ok ? '' : `<span class="hint-warn">${needMe ? '카카오톡 대화에서 누가 나인지 골라 주세요' : '학습할 대화가 10개 이상 필요해요'}</span>`}
      <button class="btn primary" data-act="llmStep" data-arg="3" ${ok ? '' : 'disabled'}>학습 준비하기</button></div></div>`;
}

function llmDsCard(d) {
  const L = S.llm;
  const files = d.files.map((f) => {
    const who = f.kind === 'chat' ? `<div role="radiogroup" aria-label="${esc(f.name)}에서 나는 누구" class="chips" style="margin-top:6px">
        ${(f.speakers || []).slice(0, 12).map(([n, c]) => `<button class="chip ${f.me === n ? 'on' : ''}" role="radio" aria-checked="${f.me === n}" data-act="llmMe" data-arg="${esc(d.id)}|${esc(f.name)}|${esc(n)}">${esc(n)} <span class="small">${c}</span></button>`).join('')}</div>` : '';
    return `<div class="listrow" style="flex-direction:column;align-items:stretch;gap:2px">
      <div class="row" style="gap:8px"><span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${I.file} ${esc(f.name)}</span>
        <span class="small">${KIND_LABEL[f.kind] || f.kind} · ${f.kind === 'chat' ? `메시지 ${f.count}개` : f.kind === 'doc' ? `${f.pages ? `${f.pages}쪽 · ` : ''}조각 ${f.count}개 · 문답 ${f.qa_count || 0}개` : `${f.count}개`}</span>
        <button class="btn ghost sm" style="color:var(--bad)" data-act="llmRmFile" data-arg="${esc(d.id)}|${esc(f.name)}" aria-label="${esc(f.name)} 빼기">빼기</button></div>
      ${f.kind === 'chat' ? `<span class="small" style="${f.me ? '' : 'color:var(--warn-ink);font-weight:600'}">${f.me ? `‘${esc(f.me)}’의 메시지를 배울 답으로 써요. 다른 사람이면 바꿔 주세요.` : '이 대화에서 나는 누구인가요? 내 메시지를 배울 답으로 써요.'}</span>${who}` : ''}</div>`;
  }).join('');
  const list = L.samples[d.id];
  const limit = L.limit[d.id] || 30;
  const shown = (list || []).slice(0, limit);
  const samples = !list ? '<div class="empty small">불러오는 중…</div>' : !list.length ? '<div class="empty small">아직 배울 대화가 없어요.</div>'
    : shown.map((s) => `<div class="sample ${s.include ? '' : 'off'}">
        <label class="row" style="gap:8px;cursor:pointer"><input type="checkbox" ${s.include ? 'checked' : ''} data-change="llmInc" data-arg="${esc(d.id)}|${s.id}"><span class="small">${s.include ? '학습에 써요' : '빼 둠'}</span></label>
        ${s.messages.slice(-5).map((m, i, a) => `<div class="say ${m.role}${i === a.length - 1 ? ' learn' : ''}"><span class="small">${i === a.length - 1 ? '배울 답' : s.source === 'doc' ? '질문' : m.role === 'user' ? '상대' : '나'}</span><p>${esc(m.content)}</p></div>`).join('')}</div>`).join('');
  return `<section class="card"><div class="row" style="gap:10px;flex-wrap:wrap"><h2 style="flex:1">${esc(d.name)}</h2>
      <span class="pill ${d.used ? 'ok' : ''}">학습할 대화 ${d.used} / ${d.count}</span></div>
    <div style="display:flex;flex-direction:column;gap:8px">${files}</div>
    ${llmQaPanel(d)}
    ${llmDrop('llm:' + d.id)}
    <label class="row" style="gap:8px;cursor:pointer"><input type="checkbox" ${d.mask ? 'checked' : ''} data-change="llmMask" data-arg="${d.id}">
      <span>전화번호·이메일·주민번호·카드·계좌 번호 가리기 <span class="small">([전화번호]처럼 바꿔서 배워요. 모델이 남의 번호를 외워 말하지 않게 해요.)</span></span></label>
    <div><h3 style="font-size:14px;margin-bottom:6px">배울 대화 미리 보기</h3>
      <p class="small" style="margin:0 0 8px">강조된 칸이 모델이 배울 답이에요. 이상한 대화는 체크를 풀어 빼 주세요.</p>
      <div class="samples">${samples}</div>
      ${list && list.length > limit ? `<button class="btn ghost sm" data-act="llmMore" data-arg="${d.id}">${Math.min(60, list.length - limit)}개 더 보기 (${list.length - limit}개 남음)</button>` : ''}</div></section>`;
}

// documents: the base model writes question-answer pairs from each chunk (workers/llm_qa.py)
function llmQaPanel(d) {
  const docs = d.files.filter((f) => f.kind === 'doc');
  if (!docs.length) return '';
  const j = d.qa_job, e = engineById(S.llm.model);
  const chunks = docs.reduce((a, f) => a + f.count, 0), made = docs.reduce((a, f) => a + (f.qa_done || 0), 0);
  const pairs = docs.reduce((a, f) => a + (f.qa_count || 0), 0), left = chunks - made;
  if (j && live(j)) {
    const pct = Math.floor(j.pct || 0);
    return `<div class="panel"><h3>문서로 문답 만드는 중</h3>
      <div class="setup-run"><div class="row" style="justify-content:space-between"><b>${j.status === 'queued' ? '차례 기다리는 중' : `${pct}%`}</b><span class="small">${esc(j.stage || '')}</span></div>
      <div class="bar mid" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100" aria-label="문답 만드는 중"><i style="width:${pct}%"></i></div>
      <div class="row" style="justify-content:space-between"><span class="small">${fmtEta(j.eta_sec)} · 만든 문답은 조각마다 저장돼서 멈춰도 이어서 만들 수 있어요.</span>
        <button class="btn sm" data-act="llmGgufStop" data-arg="${j.id}">멈추기</button></div></div></div>`;
  }
  const mins = Math.max(1, Math.round(left * ((e && e.vram_gb >= 11) ? 30 : 15) / 60));
  const ready = e && e.ready;
  const redo = S.confirm && S.confirm.id === d.id && S.confirm.what === 'qaredo';
  return `<div class="panel"><h3>문서로 문답 만들기</h3>
    <p class="small" style="margin:0">문서는 글을 그대로 외우게 하지 않아요. ${e ? `고른 기본 모델(${esc(e.name)})이` : '기본 모델이'} 조각마다 그 글로 답할 수 있는 질문과 답을 만들고, 그 문답으로 학습해서 문서 내용을 물으면 답하게 돼요.
      다 만든 뒤 아래 미리 보기에서 틀린 문답은 체크를 풀어 빼 주세요.${e && e.id === 'qwen3_1_7b' ? ' 작은 모델은 문답이 엉성할 수 있어서 4B 이상을 추천해요.' : ''}</p>
    <span class="small"><b>조각 ${chunks}개 중 ${made}개</b>에서 문답 ${pairs}개를 만들었어요.</span>
    ${j && j.status === 'failed' ? `<span class="hint-warn">${esc(j.error || '문답을 만들지 못했어요')}</span>` : ''}
    ${!ready ? `<span class="hint-warn">${e ? `${esc(e.name)}을(를) 먼저 준비해야 문답을 만들 수 있어요.` : '1단계에서 기본 모델을 골라 주세요.'}</span>` : ''}
    ${redo ? `<div class="note warnnote"><span>만든 문답 ${pairs}개를 모두 지우고 처음부터 다시 만들어요. 빼 둔 표시도 사라져요.</span>
      <span class="row"><button class="btn sm danger" data-act="llmQa" data-arg="${d.id}|redo">다시 만들기</button><button class="btn ghost sm" data-act="cancelConfirm">취소</button></span></div>`
    : `<div class="row" style="gap:8px;flex-wrap:wrap">
      ${left > 0 ? `<button class="btn primary sm" data-act="llmQa" data-arg="${d.id}" ${ready ? '' : 'disabled'}>${made ? '남은 조각 이어서 만들기' : '문답 만들기'} (약 ${mins}분)</button>` : ''}
      ${made ? `<button class="btn ghost sm" data-act="llmQaRedoAsk" data-arg="${d.id}" ${ready ? '' : 'disabled'}>처음부터 다시 만들기</button>` : ''}
      ${!ready && e ? '<button class="btn sm" data-act="llmStep" data-arg="1">준비하러 가기</button>' : ''}</div>`}
  </div>`;
}

function llmPdfTool() {
  const j = S.llm.pdfJob;
  if (j && live(j)) return '<div class="note"><span>PDF 읽기 도구를 설치하는 중이에요…</span></div>';
  return `<div class="note warnnote"><span>PDF에서 글자를 읽으려면 작은 도구(pypdf, 1MB 정도)를 앱에 설치해야 해요. 한 번만 하면 돼요.${j && j.status === 'failed' ? ` 설치하지 못했어요: ${esc(j.error || '')}` : ''}</span>
    <button class="btn sm primary" data-act="llmPdfTool">PDF 읽기 도구 설치</button></div>`;
}

// ------------------------------------------------------------------ step 3
function llmStep3() {
  const L = S.llm, e = engineById(L.model);
  if (L.job) return llmProgress();
  if (!e) return '<div class="empty">모델을 골라 주세요.</div>';
  const used = llmPicked().reduce((a, d) => a + (d.used || 0), 0);
  return `<section class="card"><h2>학습 준비</h2>
    <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--muted);max-width:420px">모델 이름
      <input class="field" style="height:40px" id="llm-name" data-input="llmName" value="${esc(L.name)}" placeholder="${esc(llmDefaultName())}"></label>
    <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--muted)">기본 지시 (선택)
      <textarea class="field" style="min-height:72px;padding:10px;resize:vertical" id="llm-system" data-input="llmSystem" placeholder="예: 너는 ○○ 가게 직원이야. 손님에게 짧고 친절하게 존댓말로 대답해.">${esc(L.system)}</textarea></label>
    <p class="small" style="margin:0">모든 대화 앞에 붙는 말이에요. 학습할 때와 쓸 때 똑같이 붙어요. 비워 둬도 돼요.</p>
    <div class="note"><span style="color:var(--accent)">${I.info}</span><span>${esc(e.name)} · 대화 ${used}개로 학습해요. 일부는 학습에 쓰지 않고 남겨 뒀다가, 처음 보는 대화에도 잘 답하는지 재는 데 써요.
      학습 전후에 같은 질문에 어떻게 답하는지도 비교해서 보여 드려요. ${esc(e.train_time)} 걸려요.</span></div>
    ${!e.ready ? `<div class="note warnnote"><span>${esc(e.note)}</span><button class="btn sm" data-act="llmStep" data-arg="1">준비하러 가기</button></div>` : ''}
    ${advanced(e)}
  </section>
  <div class="actions"><button class="btn" data-act="llmStep" data-arg="2">이전 단계</button>
    <div class="right"><button class="btn primary" data-act="llmStart" ${e.ready && used >= 10 ? '' : 'disabled'}>학습 시작</button></div></div>`;
}
const llmDefaultName = () => `${llmPicked().map((d) => d.name).join(', ') || '내'} 말투`;

function llmProgress() {
  const j = S.llm.job;
  const done = j.status === 'done', failed = j.status === 'failed', canceled = j.status === 'canceled';
  const finished = done || failed || canceled;
  const m = S.models.find((x) => x.id === j.meta.model_id);
  const title = done ? '학습 완료' : failed ? '학습이 멈췄어요' : canceled ? '학습을 중단했어요' : j.status === 'paused' ? '일시정지됨' : j.status === 'queued' ? '순서를 기다리는 중' : '말투와 답변을 익히는 중';
  const stages = ((engineById(j.meta.engine) || {}).stages || []).map(([l, a, b]) => {
    const s = j.pct >= b ? 'done' : j.pct > a ? 'run' : '';
    return `<div class="stage ${s}"><i></i><span>${l}</span><em>${s === 'done' ? '완료' : s === 'run' ? '진행 중' : '대기'}</em></div>`;
  }).join('');
  const vals = (j.metrics || {}).llm_val || [];
  const base = vals.length && vals[0][0] === 0 ? vals[0][1] : null;
  const cks = (j.checkpoints || []).map((ck, i) => {
    const v = vals[base != null ? i + 1 : i];
    return `<div class="listrow"><span style="flex:1">${esc(ck.name)}</span><span class="small" style="font-variant-numeric:tabular-nums">시험 대화 오차 ${v ? fmtNum(v[1]) : '-'}</span></div>`;
  }).join('') || `<div class="empty small">${finished ? '저장된 중간 결과가 없어요' : '한 번 다 보고 나면 여기에 적어요'}</div>`;
  return `<div class="row"><section class="card col-main" style="padding:24px">
      <div style="display:flex;align-items:baseline;gap:12px;flex-wrap:wrap"><h2>${title}</h2><span class="small">${finished ? '' : esc(j.stage) + ' · ' + fmtEta(j.eta_sec)}</span></div>
      <div class="pct"><b>${Math.floor(j.pct)}</b><span>%</span></div>
      <div class="bar big ${done ? 'full' : ''}" role="progressbar" aria-valuenow="${Math.floor(j.pct)}" aria-valuemin="0" aria-valuemax="100" aria-label="학습 진행률"><i style="width:${j.pct}%"></i></div>
      <div style="display:flex;flex-direction:column;gap:10px">${stages}</div>
      ${!finished ? liveTiles(j) : ''}
      ${done ? `<div class="banner">${I.checkW}<span style="flex:1 1 200px;font-weight:500">학습이 끝났어요. 학습 전 모델과 나란히 대화해 보세요.</span><button class="btn ok" data-act="llmTry" data-arg="${j.meta.model_id}">써보기</button></div>` : ''}
      ${failed ? `<div class="banner bad"><span style="flex:1">${esc(j.error || '알 수 없는 문제')}</span>${resumeBtn(j)}<button class="btn" data-act="llmReset">설정으로 돌아가기</button></div>` : ''}
      ${canceled ? `<div class="row" style="gap:8px">${resumeBtn(j)}<button class="btn" data-act="llmReset">설정으로 돌아가기</button></div>` : ''}
      ${!finished ? `<div style="display:flex;gap:8px;flex-wrap:wrap">
        ${j.status === 'running' ? '<button class="btn" data-act="llmJob" data-arg="pause">일시정지</button>' : ''}
        ${j.status === 'paused' ? '<button class="btn primary" style="height:44px" data-act="llmJob" data-arg="resume">계속하기</button>' : ''}
        <button class="btn danger" data-act="llmJob" data-arg="cancel">중단하기</button></div>` : ''}
      <div><button class="btn ghost sm" style="padding:0" data-act="toggleLog">${S.showLog ? '▾' : '▸'} 자세한 기록 보기</button>
        ${S.showLog ? `<div class="log" style="margin-top:8px">${esc(j.log_tail.join('\n')) || '아직 기록이 없어요'}</div>` : ''}</div>
    </section>
    <aside class="card tight col-side"><h2>회차별 실력</h2>
      <p class="sub" style="margin:0">학습에 쓰지 않은 대화의 답을 얼마나 틀리게 예상하는지 재요. 낮을수록 좋아요.${base != null ? ` 학습 전에는 <b>${fmtNum(base)}</b>였어요.` : ''}</p>${cks}</aside></div>
    ${finished && m ? llmResult(m) + reportView(m.report, 'r-') : `<section class="card"><div style="display:flex;align-items:baseline;gap:10px;flex-wrap:wrap"><h2>실시간 지표</h2><span class="small">1초마다 새로 그려요</span></div>
      ${metricGrid('l-', j.metrics || {}) || '<div class="empty small">학습이 시작되면 그래프가 여기에 그려져요.</div>'}</section>`}`;
}

// before and after, in numbers and in the answers themselves
function llmResult(m) {
  const r = m.llm;
  if (!r) return '';
  const best = (r.history || []).find((h) => `${h[0]}회` === r.best);
  const bv = best ? best[1] : null;
  const verdict = r.base_val == null || bv == null ? '시험 대화가 적어서 숫자로는 재지 않았어요. 아래 답변을 비교해 보세요.'
    : bv < r.base_val * 0.97 ? `처음 보는 대화의 답을 학습 전보다 ${Math.round((1 - bv / r.base_val) * 100)}% 덜 틀리게 예상해요.`
      : '숫자로는 학습 전과 큰 차이가 없어요. 대화를 더 넣거나 반복을 늘려 보세요.';
  const rows = (r.examples || []).map((x) => {
    const q = x.q.filter((y) => y.role === 'user').slice(-1)[0];
    return `<tr><td>${esc(q ? q.content : '')}</td><td>${esc(x.base)}</td><td class="mine">${esc(x.after)}</td><td>${esc(x.want)}</td></tr>`;
  }).join('');
  return `<section class="card"><h2>얼마나 달라졌나요</h2>
    <div class="tiles"><div class="tile"><span>학습 전 시험 대화 오차</span><b>${fmtNum(r.base_val)}</b></div>
      <div class="tile"><span>학습 후 (${esc(r.best)})</span><b>${fmtNum(bv)}</b></div>
      <div class="tile"><span>한 줄 평가</span><b style="font-size:15px">${verdict}</b></div></div>
    <p class="small" style="margin:0">가장 잘한 ${esc(r.best)} 결과를 기본으로 골라 뒀어요.${r.skipped ? ` 너무 길어서 뺀 대화가 ${r.skipped}개 있어요.` : ''}</p>
    ${rows ? `<details open><summary class="small" style="cursor:pointer">같은 질문, 학습 전과 후</summary><div style="overflow-x:auto"><table class="kv sttex llmex"><tr><th>질문</th><th>학습 전</th><th>학습 후</th><th>실제 내 답</th></tr>${rows}</table></div>
      <p class="small">학습에 쓰지 않은 대화예요. 학습 후 답이 실제 내 답과 말투가 비슷해졌는지 보세요.</p></details>` : ''}</section>`;
}

// ------------------------------------------------------------------ step 4
function llmStep4() {
  const L = S.llm;
  const m = S.models.find((x) => x.id === L.active && kindOf(x) === 'llm');
  if (!m) {
    const ready = llmModels().filter((x) => x.status === 'ready');
    return `<section class="card"><h2>어떤 모델과 대화할까요?</h2>${ready.length ? ready.map((x) => `<div class="listrow"><span style="flex:1"><b>${esc(x.name)}</b> <span class="small">${esc((engineById(x.engine) || {}).name || x.engine)} · 대화 ${x.clip_count}개로 학습</span></span><button class="btn sm" data-act="llmTry" data-arg="${x.id}">고르기</button></div>`).join('') : '<div class="empty">아직 만든 대화 모델이 없어요. 1단계부터 시작해 주세요.</div>'}</section>`;
  }
  const cks = m.checkpoints || [];
  const cur = L.ck || m.preferred || (cks.slice(-1)[0] || {}).name;
  const chips = cks.length > 1 ? `<div class="chips" role="radiogroup" aria-label="쓸 학습 결과">${cks.map((c) => `<button class="chip ${cur === c.name ? 'on' : ''}" role="radio" aria-checked="${cur === c.name}" data-act="llmCk" data-arg="${esc(c.name)}">${esc(c.name)}${m.preferred === c.name ? ' · 추천' : ''}</button>`).join('')}</div>` : '';
  const bubbles = L.chat.map((x, i) => x.role === 'user' ? `<div class="bubble me"><p>${esc(x.content)}</p></div>`
    : `<div class="answers ${L.compare ? 'two' : ''}"><div class="bubble bot"><span class="small">${esc(m.name)}</span><p id="llm-a-${i}">${esc(x.content) || (x.pending ? '…' : '')}</p>${x.info ? `<span class="small">${esc(x.info)}</span>` : ''}</div>
      ${L.compare ? `<div class="bubble base"><span class="small">학습 전 ${esc((engineById(m.engine) || {}).name || '')}</span><p id="llm-b-${i}">${esc(x.base || '') || (x.pending ? '…' : '')}</p></div>` : ''}</div>`).join('');
  const temps = [[0.2, '정확하게'], [0.7, '보통'], [1.0, '다양하게']].map(([v, t]) =>
    `<button class="chip ${L.temp === v ? 'on' : ''}" role="radio" aria-checked="${L.temp === v}" data-act="llmTemp" data-arg="${v}">${t}</button>`).join('');
  const repBlock = m.report ? `<div><button class="btn ghost sm" style="padding:0" data-act="llmToggleReport" aria-expanded="${L.showReport}">${L.showReport ? '▾' : '▸'} 학습 결과 보기 (설정 · 지표 · 전후 비교)</button>${L.showReport ? llmResult(m) + reportView(m.report, 'm-') : ''}</div>` : '';
  return `<div class="row"><section class="card col-main">
      <div class="row" style="gap:10px;flex-wrap:wrap"><div style="flex:1 1 240px"><h2>${esc(m.name)}</h2><div class="small">${m.system ? `기본 지시: ${esc(m.system)}` : '기본 지시 없이 학습했어요.'}</div></div>
        <label class="row" style="gap:6px;cursor:pointer;font-size:13px"><input type="checkbox" ${L.compare ? 'checked' : ''} data-change="llmCompare">학습 전 모델과 나란히</label></div>
      ${chips}
      <div class="chat" id="llm-chat">${bubbles || '<div class="empty small">아래에 말을 걸어 보세요. 학습한 대화와 비슷한 상황을 물어보면 차이가 잘 보여요.</div>'}</div>
      <div class="composer"><textarea class="field" id="llm-msg" data-input="llmMsg" data-enter="llmSend" data-plain="1" placeholder="메시지 입력 · Enter로 보내기, Shift+Enter로 줄 바꾸기" ${L.busy ? 'disabled' : ''}>${esc(L.msg)}</textarea>
        <button class="btn primary" data-act="llmSend" ${L.busy ? 'disabled' : ''}>${L.busy ? '답하는 중…' : '보내기'}</button></div>
      <div class="row" style="gap:10px;flex-wrap:wrap"><span class="small">답변</span><div class="chips" role="radiogroup" aria-label="답변 다양성">${temps}</div><span style="flex:1"></span>
        ${L.chat.length ? '<button class="btn ghost sm" data-act="llmClear">대화 지우기</button>' : ''}</div>
      <p class="small" style="margin:0">처음 말을 걸 때 모델을 불러오느라 잠시 걸려요. 학습 중에는 그래픽카드 대신 CPU로 답해서 느려요.</p>
    </section>
    <aside class="col-side">
      <section class="card tight"><h2>Ollama · LM Studio에서 쓰기</h2>${llmGguf(m)}</section>
      <section class="card tight"><h2>다른 프로그램에서 쓰기</h2>${llmApiBox(m)}</section>
    </aside></div>
  ${repBlock}
  <div class="actions"><button class="btn" data-act="llmStep" data-arg="1">새로 만들기</button></div>`;
}

function llmGguf(m) {
  const j = S.llm.gguf[m.id];
  const e = engineById(m.engine) || {};
  const gb = e.base_gb;
  const g = m.gguf;
  if (j && live(j)) {
    const pct = Math.floor(j.pct || 0);
    return `<div class="setup-run"><div class="row" style="justify-content:space-between"><b>${j.status === 'queued' ? '차례 기다리는 중' : `${pct}%`}</b><span class="small">${esc(j.stage || '')}</span></div>
      <div class="bar mid" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100" aria-label="GGUF 만드는 중"><i style="width:${pct}%"></i></div>
      <button class="btn sm" data-act="llmGgufStop" data-arg="${j.id}">멈추기</button></div>`;
  }
  const how = `<p class="small" style="margin:0">Ollama와 LM Studio가 읽는 GGUF 파일 하나로 만들어요. 학습한 부분을 기본 모델에 합쳐서 8비트로 줄여요 (원래와 거의 같은 품질).</p>`;
  if (!g) {
    return `${how}${j && j.status === 'failed' ? `<span class="hint-warn">${esc(j.error || '만들지 못했어요')}</span>` : ''}
      <button class="btn" data-act="llmGguf" data-arg="${m.id}" ${e.ready ? '' : 'disabled'}>GGUF 파일 만들기${gb ? ` (약 ${(gb * 0.53).toFixed(1)}GB)` : ''}</button>
      <p class="small" style="margin:0">몇 분~수십 분 걸리고, 그동안 잠깐 ${gb ? `${(gb * 1.6).toFixed(0)}GB` : '모델 크기의 1.6배'} 정도 저장 공간을 써요.</p>`;
  }
  const stale = g.checkpoint && m.preferred && g.checkpoint !== m.preferred;
  return `<div class="row" style="gap:6px"><span class="pill ok">만들어 둠</span><span class="small">${esc(g.checkpoint || '')} · ${fmtMB(g.size_mb)}</span></div>
    ${stale ? `<span class="small" style="color:var(--warn-ink)">지금 추천 결과(${esc(m.preferred)})와 다른 결과로 만들었어요.</span>` : ''}
    <div class="row" style="gap:6px;flex-wrap:wrap"><button class="btn sm" data-act="llmGgufReveal" data-arg="${m.id}">폴더 열기</button>
      <button class="btn sm primary" data-act="llmOllama" data-arg="${m.id}" ${S.llm.ollamaBusy ? 'disabled' : ''}>${S.llm.ollamaBusy ? '등록하는 중…' : m.ollama ? 'Ollama에 다시 등록' : 'Ollama에 등록'}</button>
      <button class="btn ghost sm" data-act="llmGguf" data-arg="${m.id}">다시 만들기</button></div>
    ${m.ollama ? `<div class="snip"><div class="row"><b>Ollama에서 실행</b><button class="btn ghost sm" data-act="llmCopy" data-arg="ollama run ${esc(m.ollama)}">복사</button></div><code>ollama run ${esc(m.ollama)}</code></div>` : ''}
    <p class="small" style="margin:0">LM Studio는 내 모델 폴더(My Models)에 이 .gguf 파일을 넣거나, 터미널에서 <code>lms import</code>로 가져오면 돼요.</p>`;
}

function llmApiBox(m) {
  const base = location.origin;
  const py = `from openai import OpenAI
client = OpenAI(base_url="${base}/v1", api_key="studio")
r = client.chat.completions.create(
    model="${m.id}",
    messages=[{"role": "user", "content": "안녕하세요"}],
)
print(r.choices[0].message.content)`;
  const curl = `curl ${base}/v1/chat/completions -H "Content-Type: application/json" -d "{\\"model\\": \\"${m.id}\\", \\"messages\\": [{\\"role\\": \\"user\\", \\"content\\": \\"안녕하세요\\"}]}"`;
  S.apiSnippets = { py, curl };
  return `<details class="apibox" ${S.showApi ? 'open' : ''}><summary>다른 프로그램에서 부르기</summary>
    <p class="small">학습 스튜디오가 켜져 있는 동안 이 PC의 다른 프로그램에서 이 모델과 대화할 수 있어요. OpenAI의 대화 API와 같은 모양이라 그 라이브러리를 그대로 쓸 수 있어요.</p>
    <div class="snip"><div class="row"><b>Python (openai 라이브러리)</b><button class="btn ghost sm" data-act="copySnippet" data-arg="py">복사</button></div><pre>${esc(py)}</pre></div>
    <div class="snip"><div class="row"><b>curl</b><button class="btn ghost sm" data-act="copySnippet" data-arg="curl">복사</button></div><code>${esc(curl)}</code></div>
    <p class="small"><code>stream: true</code>로 한 글자씩 받을 수 있어요. <code>system</code> 메시지를 넣으면 기본 지시 대신 써요. <code>checkpoint</code>에 <code>base</code>를 주면 학습 전 모델로 답해요.</p></details>`;
}

// ------------------------------------------------------------------ talking to the server
async function llmStream(mid, messages, checkpoint, onDelta) {
  const r = await fetch(`/api/models/${mid}/chat`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ messages, checkpoint, temperature: S.llm.temp }) });
  if (!r.ok) { const d = await r.json().catch(() => null); throw new Error((d && d.detail) || `요청 실패 (${r.status})`); }
  const reader = r.body.getReader(), dec = new TextDecoder();
  let buf = '', last = null;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, i); buf = buf.slice(i + 1);
      if (!line.trim()) continue;
      const ev = JSON.parse(line);
      if (ev.error) throw new Error(ev.error);
      if (ev.delta) onDelta(ev.delta);
      if (ev.done) last = ev;
    }
  }
  return last;
}

function llmPaint(id, text) {
  const el = document.getElementById(id);
  if (el) { el.textContent = text; const box = document.getElementById('llm-chat'); if (box) box.scrollTop = box.scrollHeight; } else render();
}

async function llmUpload(files, target) {
  const L = S.llm;
  if (!files.length || L.uploading) return;
  L.uploading = true; render();
  try {
    let did = target && target.includes(':') ? target.split(':')[1] : null;
    if (!did) did = (await api('/api/llm/data', { body: { name: files[0].name.replace(/\.[^.]+$/, '') } })).id;
    const fd = new FormData();
    for (const f of files) fd.append('files', f);
    const r = await api(`/api/llm/data/${did}/files`, { body: fd });
    const bad = r.report.filter((x) => !x.ok);
    if (bad.some((x) => x.need_tool === 'pypdf')) L.needPdf = true;
    const docs = r.report.filter((x) => x.ok && x.kind === 'doc');
    if (bad.length) toast(bad.map((x) => `${x.file}: ${x.message}`).join(' · '));
    else if (docs.length) toast(`문서 ${docs.length}개를 넣었어요 (조각 ${docs.reduce((a, x) => a + x.count, 0)}개). 2단계에서 문답을 만들어요.`);
    else toast(`대화 ${r.dataset.count}개를 찾았어요.`);
    if (!r.dataset.files.length) await api(`/api/llm/data/${did}`, { method: 'DELETE' });
    else { L.picked.add(did); delete L.samples[did]; }
    await refreshLlmData();
    if (L.step === 2) llmLoadSamples();
  } catch (e) { fail(e); }
  L.uploading = false; render();
}

async function llmLoadSamples(force) {
  for (const d of llmPicked()) {
    if (S.llm.samples[d.id] && !force) continue;
    S.llm.samples[d.id] = await api(`/api/llm/data/${d.id}/samples`).catch(() => []);
  }
  render();
}

function llmSetDs(d) {
  const L = S.llm;
  L.data = L.data.map((x) => (x.id === d.id ? { ...x, ...d } : x));
}

// ------------------------------------------------------------------ models the user adds (모델 다운로드 page)
function llmAddBox() {
  const B = S.llmAdd, hub = B.source === 'hub', r = B.res;
  let res = '';
  if (r && !r.ok) {
    res = `<div class="note warnnote" role="alert"><span style="display:flex;flex-direction:column;gap:4px"><b>${esc(r.repo || r.path || r.name)}은(는) 추가할 수 없어요</b>
      ${r.problems.map((x) => `<span>${esc(x)}</span>`).join('')}</span></div>`;
  } else if (r) {
    const fit = r.fits_gpu === false ? ' · <b style="color:var(--bad)">이 PC 그래픽카드로는 빠듯해요</b>' : r.fits_gpu ? ' · 이 PC에서 돼요' : '';
    res = `<div class="panel" style="display:flex;flex-direction:column;gap:8px"><b>학습할 수 있는 모델이에요</b>
      <span class="small">${esc(r.arch)} 구조 · 약 ${r.params_b.toFixed(1)}B · 파일 ${r.gb}GB · 학습에 그래픽카드 메모리 약 ${r.vram_gb}GB${fit}</span>
      <span class="small">라이선스 · ${esc(r.license)}${r.commercial === false ? ' (돈을 받는 일에는 쓸 수 없을 수 있어요)' : ''}</span>
      <span class="small">${hub ? `확인한 지금의 버전(${esc(r.revision.slice(0, 8))})으로 고정해서, 추가한 뒤 ‘준비하기’를 누르면 약 ${r.gb}GB를 받아요.` : '폴더는 복사하지 않고 그 자리에서 써요. 폴더를 옮기거나 지우면 다시 추가해야 해요.'}</span>
      <label class="small">목록에 보일 이름<input class="field" style="height:38px" data-input="llmAddName" value="${esc(B.name)}" maxlength="60" data-enter="llmAddGo"></label>
      <div class="row"><button class="btn primary sm" data-act="llmAddGo" ${B.busy ? 'disabled' : ''}>목록에 추가</button><button class="btn ghost sm" data-act="llmAddClear">취소</button></div></div>`;
  }
  return `<div class="addbase" id="llm-add"><div><h3 style="margin:0 0 4px">목록에 없는 모델 추가하기</h3>
      <p class="small" style="margin:0">Hugging Face의 대화용 모델이나 이미 받아 둔 모델 폴더를 넣으면, 이 PC에서 학습할 수 있는지 먼저 확인해요. 지금은 Llama, Mistral, Qwen2·Qwen3, Gemma 1·2·3, EXAONE 4.0 계열의 원본(safetensors) 모델을 쓸 수 있어요. Ollama용 GGUF 파일은 학습 재료가 될 수 없어요.</p></div>
    <div class="chips" role="radiogroup" aria-label="어디에서 가져올까요">${[['hub', 'Hugging Face 주소'], ['folder', '내 PC의 폴더']].map(([k, l]) => `<button class="chip ${B.source === k ? 'on' : ''}" role="radio" aria-checked="${B.source === k}" data-act="llmAddSource" data-arg="${k}">${l}</button>`).join('')}</div>
    <div class="row" style="gap:8px"><input class="field" style="flex:1;height:40px" data-input="llmAddWhere" data-enter="llmAddCheck" value="${esc(B.where)}"
        aria-label="${hub ? 'Hugging Face 모델 주소' : '모델 폴더 경로'}" placeholder="${hub ? '예: Qwen/Qwen2.5-7B-Instruct 또는 huggingface.co 주소' : '예: D:\\models\\Qwen2.5-7B-Instruct (탐색기 주소창의 경로)'}">
      <button class="btn sm" data-act="llmAddCheck" ${B.busy ? 'disabled' : ''}>${B.busy ? '확인하는 중…' : '확인하기'}</button></div>
    ${res}</div>`;
}

function llmBaseRemove(e) {
  if (S.confirm && S.confirm.id === e.id && S.confirm.what === 'llmbase') {
    return `<div class="note warnnote"><span>${e.custom.source === 'hub' ? '목록에서 빼고 받아 둔 모델 파일도 지워요. 되돌릴 수 없어요.' : '목록에서만 빼요. PC의 폴더는 그대로 둬요.'}</span>
      <span class="row"><button class="btn sm danger" data-act="llmBaseRemove" data-arg="${e.id}">빼기</button><button class="btn ghost sm" data-act="cancelConfirm">취소</button></span></div>`;
  }
  return `<div class="row"><span style="flex:1"></span><button class="btn ghost sm" style="color:var(--bad)" data-act="llmBaseAsk" data-arg="${e.id}">목록에서 빼기</button></div>`;
}

Object.assign(A, {
  llmAddSource: (k) => { Object.assign(S.llmAdd, { source: k, where: '', res: null }); render(); },
  llmAddClear: () => { Object.assign(S.llmAdd, { where: '', res: null, name: '' }); render(); },
  llmAddCheck: async () => {
    const B = S.llmAdd;
    if (!B.where.trim()) return toast(B.source === 'hub' ? 'Hugging Face 모델 이름이나 주소를 넣어 주세요.' : '모델 폴더 경로를 넣어 주세요.');
    B.busy = true; B.res = null; render();
    try { B.res = await api('/api/llm/bases/check', { body: { source: B.source, where: B.where } }); B.name = B.res.name || ''; }
    catch (e) { fail(e); }
    finally { B.busy = false; render(); }
  },
  llmAddGo: async () => {
    const B = S.llmAdd;
    B.busy = true; render();
    try {
      const e = await api('/api/llm/bases', { body: { source: B.source, where: B.where, name: B.name } });
      Object.assign(B, { where: '', res: null, name: '' });
      S.engines = await api('/api/engines'); await refreshModelFiles();
      S.llm.model = e.id;
      toast(e.ready ? `‘${e.name}’을(를) 추가했어요. LLM 탭에서 고를 수 있어요.` : `‘${e.name}’을(를) 추가했어요. ‘준비하기’를 누르면 쓸 수 있게 해 둬요.`);
    } catch (e) { fail(e); }
    finally { B.busy = false; render(); }
  },
  llmBaseAsk: (id) => { S.confirm = { id, what: 'llmbase' }; render(); },
  llmBaseRemove: async (id) => {
    try {
      const r = await api(`/api/llm/bases/${id}`, { method: 'DELETE' });
      S.confirm = null;
      if (S.llm.model === id) S.llm.model = 'qwen3_4b';
      S.engines = await api('/api/engines'); await refreshModelFiles();
      toast(r.freed_mb >= 1 ? `목록에서 뺐어요. ${fmtMB(r.freed_mb)}를 비웠어요.` : '목록에서 뺐어요.'); render();
    } catch (e) { S.confirm = null; render(); fail(e); }
  },
});

Object.assign(A, {
  llmStep: (n) => { S.llm.step = Number(n); if (S.llm.step === 2) llmLoadSamples(); render(); },
  llmPick: (id) => { S.llm.model = id; render(); },
  llmDsAsk: (id) => { S.confirm = { id, what: 'llmds' }; render(); },
  llmDsDelete: async (id) => {
    try { await api(`/api/llm/data/${id}`, { method: 'DELETE' }); S.llm.picked.delete(id); S.confirm = null; await refreshLlmData(); toast('지웠어요.'); render(); }
    catch (e) { S.confirm = null; render(); fail(e); }
  },
  llmMe: async (arg) => {
    const [did, file, who] = arg.split('|');
    try { llmSetDs(await api(`/api/llm/data/${did}`, { method: 'PATCH', body: { me: { [file]: who } } })); await llmLoadSamples(true); } catch (e) { fail(e); }
  },
  llmRmFile: async (arg) => {
    const [did, file] = arg.split('|');
    try { llmSetDs(await api(`/api/llm/data/${did}/files/${encodeURIComponent(file)}`, { method: 'DELETE' })); await llmLoadSamples(true); } catch (e) { fail(e); }
  },
  llmMore: (did) => { S.llm.limit[did] = (S.llm.limit[did] || 30) + 60; render(); },
  llmStart: async () => {
    const L = S.llm, e = engineById(L.model);
    const opts = { ...engOpts(e.id) };
    if (L.epochs != null) opts.epochs = L.epochs;
    try {
      const r = await api('/api/train', { body: { name: L.name.trim() || llmDefaultName(), engine: e.id, mode: 'train',
        options: opts, dataset_ids: [...L.picked], system: L.system } });
      L.job = r.job; await refreshModels(); render();
    } catch (err) { fail(err); }
  },
  llmJob: async (act) => {
    try { S.llm.job = await api(`/api/jobs/${S.llm.job.id}/${act}`, { method: 'POST' }); render(); } catch (e) { fail(e); }
  },
  llmReset: () => { S.llm.job = null; render(); },
  llmTry: (mid) => { Object.assign(S.llm, { active: mid, step: 4, chat: [], ck: null, msg: '' }); S.view = 'llm'; render(); },
  llmReport: (mid) => { A.llmTry(mid); S.llm.showReport = true; render(); },
  llmToggleReport: () => { S.llm.showReport = !S.llm.showReport; render(); },
  llmCk: (name) => { S.llm.ck = name; render(); },
  llmTemp: (v) => { S.llm.temp = Number(v); render(); },
  llmClear: () => { S.llm.chat = []; render(); },
  llmSend: async () => {
    const L = S.llm, text = (L.msg || '').trim();
    if (!text || L.busy) return;
    const m = S.models.find((x) => x.id === L.active);
    const ck = L.ck || m.preferred || null;
    const hist = (key) => L.chat.map((x) => (x.role === 'user' ? x : { role: 'assistant', content: x[key] || '' }));
    const mine = [...hist('content'), { role: 'user', content: text }];
    const base = [...hist('base'), { role: 'user', content: text }];
    L.chat.push({ role: 'user', content: text });
    const a = { role: 'assistant', content: '', base: '', pending: true };
    L.chat.push(a);
    const i = L.chat.length - 1;
    L.msg = ''; L.busy = true; render();
    try {
      const r = await llmStream(m.id, mine, ck, (d) => { a.content += d; llmPaint(`llm-a-${i}`, a.content); });
      a.info = r ? `${r.took}초 · ${r.device}` : '';
      if (L.compare) await llmStream(m.id, base, 'base', (d) => { a.base += d; llmPaint(`llm-b-${i}`, a.base); });
    } catch (e) { if (!a.content) a.content = `(답하지 못했어요: ${e.message})`; fail(e); }
    a.pending = false; L.busy = false; render();
    const box = document.getElementById('llm-chat'); if (box) box.scrollTop = box.scrollHeight;
    const inp = document.getElementById('llm-msg'); if (inp) inp.focus();
  },
  llmGguf: async (mid) => {
    try { S.llm.gguf[mid] = await api(`/api/models/${mid}/gguf`, { method: 'POST' }); await refreshModels(); render(); } catch (e) { fail(e); }
  },
  llmQa: async (arg) => {
    const [did, redo] = arg.split('|');
    try {
      const j = await api(`/api/llm/data/${did}/qa`, { body: { engine: S.llm.model, redo: redo === 'redo' } });
      S.confirm = null;
      if (redo) delete S.llm.samples[did];
      llmSetDs({ id: did, qa_job: j }); render();
      toast('문답을 만들기 시작했어요. 다른 화면으로 가도 계속 만들어요.');
    } catch (e) { S.confirm = null; render(); fail(e); }
  },
  llmQaRedoAsk: (did) => { S.confirm = { id: did, what: 'qaredo' }; render(); },
  llmPdfTool: async () => {
    try {
      let j = S.llm.pdfJob = await api('/api/llm/pdf-tool', { method: 'POST' }); render();
      while (live(j)) { await new Promise((r) => setTimeout(r, 1500)); j = S.llm.pdfJob = await api(`/api/jobs/${j.id}`); }
      if (j.status === 'done') { S.llm.needPdf = false; toast('PDF 읽기 도구를 설치했어요. PDF를 다시 넣어 주세요.'); }
      else toast(j.error || '설치하지 못했어요');
      render();
    } catch (e) { fail(e); }
  },
  llmGgufStop: async (jid) => {
    try { await api(`/api/jobs/${jid}/cancel`, { method: 'POST' }); toast('멈췄어요.'); } catch (e) { fail(e); }
  },
  llmGgufReveal: async (mid) => { try { const r = await api(`/api/models/${mid}/gguf/reveal`, { method: 'POST' }); toast('폴더를 열었어요: ' + r.path); } catch (e) { fail(e); } },
  llmOllama: async (mid) => {
    S.llm.ollamaBusy = true; render();
    try { const r = await api(`/api/models/${mid}/ollama`, { method: 'POST' }); await refreshModels(); toast(`Ollama에 등록했어요. ${r.run} 로 실행할 수 있어요.`); }
    catch (e) { fail(e); }
    S.llm.ollamaBusy = false; render();
  },
  llmCopy: async (text) => { try { await navigator.clipboard.writeText(text); toast('복사했어요.'); } catch (e) { fail(e); } },
});
