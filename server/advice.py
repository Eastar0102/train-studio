"""Turn checkpoint scores and training curves into one plain-language recommendation:
use an earlier checkpoint, train more, or stop here.

Scores come from server/workers/evaluate.py: per checkpoint, the Whisper character error
rate on unseen sentences ("cer", lower is clearer) and the speaker similarity to the
training clips ("sim", higher sounds more like the person; None when not measured).
"""
import re

CLARITY_TOL = 0.03   # clarity differences smaller than this (3%p of characters) are noise
SIM_TOL = 0.02       # likewise for similarity (cosine): neighbouring checkpoints swing ~±0.01 on 3 sentences
TREND_DROP = 0.03    # a curve still falling >3% over its last 30% counts as "still improving"


def _ema(ys, a=None):
    a = a or min(0.5, 4 / len(ys) + 0.08)
    out, v = [], ys[0]
    for y in ys:
        v += a * (y - v)
        out.append(v)
    return out


def still_improving(metrics):
    """Is training still paying off at the end? Looks at the smoothed tail of each curve."""
    found = {}
    for key, lower_better in (("sovits_mel", True), ("gpt_loss", True), ("loss", True),
                              ("gpt_acc", False), ("acc", False)):
        pts = metrics.get(key) or []
        if len(pts) < 8:
            continue
        s = _ema([p[1] for p in pts])
        start, end = s[int(len(s) * 0.7)], s[-1]
        if lower_better:
            found[key] = start > 0 and (start - end) / abs(start) > TREND_DROP
        else:
            found[key] = end - start > 0.02
    return found


def epochs_of(name, settings):
    """Roughly how many (SoVITS-equivalent) epochs a checkpoint name stands for."""
    m = re.search(r"(\d+)\s*/\s*(\d+)", name or "")
    if not m:
        return None
    e = int(m.group(1))
    if name.startswith("말투") and settings.get("epochs_gpt") and settings.get("epochs_sovits"):
        return max(1, round(e * settings["epochs_sovits"] / settings["epochs_gpt"]))
    return e


def _better(a, b):
    """Is row a meaningfully better than row b?"""
    if b["cer"] - a["cer"] > CLARITY_TOL:
        return True
    if a.get("sim") is not None and b.get("sim") is not None and a["sim"] - b["sim"] > SIM_TOL \
            and a["cer"] - b["cer"] <= CLARITY_TOL:
        return True
    return False


