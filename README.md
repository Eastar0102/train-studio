# 학습 스튜디오 · Train Studio

**누구나 쉽게 AI 음성·언어 모델을 학습시키는 데스크톱 앱**
An easy desktop app for training your own voice and language models. [English below](#english)

> 상태: 초기 개발 중 (alpha). TTS 탭의 전체 흐름이 동작하고, 실제 모델 엔진은 하나씩 연결하고 있어요.

---

## 왜 만들었나요?

오픈소스 TTS·STT·LLM 모델은 많지만, 학습시키려면 저장소마다 다른 설치법과 스크립트, 데이터 형식, 용어를 익혀야 해요. 학습 스튜디오는 그 과정을 **모델 종류별 4단계**로 묶었어요.

```
① 모델 · 데이터 고르기  →  ② 확인 · 정리  →  ③ 학습  →  ④ 써보기
```

- **용어 대신 목적으로 고르기:** "LoRA rank" 대신 "빠른 복제 / 고품질 학습"으로 골라요. 전문 설정은 '고급' 안에 있어요.
- **데이터 정리 자동화:** 녹음 파일을 넣으면 문장 단위로 자르고 받아써요(faster-whisper). 잡음이 많거나 너무 짧은 문장도 표시해요.
- **PC에 맞춘 안내:** 그래픽카드를 감지해서, 이 PC에서 돌아가는 모델인지 미리 알려줘요.
- **실패를 미리 막기:** 데이터가 부족하면 학습 전에 쉬운 말로 알려줘요.
- **내 가중치 파일 불러오기:** 다른 곳에서 받은 모델 파일을 불러와 이어서 학습하거나 바로 써요. 모델 종류도 자동으로 알아내요.
- **안전하게 파일 열기:** `.pth`, `.ckpt` 파일은 숫자(가중치)만 꺼내는 방식으로 열고, 실행 코드가 들어 있을 수 있는 파일은 거절해요.
- **학습을 눈으로 보기:** 학습 중에는 남은 시간, 그래픽카드 사용량, 지표 그래프가 실시간으로 보여요. 끝나면 설정과 지표, 단계별 시간을 담은 결과 리포트가 남아요.
- **더 학습할지 추천:** 학습이 끝나면 중간 결과마다 학습에 안 쓴 문장을 읽혀서 발음 정확도(받아쓰기)와 목소리 닮은 정도를 재요. 그걸로 "이전 결과가 더 나아요 / 더 학습해 보세요 / 여기서 멈춰도 돼요" 중 하나를 추천해요.
- **이어서 학습 · 고르기 · 내보내기:** 마음에 드는 중간 결과를 기본 목소리로 정하거나, 끝난 모델에서 이어서 학습하거나, GPT-SoVITS 웹 UI에서 바로 쓸 수 있는 zip으로 내보내요.
- **공간 관리:** 모델마다 쓰는 용량을 보여주고, 쓰지 않는 중간 결과를 정리하거나 모델을 지울 수 있어요.

## 지원 현황

| 탭 | 엔진 | 상태 |
|---|---|---|
| TTS | 데모 엔진 | ✅ 전체 흐름 동작 (실제 음성 대신 확인용 소리) |
| TTS | GPT-SoVITS (v2Pro) | ✅ 빠른 복제 · 고품질 학습 · 중간 결과 점검과 추천 · 이어서 학습 · 내보내기 |
| TTS | F5-TTS · CosyVoice 2 · XTTS v2 | ⏳ 예정 |
| STT | Whisper 파인튜닝 | ⏳ 예정 |
| LLM | Unsloth 등 | ⏳ 예정 |

## 설치 (Windows)

필요한 것: **Python 3.10~3.12**, (권장) NVIDIA 그래픽카드, (선택) ffmpeg

1. 이 저장소를 받거나 `git clone` 해요.
2. `install.bat`을 실행해요. 가상환경을 만들고 그래픽카드에 맞는 PyTorch와 필요한 패키지를 설치해요.
3. `start.bat`을 실행하면 앱 창이 열려요.

직접 설치하려면:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install torch --index-url https://download.pytorch.org/whl/cu126   # NVIDIA GPU
pip install -r requirements.txt
python run.py            # 데스크톱 창
python run.py --browser  # 웹 브라우저로 열기
```

학습 데이터, 모델, 결과는 `data/` 폴더에 저장돼요. 위치를 바꾸려면 환경 변수 `STUDIO_HOME`을 지정하세요.

### GPT-SoVITS 연결

[GPT-SoVITS](https://github.com/RVC-Boss/GPT-SoVITS)를 따로 설치한 뒤, 앱의 **설정 → GPT-SoVITS 연결**에 설치 폴더(`api_v2.py`가 있는 곳)를 지정하세요. 통합 패키지라면 안에 들어 있는 `runtime` 파이썬을 자동으로 써요. 지금은 **v2Pro** 기본 모델(`s2Gv2Pro.pth`, `s1v3.ckpt`)이 있는 설치를 지원해요.

학습 결과와 중간 파일은 모두 학습 스튜디오의 `data/models/<모델>` 안에 저장돼요. GPT-SoVITS 폴더의 파일이나 설정(`tts_infer.yaml` 등)은 건드리지 않아요.

## 라이선스 안내

- 학습 스튜디오의 코드는 [Apache License 2.0](LICENSE)으로 공개해요.
- 이 앱은 모델 가중치를 포함하지 않아요. 연결하는 엔진과 모델은 **각자의 라이선스**를 따라요. 예를 들어 XTTS v2 가중치(CPML)와 F5-TTS 공식 가중치(CC-BY-NC)는 비상업적 용도로만 쓸 수 있어요.
- 다른 사람의 목소리로 학습할 때는 반드시 본인의 동의를 받으세요.

## 기여하기

버그 제보, 기능 제안, 새 엔진 연결 모두 환영해요. [CONTRIBUTING.md](CONTRIBUTING.md)를 참고해 주세요.

---

<a id="english"></a>

## English

**Train Studio** is a desktop app that lets non-experts fine-tune open-source **TTS, STT and LLM** models. Each model type gets its own page with the same four guided steps:

```
① Pick model & data  →  ② Review & clean  →  ③ Train  →  ④ Try it
```

- **Goal-based choices** instead of jargon; expert knobs live under "Advanced".
- **Automatic data prep:** drop in recordings and they are split into sentences and transcribed with faster-whisper; noisy, clipped or too-short clips are flagged.
- **Hardware-aware:** detects your GPU and tells you which models will fit.
- **Bring your own weights:** import `.safetensors` / `.pth` / `.ckpt` files, with the model family auto-detected. Pickle-based files are only opened with `torch.load(weights_only=True)`; anything that is not plain tensors is refused.
- **Background jobs** with progress, ETA, pause/resume/cancel and listenable checkpoints.
- **Live metrics and a report:** loss/accuracy charts while training; afterwards a report with the settings used, how each metric moved, and time per stage.
- **Checkpoint advice:** every checkpoint reads sentences it never saw; Whisper scores clarity and a speaker model scores likeness. Combined with the training curves this yields one recommendation: use an earlier checkpoint, train more, or stop.
- **Continue, choose, export, tidy:** set any checkpoint as the default voice, continue training a finished model into a new one, export a GPT-SoVITS-ready zip, and free disk space.

### Status

Early alpha. The full TTS flow works with a built-in demo engine. GPT-SoVITS (v2Pro) zero-shot cloning and fine-tuning work against a local GPT-SoVITS install; all outputs stay in Train Studio's own data folder. F5-TTS, CosyVoice 2, XTTS v2, STT (Whisper) and LLM tabs are planned.

### Install (Windows)

Requires Python 3.10–3.12; an NVIDIA GPU is recommended. Run `install.bat`, then `start.bat`. For a manual setup, see the commands in the Korean section above. `python run.py --browser` opens the UI in your web browser instead of a window.

### Architecture

```
run.py                 FastAPI server + pywebview window
server/app.py          HTTP API
server/jobs.py         job queue: one worker subprocess at a time, pause/resume/cancel
server/workers/        workers: prep (split + transcribe), demo_train, gsv_train, evaluate
server/engines.py      TTS engines (demo, GPT-SoVITS, planned)
server/advice.py       checkpoint scores + curves -> recommendation
server/weights.py      safe weight loading + model family detection
ui/                    plain HTML/CSS/JS, no build step
tests/                 pytest; runs the real server with the demo engine (python -m pytest tests)
```

### License

Code: [Apache License 2.0](LICENSE). No model weights are bundled; each engine and model you connect keeps its own license (some popular TTS weights are non-commercial). Only train on voices you have permission to use.

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).
