'use strict';
/* 학습 스튜디오 UI · Charts, the training screen and report, checkpoint advice, step 4. */

// ------------------------------------------------------------------ metrics & report
// What each curve means, in words a first-time user can follow. Technical name kept for experts.
const METRIC = {
  sovits_mel: { label: '음색 차이', tech: 'SoVITS mel 손실', hint: '만든 소리가 원래 목소리와 얼마나 다른지예요. 낮을수록 좋아요.', low: true },
  gpt_loss: { label: '말투 오차', tech: 'GPT 손실', hint: '다음에 올 소리를 얼마나 틀리게 예상하는지예요. 낮을수록 좋아요.', low: true },
  gpt_acc: { label: '말투 정확도', tech: 'GPT top-3 정확도', hint: '다음 소리를 세 번 안에 맞히는 비율이에요. 높을수록 좋아요.', pct: true },
  loss: { label: '오차', tech: 'loss', hint: '학습이 잘될수록 낮아져요.', low: true },
  acc: { label: '정확도', tech: 'accuracy', hint: '학습이 잘될수록 높아져요.', pct: true },
  cer: { label: '틀린 글자 비율', tech: 'CER', hint: '학습에 쓰지 않은 시험 문장을 받아썼을 때 틀린 글자의 비율이에요. 낮을수록 좋아요. 맨 앞 점이 학습 전이에요.', low: true, pct: true },
  xtts_mel: { label: '소리 예측 오차', tech: 'XTTS mel 손실', hint: '내 목소리의 다음 소리를 얼마나 틀리게 예상하는지예요. 낮을수록 좋아요.', low: true },
  xtts_text: { label: '문장 예측 오차', tech: 'XTTS text 손실', hint: '문장을 얼마나 틀리게 예상하는지예요. 크게 오르지만 않으면 돼요.', low: true },
  xtts_val: { label: '처음 보는 문장 오차', tech: '시험 문장 mel 손실', hint: '학습에 쓰지 않은 문장으로 잰 오차예요. 다시 오르기 시작하면 너무 많이 학습한 거예요. 맨 앞 점이 학습 전이에요.', low: true },
  stt_loss: { label: '오차', tech: 'loss', hint: '학습 문장의 정답 글자를 얼마나 틀리게 예상하는지예요. 낮을수록 좋아요.', low: true },
  llm_loss: { label: '답변 예상 오차', tech: 'LLM 학습 손실', hint: '학습하는 대화의 내 답을 얼마나 틀리게 예상하는지예요. 낮을수록 좋아요.', low: true },
  llm_val: { label: '처음 보는 대화 오차', tech: '시험 대화 손실', hint: '학습에 쓰지 않은 대화로 잰 오차예요. 다시 오르기 시작하면 학습한 대화만 외우는 거예요. 맨 앞 점이 학습 전이에요.', low: true },
};
const SETTING = [
  ['version', '엔진'], ['gpu_name', '그래픽카드'], ['lang', '언어'],
  ['base_sovits', '시작한 음색 모델'], ['base_gpt', '시작한 말투 모델'],
  ['epochs_sovits', '음색 학습 반복 (SoVITS epoch)'], ['epochs_gpt', '말투 학습 반복 (GPT epoch)'], ['epochs', '반복 횟수 (epoch)'], ['steps', '학습 단계 수'],
  ['batch', '한 번에 보는 문장 수 (batch)'], ['lr_sovits', '음색 학습률'], ['lr_gpt', '말투 학습률'], ['lr', '학습률'],
  ['text_low_lr_rate', '문장 부분 학습률 비율'], ['lora_rank', 'LoRA rank'],
  ['save_every_sovits', '음색 중간 저장 간격 (epoch)'], ['save_every_gpt', '말투 중간 저장 간격 (epoch)'],
  ['fp16', '반정밀도 (fp16)'], ['seed', '난수 시드'],
  ['base_model', '기본 모델'], ['train_clips', '학습 문장 수'], ['test_clips', '시험 문장 수'],
  ['trainable_m', '새로 배우는 부분 (백만 개)'], ['precision', '계산 정밀도'],
  ['grad_accum', '기울기 누적 (grad accum)'], ['max_len', '한 번에 읽는 길이 (토큰)'], ['clips', '학습 문장 수'], ['eval_clips', '시험 문장 수'], ['skipped', '길이·글자 때문에 뺀 문장'],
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
    ['학습한 데이터', (engineById(rep.engine) || {}).kind === 'llm' ? `대화 ${rep.data.clips ?? '-'}개` : `문장 ${rep.data.clips ?? '-'}개 · ${fmtLen(rep.data.sec || 0)}`],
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
        ${j.status === 'paused' ? '<button class="btn primary" style="height:44px" data-act="jobAct" data-arg="resume">계속하기</button>' : ''}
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
    const ready = S.models.filter((x) => x.status === 'ready' && x.source !== 'imported' && kindOf(x) === 'tts');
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
        ${m.status === 'ready' ? apiBox(m) : ''}</section>
    </aside></div>
  ${repBlock}
  <div class="actions"><button class="btn" data-act="step" data-arg="1">새로 만들기</button></div>`;
}

// how to call this voice from another program (the local API, /v1/tts)
function apiBox(m) {
  const base = location.origin;
  const url = `${base}/v1/tts?model=${m.id}&text=안녕하세요`;   // browsers encode it; easier to read and edit like this
  const py = `import requests
wav = requests.post("${base}/v1/tts", json={"model": "${m.id}", "text": "안녕하세요"}).content
open("out.wav", "wb").write(wav)`;
  S.apiSnippets = { url, py };
  return `<details class="apibox" ${S.showApi ? 'open' : ''}><summary>다른 프로그램에서 부르기</summary>
    <p class="small">학습 스튜디오가 켜져 있는 동안 이 PC의 다른 프로그램이나 스크립트에서 이 목소리로 말하게 할 수 있어요. 다른 웹사이트에서는 부를 수 없어요.</p>
    <div class="snip"><div class="row"><b>주소창에서 바로 듣기</b><button class="btn ghost sm" data-act="copySnippet" data-arg="url">복사</button></div><code>${esc(url)}</code></div>
    <div class="snip"><div class="row"><b>Python</b><button class="btn ghost sm" data-act="copySnippet" data-arg="py">복사</button></div><pre>${esc(py)}</pre></div>
    <p class="small">모델 이름이나 id(<code>${esc(m.id)}</code>)로 불러요. <code>speed</code>(0.5~2), <code>checkpoint</code>(중간 결과 이름)도 줄 수 있어요. 쓸 수 있는 모델 목록: <code>${esc(base)}/v1/models</code></p></details>`;
}

function ttsPage() {
  const body = [step1, step2, step3, step4][S.step - 1]();
  return `<div class="pagehead"><h1>내 목소리 TTS 만들기</h1>
    <p class="lead">녹음 파일만 있으면 돼요. 4단계를 따라가면 내 목소리로 말하는 모델이 만들어져요.</p></div>
    ${stepper()}${body}`;
}