def recommend(ev, model, engine_info):
    rows = [r for r in ev.get("rows", []) if r["name"] != "base" and r.get("cer") is not None]
    base = next((r for r in ev.get("rows", []) if r["name"] == "base"), None)
    if not rows:
        return {"kind": "unclear", "title": "점검 결과가 부족해서 추천하지 못했습니다.", "detail": [], "notes": []}
    report = model.get("report") or {}
    settings = report.get("settings") or {}
    final = rows[-1]

    # best: among checkpoints about as clear as the clearest, the one that sounds most like the person
    min_cer = min(r["cer"] for r in rows)
    best = None
    for r in rows:
        if r["cer"] > min_cer + CLARITY_TOL:
            continue
        if best is None:
            best = r
        elif r.get("sim") is not None and best.get("sim") is not None:
            if r["sim"] >= best["sim"] - SIM_TOL / 2:   # near-ties go to the later (more trained) one
                best = r
        elif r["cer"] <= best["cer"]:
            best = r

    near = None
    if best is not final and not _better(best, final):   # within noise: keep the more trained one
        near, best = best, final

    trend = still_improving(report.get("metrics") or {})
    improving = any(trend.values())
    prev = rows[-2] if len(rows) >= 2 else None
    detail, notes = [], []
    kind, suggest = "done", None
    recent = rows[len(rows) // 2:-1]
    eval_rising = not recent or any(_better(final, r) for r in recent)

    if best is not final and _better(best, final):
        kind = "earlier"
        why = []
        if final["cer"] - best["cer"] > CLARITY_TOL:
            why.append(f"발음 오류가 {best['cer'] * 100:.0f}%에서 {final['cer'] * 100:.0f}%로 늘었습니다")
        if best.get("sim") is not None and final.get("sim") is not None and best["sim"] - final["sim"] > SIM_TOL:
            why.append(f"닮은 정도가 {best['sim'] * 100:.0f}%에서 {final['sim'] * 100:.0f}%로 줄었습니다")
        title = f"‘{best['name']}’ 결과가 마지막 결과보다 낫습니다. 이 결과를 기본으로 쓰세요."
        detail += ["그 뒤로 " + w + "." for w in why]
        detail.append("데이터에 비해 너무 오래 학습하면 학습한 문장만 따라 하게 돼서(과적합) 새 문장을 덜 자연스럽게 읽을 수 있습니다.")
        e = None if model.get("continued_from") else epochs_of(best["name"], settings)
        if e:
            suggest = e
            detail.append(f"다음에 같은 데이터로 학습할 때는 반복 횟수를 {e}회 정도로 하면 시간도 아낍니다.")
    # training loss alone can keep falling while the model just memorises its sentences;
    # ask for more training only when the unseen-sentence scores were still rising too
    elif improving and eval_rising and (prev is None or not _better(prev, final)):
        kind = "more"
        base_e = settings.get("epochs_sovits") or settings.get("epochs") or 8
        suggest = max(2, round(base_e / 2))
        title = "아직 나아지는 중입니다. 이어서 더 학습하세요."
        curves = {"sovits_mel": "음색 차이", "gpt_loss": "말투 오차", "loss": "오차", "gpt_acc": "말투 정확도", "acc": "정확도"}
        moving = [curves[k] for k, v in trend.items() if v]
        detail.append(f"학습 마지막까지 {', '.join(moving)} 값이 계속 나아지고 있었고, 마지막 결과가 가장 좋았습니다.")
        detail.append(f"지금 결과에서 이어서 {suggest}회 정도 더 학습하고, 다시 점검해서 비교하세요.")
    elif improving:
        title = "마지막 결과가 가장 좋습니다. 더 학습할 필요는 없습니다."
        if near:
            detail.append(f"‘{near['name']}’ 결과와의 점수 차이는 측정 오차 정도로 작습니다.")
        detail.append("학습 그래프는 아직 내려가고 있지만, 학습에 안 쓴 문장으로 잰 점수는 한동안 거의 그대로입니다.")
        detail.append("이럴 때 더 반복하면 학습한 문장만 외우게 될 수 있습니다. 더 좋아지려면 녹음을 더 넣는 게 효과적입니다.")
    else:
        title = "마지막 결과가 가장 좋습니다. 여기서 끝내면 됩니다."
        if near:
            detail.append(f"‘{near['name']}’ 결과와의 점수 차이는 측정 오차 정도로 작아서 마지막 결과를 그대로 써도 됩니다.")
        detail.append("학습 곡선이 거의 평평해져서 같은 데이터로 더 반복해도 크게 나아지지 않습니다.")

    if base is not None and base.get("sim") is not None and final.get("sim") is not None:
        gain = (best["sim"] - base["sim"]) * 100
        if gain >= 1:
            notes.append(f"학습 전보다 목소리가 {gain:.0f}%p 더 닮았습니다.")
        else:
            notes.append("학습 전과 비교해 목소리가 크게 닮아지지 않았습니다. 녹음을 더 넣으면 효과가 큽니다.")
    minutes = (model.get("train_sec") or 0) / 60
    rec = engine_info.get("rec_min") or 0
    if rec and minutes < rec:
        have = f"{minutes:.0f}분으로" if minutes >= 1 else f"{minutes * 60:.0f}초로"
        notes.append(f"학습 데이터가 {have} 권장({rec}분)보다 적습니다. 반복을 늘리는 것보다 녹음을 더 넣는 게 효과가 큽니다.")
    if best["cer"] > 0.15:
        notes.append(f"발음 오류가 아직 {best['cer'] * 100:.0f}%입니다. 2단계에서 받아쓴 문장이 실제 말과 맞는지 확인해 보세요.")
    notes.append(f"테스트 문장 {len(ev.get('sentences', []))}개로 잰 값이라 참고용입니다. 추천 결과와 마지막 결과를 직접 들어 비교해 보세요.")

    return {"kind": kind, "title": title, "detail": detail, "notes": notes, "best": best["name"],
            "final": final["name"], "suggest_epochs": suggest, "trend": trend}
