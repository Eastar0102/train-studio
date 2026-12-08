# 학습 스튜디오 · Train Studio

**누구나 쉽게 AI 음성·언어 모델을 학습시키는 데스크톱 앱**
An easy desktop app for training your own voice and language models. [English below](#english)

> 상태: 초기 개발 중 (alpha). TTS 탭의 전체 흐름이 동작하고, 실제 모델 엔진은 하나씩 연결하고 있어요.

![학습 중인 화면: 진행률, 단계, 중간 결과, 실시간 그래프](docs/screenshots/training.png)

| 처음 실행하면 | 녹음 정리 결과 | 고급 설정 | 결과 확인과 추천 |
|---|---|---|---|
| [![처음 실행 안내](docs/screenshots/setup.png)](docs/screenshots/setup.png) | [![문장 확인](docs/screenshots/data.png)](docs/screenshots/data.png) | [![고급 설정](docs/screenshots/settings.png)](docs/screenshots/settings.png) | [![써보기와 추천](docs/screenshots/try.png)](docs/screenshots/try.png) |

---

## 왜 만들었나요?

오픈소스 TTS·STT·LLM 모델은 많지만, 학습시키려면 저장소마다 다른 설치법과 스크립트, 데이터 형식, 용어를 익혀야 해요. 학습 스튜디오는 그 과정을 **모델 종류별 4단계**로 묶었어요.

```
① 모델 · 데이터 고르기  →  ② 확인 · 정리  →  ③ 학습  →  ④ 써보기
```

- **처음 실행 안내:** 그래픽카드, 저장 공간, 필요한 프로그램을 점검해요. GPT-SoVITS는 PC에서 찾아 연결하거나, 공식 패키지를 내려받아 바로 쓸 수 있게 풀어 줘요(끊기면 이어 받기).
- **용어 대신 목적으로 고르기:** "LoRA rank" 대신 "빠른 복제 / 고품질 학습"으로 골라요.
- **원하면 자세하게:** '고급 설정'에서 빠르게·보통·꼼꼼하게를 고르거나, 단계별 반복 횟수, 중간 결과 수, batch, fp16, 학습률, 시드를 직접 정해요. 칸마다 쉬운 설명이 있고, 비워 두면 자동이에요.
- **데이터 정리 자동화:** 녹음 파일을 넣으면 문장 단위로 자르고 받아써요(faster-whisper). 잡음이 많거나 너무 짧은 문장도 표시해요.
- **녹음 다듬기:** 방송이나 영상에서 가져온 녹음은 배경음악과 잡음을 빼고 목소리만 남기거나(BS-RoFormer), 방 울림을 줄인 뒤에 정리해요. GPT-SoVITS에 들어 있는 분리 모델을 써요.
- **멈춰도 괜찮게:** 앱을 닫았거나 학습이 실패·중단돼도 '멈춘 곳부터 이어 하기'로 마지막 저장 지점부터 다시 해요. 학습 중에는 PC가 잠들지 않게 하고, 창을 닫으려 하면 한 번 물어봐요.
- **PC에 맞춘 안내:** 그래픽카드를 감지해서, 이 PC에서 돌아가는 모델인지 미리 알려줘요.
- **실패를 미리 막기:** 데이터가 부족하면 학습 전에 쉬운 말로 알려줘요.
- **내 가중치 파일 불러오기:** 다른 곳에서 받은 모델 파일을 불러와 이어서 학습하거나 바로 써요. 모델 종류도 자동으로 알아내요.
- **안전하게 파일 열기:** `.pth`, `.ckpt` 파일은 숫자(가중치)만 꺼내는 방식으로 열고, 실행 코드가 들어 있을 수 있는 파일은 거절해요.
- **학습을 눈으로 보기:** 학습 중에는 남은 시간, 그래픽카드 사용량, 지표 그래프가 실시간으로 보여요. 끝나면 설정과 지표, 단계별 시간을 담은 결과 리포트가 남아요.
- **더 학습할지 추천:** 학습이 끝나면 중간 결과마다 학습에 안 쓴 문장을 읽혀서 발음 정확도(받아쓰기)와 목소리 닮은 정도를 재요. 그걸로 "이전 결과가 더 나아요 / 더 학습해 보세요 / 여기서 멈춰도 돼요" 중 하나를 추천해요.
- **이어서 학습 · 고르기 · 내보내기:** 마음에 드는 중간 결과를 기본 목소리로 정하거나, 끝난 모델에서 이어서 학습하거나, GPT-SoVITS 웹 UI에서 바로 쓸 수 있는 zip으로 내보내요.
- **공간 관리:** 모델마다 쓰는 용량을 보여주고, 쓰지 않는 중간 결과를 정리하거나 모델을 지울 수 있어요.
- **다른 프로그램에서 쓰기:** 앱이 켜져 있는 동안 이 PC의 스크립트나 프로그램이 학습한 목소리로 말하게 할 수 있어요(아래 '로컬 API').
- **내 말을 알아듣는 받아쓰기(STT):** TTS용으로 올린 녹음을 그대로 써서 Whisper(large-v3-turbo)에 내 목소리, 말버릇, 자주 쓰는 단어를 LoRA로 가르쳐요. 받아쓰기가 맞는지 확인한 문장을 정답으로 삼고, 그중 일부를 남겨 두었다가 학습 전후의 틀린 글자 비율과 예시 문장으로 비교해 보여 줘요. 학습한 모델은 새 녹음을 정리할 때 받아쓰기 모델로 쓰거나, OpenAI와 같은 모양의 로컬 API로 다른 프로그램에서 부를 수 있어요.

## 지원 현황

| 탭 | 엔진 | 상태 |
|---|---|---|
| TTS | 데모 엔진 | ✅ 전체 흐름 동작 (실제 음성 대신 확인용 소리) |
| TTS | GPT-SoVITS (v2Pro) | ✅ 빠른 복제 · 고품질 학습 · 고급 설정 · 녹음 다듬기 · 멈춘 곳부터 이어 하기 · 점검과 추천 · 내보내기 |
| TTS | XTTS v2 | 🧪 준비하기 버튼 하나 · 빠른 복제 · 학습 · 이어 하기 · 점검 (실제 모델로 확인하는 중) |
| TTS | CosyVoice 2 · F5-TTS | 🧪 준비하기 버튼 하나 · 빠른 복제 (학습은 ⏳ 예정, 실제 모델로 확인하는 중) |
| STT | Whisper large-v3-turbo (LoRA) | ✅ 받아쓰기 확인 · 학습 · 학습 전후 비교 · 멈춘 곳부터 이어 하기 · 데이터 정리에 쓰기 · 로컬 API |
| LLM | Qwen3 1.7B·4B·8B, Gemma 3 4B·12B (QLoRA), 직접 추가한 Hugging Face·폴더 모델 | 🧪 카톡·질문답변 데이터, 학습, 전후 비교, 대화, 로컬 API, GGUF·Ollama 내보내기 (실제 모델 확인 전) |

## 설치 (Windows)

필요한 것: **Python 3.10~3.12**, (권장) NVIDIA 그래픽카드, (선택) ffmpeg

1. 이 저장소를 받거나 `git clone` 해요.
2. `start.bat`을 실행해요. 처음 한 번은 가상환경을 만들고 그래픽카드에 맞는 PyTorch와 필요한 패키지를 설치해요(`install.bat`). 그다음부터는 바로 앱 창이 열려요.
3. 홈 화면의 안내를 따라 GPT-SoVITS를 연결하거나 내려받아요. 기다리는 동안 '데모 엔진'으로 흐름을 먼저 해 볼 수 있어요.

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

[GPT-SoVITS](https://github.com/RVC-Boss/GPT-SoVITS)가 필요해요. 앱의 홈이나 설정 화면에서 세 가지 중 하나를 고르면 돼요.

- **설치된 폴더 찾기:** 드라이브 맨 위, 내 폴더(바탕 화면, 다운로드, 문서), 앱 옆 폴더에서 `api_v2.py`가 있는 GPT-SoVITS 폴더를 찾아요.
- **직접 입력:** 설치 폴더 경로를 붙여 넣어요.
- **내려받아 설치하기:** 공식 Windows 통합 패키지(`lj1995/GPT-SoVITS-windows-package`의 v2Pro, 약 7.7GB, RTX 50 시리즈는 전용 빌드)를 `data/engines`에 받아서 Windows에 들어 있는 `tar`로 풀어요. 풀고 나면 20GB 정도를 차지해요.

통합 패키지라면 안에 들어 있는 `runtime` 파이썬을 자동으로 써요. 지금은 **v2Pro** 기본 모델(`s2Gv2Pro.pth`, `s1v3.ckpt`)이 있는 설치를 지원해요.

학습 결과와 중간 파일은 모두 학습 스튜디오의 `data/models/<모델>` 안에 저장돼요. GPT-SoVITS 폴더의 파일이나 설정(`tts_infer.yaml` 등)은 건드리지 않아요.

### 로컬 API

학습 스튜디오가 켜져 있는 동안 같은 PC에서 부를 수 있어요. 주소는 보통 `http://127.0.0.1:8765`이고, '써보기' 화면의 '다른 프로그램에서 부르기'에 그대로 복사할 수 있는 예시가 있어요.

```python
import requests
wav = requests.post("http://127.0.0.1:8765/v1/tts",
                    json={"model": "내 목소리", "text": "안녕하세요", "speed": 1.0}).content
open("out.wav", "wb").write(wav)
```

- `GET /v1/models`: 쓸 수 있는 모델(이름, id, 지금 쓰는 중간 결과)
- `POST /v1/tts` (또는 `GET /v1/tts?model=...&text=...`): `model`(이름이나 id), `text`, `speed`(0.5~2), `checkpoint`(선택) → wav
- `POST /v1/audio/transcriptions`: 받아쓰기. OpenAI의 받아쓰기 API와 같은 모양이라 `openai` 라이브러리에서 `base_url`만 바꾸면 돼요. `file`, `model`(학습한 STT 모델의 이름이나 id, 기본 모델은 `base`), `language`, `prompt`(자주 나오는 단어), `response_format`(`json`, `text`, `verbose_json`)
- 이 PC 안에서만 열려 있고, 다른 웹사이트에서는 부를 수 없어요.

```python
from openai import OpenAI
client = OpenAI(base_url="http://127.0.0.1:8765/v1", api_key="studio")
print(client.audio.transcriptions.create(model="내 받아쓰기", file=open("meeting.m4a", "rb")).text)
```

### 모델 다운로드

왼쪽 메뉴의 **모델 다운로드**에서 모델마다 ‘준비하기’를 누르면 그 모델에 필요한 공식 파일과 전용 실행 도구를 차례로 받아요. 끝나면 TTS나 STT 탭에서 그 모델을 고르기만 하면 돼요.

새 모델을 연결하는 규칙(모델 파일 · 전용 실행 환경 · 학습 작업자 · 말하기)은 [`docs/ENGINES.md`](docs/ENGINES.md)에 있어요.

- 모델 파일은 저장소의 특정 버전(커밋)에 고정해서 필요한 것만 받아요(F5-TTS 1.3GB · CosyVoice 2 3.8GB · XTTS v2 2GB).
- 실행 도구는 모델마다 따로 만든 파이썬 환경(`data/engines/envs/<모델>`)에 버전을 고정해서 설치해요(6~7GB). 앱이나 다른 모델의 환경과 섞이지 않아요.
- 끊기거나 멈추면 이어 받고, 큰 파일은 SHA-256으로 손상 여부를 확인해요. 학습이나 데이터 정리 작업과 따로 돌아서 서로 기다리지 않아요.
- `data/engines/weights/<모델>`에 저장되고, 받은 크기 확인 · 폴더 열기 · 지우기를 할 수 있어요.
- 라이선스(F5-TTS와 XTTS v2는 비상업, CosyVoice 2는 Apache-2.0)와 크기를 받기 전에 보여 줘요.

### STT 학습 도구

Whisper 학습에는 `transformers`와 `peft`가 필요해요. 새로 설치하면 함께 깔리고, 전에 설치했다면 STT 탭의 '학습 도구 설치하기'를 누르면 앱 전용 폴더(`.venv`)에 설치돼요. 기본 모델(`openai/whisper-large-v3-turbo`, 1.6GB)은 처음 학습할 때 한 번 내려받아요. 그래픽카드 메모리는 6GB 정도면 돼요.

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

- **First-run setup:** checks the GPU, disk and tools; finds GPT-SoVITS on the PC or downloads and unpacks the official package (resumable).
- **Goal-based choices** instead of jargon, with an "Advanced" panel when you want it: presets, epochs per stage, number of intermediate saves, batch size, fp16, learning rates and seed, each explained in plain words; empty means automatic.
- **Automatic data prep:** drop in recordings and they are split into sentences and transcribed with faster-whisper; noisy, clipped or too-short clips are flagged.
- **Recording cleanup:** optionally keep only the voice (BS-RoFormer) and remove room echo before preparing, using the separation models that ship with GPT-SoVITS.
- **Stop-safe training:** a stopped, failed or interrupted run carries on from its last save. The PC is kept awake while training, and closing the window asks first.
- **Hardware-aware:** detects your GPU and tells you which models will fit.
- **Bring your own weights:** import `.safetensors` / `.pth` / `.ckpt` files, with the model family auto-detected. Pickle-based files are only opened with `torch.load(weights_only=True)`; anything that is not plain tensors is refused.
- **Background jobs** with progress, ETA, pause/resume/cancel and listenable checkpoints.
- **Live metrics and a report:** loss/accuracy charts while training; afterwards a report with the settings used, how each metric moved, and time per stage.
- **Checkpoint advice:** every checkpoint reads sentences it never saw; Whisper scores clarity and a speaker model scores likeness. Combined with the training curves this yields one recommendation: use an earlier checkpoint, train more, or stop.
- **STT (Whisper) fine-tuning:** reuse the same recordings to teach Whisper large-v3-turbo your voice and vocabulary with LoRA. Clips you mark as correct are the ground truth; some are held out to compare the character error rate before and after, with example sentences. The result is converted for faster-whisper, can become the transcriber used for data prep, and is served by an OpenAI-compatible `POST /v1/audio/transcriptions`.
- **Model download page:** one ‘Prepare’ button per model fetches its official files (pinned revisions, only the needed files, resumable, SHA-256 checked) and installs its own pinned Python environment; then the model is just picked in the TTS or STT tab.
- **XTTS v2, CosyVoice 2, F5-TTS (experimental):** connected through the adapter rules in [`docs/ENGINES.md`](docs/ENGINES.md). All three clone a voice from one reference clip; XTTS v2 also fine-tunes (GPT part, per-epoch checkpoints, resume, evaluation). Not yet verified end to end with the real models.
- **LLM fine-tuning (experimental):** drop in KakaoTalk chat exports (PC, Android, iOS), CSV/xlsx question-answer sheets or JSONL; pick which speaker is you, mask phone/card/account numbers, and train a QLoRA adapter for Qwen3 or Gemma 3. Held-out conversations show answers before and after; the result chats in the app, streams from `POST /v1/chat/completions`, and exports to GGUF (q8_0) with a Modelfile for Ollama. Other chat models can be added from a Hugging Face address or a model folder on the PC (Llama, Mistral, Qwen2/Qwen3, Gemma 1–3 and EXAONE 4.0 architectures, safetensors only); each is checked first, using only its config and file list, and no code that ships with a model is ever run.
- **Local API:** `POST /v1/tts` with `{"model": <name or id>, "text": ...}` returns a wav while the app is open; `GET /v1/models` lists ready models. Local only, like the rest of the API.
- **Continue, choose, export, tidy:** set any checkpoint as the default voice, continue training a finished model into a new one, export a GPT-SoVITS-ready zip, and free disk space.

### Status

Early alpha. The full TTS flow works with a built-in demo engine. GPT-SoVITS (v2Pro) zero-shot cloning and fine-tuning work against a local GPT-SoVITS install; all outputs stay in Train Studio's own data folder. The STT tab fine-tunes Whisper large-v3-turbo with LoRA. XTTS v2, CosyVoice 2 and F5-TTS are connected but not yet verified with the real models. The LLM tab fine-tunes Qwen3 (1.7B/4B/8B) and Gemma 3 (4B/12B) with QLoRA on KakaoTalk exports or Q&A sheets, chats with the result, serves it at an OpenAI-compatible `POST /v1/chat/completions`, and exports GGUF for Ollama or LM Studio; it is not yet verified with the real models.

### Install (Windows)

Requires Python 3.10–3.12; an NVIDIA GPU is recommended. Run `start.bat` (it runs `install.bat` the first time), then follow the setup card on the home screen to connect or download GPT-SoVITS. For a manual setup, see the commands in the Korean section above. `python run.py --browser` opens the UI in your web browser instead of a window.

### Architecture

```
run.py                 FastAPI server + pywebview window
server/app.py          HTTP API
server/jobs.py         job queue: one worker subprocess at a time, pause/resume/cancel
server/setup.py        first-run checks, finding GPT-SoVITS
server/workers/        workers: prep (clean + split + transcribe), uvr_clean, demo_train, gsv_train,
                       stt_train (Whisper LoRA), gsv_download, evaluate
server/engines.py      engines (TTS: demo, GPT-SoVITS, planned · STT: Whisper) and their training options
server/stt.py          in-app transcription with faster-whisper (base or trained model)
server/model_files.py  pinned model files of engines not connected yet (download with workers/hf_download)
server/advice.py       checkpoint scores + curves -> recommendation
server/weights.py      safe weight loading + model family detection
ui/                    plain HTML/CSS/JS, no build step (ui/js/*.js load in order, one shared scope)
tests/                 pytest; runs the real server with the demo engine (python -m pytest tests)
```

### License

Code: [Apache License 2.0](LICENSE). No model weights are bundled; each engine and model you connect keeps its own license (some popular TTS weights are non-commercial). Only train on voices you have permission to use.

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).
