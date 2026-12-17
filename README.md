# 학습 스튜디오 (Train Studio)

TTS · STT · LLM 모델을 내 PC에서 파인튜닝하는 Windows 데스크톱 앱. 명령어나 학습 스크립트 없이 화면에서 데이터 넣고, 정리하고, 학습하고, 바로 써 볼 수 있게 만들었다.

English summary is [below](#english).

> 초기 개발 단계(alpha). GPT-SoVITS와 Whisper는 실제 모델로 학습까지 확인했고, 나머지는 연결만 된 상태.

![학습 화면](docs/screenshots/training.png)

## 할 수 있는 것

모델 종류(TTS · STT · LLM)마다 탭이 따로 있고, 탭마다 같은 4단계로 진행한다.

```
모델·데이터 고르기 → 데이터 확인·정리 → 학습 → 써보기
```

**TTS (목소리)**
- 녹음 파일을 넣으면 문장 단위로 자르고 faster-whisper로 받아쓴다. 잡음이 많거나 너무 짧은 문장은 따로 표시.
- 방송·영상에서 딴 녹음이면 배경음과 울림을 먼저 걷어낼 수 있다(GPT-SoVITS에 들어 있는 BS-RoFormer, DeEcho 모델 사용).
- 빠른 복제(참고 음성 하나로 바로 합성)와 학습 중 선택.
- 학습 중 손실 그래프, 남은 시간, GPU 사용량 표시. 중간 결과는 학습 중에도 들어볼 수 있다.
- 학습이 끝나면 중간 결과마다 안 쓴 문장을 읽혀서 발음(받아쓰기 정확도)과 음색 유사도를 재고, 어느 지점을 쓸지 추천한다.
- 멈추거나 실패한 학습은 마지막 저장 지점부터 이어서 한다.
- 결과는 GPT-SoVITS WebUI에서 바로 쓸 수 있는 zip으로 내보낼 수 있다.

**STT (받아쓰기)**
- TTS용으로 올린 녹음을 그대로 써서 Whisper large-v3-turbo를 LoRA로 학습한다.
- 사용자가 맞다고 확인한 문장을 정답으로 쓰고, 일부를 남겨 학습 전후 글자 오류율(CER)을 비교한다.
- 학습한 모델을 데이터 정리용 받아쓰기 모델로 바꿔 쓸 수 있다.

**LLM (대화)**
- 카카오톡 대화 내보내기(PC·안드로이드·iOS), 질문·답변 CSV/xlsx, JSONL, 문서(PDF·DOCX·MD·TXT)를 넣는다. 문서는 기본 모델이 문답을 만들어 학습 데이터로 바꾼다.
- 전화번호·카드번호 같은 숫자는 자동으로 가린다.
- Qwen3(1.7B/4B/8B), Gemma 3(4B/12B)를 QLoRA로 학습. 목록에 없는 모델도 Hugging Face 주소나 로컬 폴더로 추가할 수 있다(Llama, Mistral, Qwen2/3, Gemma 1–3, EXAONE 4.0 구조, safetensors만).
- 학습 전후 답변 비교, 앱 안에서 대화, GGUF(q8_0) + Ollama Modelfile 내보내기.

**공통**
- 모델마다 '준비하기' 버튼 하나로 공식 가중치(커밋 고정, 필요한 파일만)와 전용 파이썬 환경을 받는다. 끊기면 이어 받기, SHA-256 확인.
- 고급 설정에서 epoch, batch, fp16, 학습률, 시드 등을 직접 정할 수 있다. 비워 두면 자동.
- `.pth`/`.ckpt` 가중치는 `torch.load(weights_only=True)`로만 연다. 모델에 딸려 오는 코드는 실행하지 않는다.
- 앱이 켜져 있는 동안 로컬 API로 다른 프로그램에서 쓸 수 있다(아래 참고).

## 지원 모델

| 탭 | 모델 | 상태 |
|---|---|---|
| TTS | GPT-SoVITS v2Pro | 복제, 학습, 이어 하기, 점검, 내보내기까지 동작 |
| TTS | XTTS v2 | 복제, 학습 연결됨. 실제 모델 검증 중 |
| TTS | CosyVoice 2, F5-TTS | 복제만 연결됨. 실제 모델 검증 중 |
| TTS | 데모 엔진 | 흐름 확인용(실제 음성 아님) |
| STT | Whisper large-v3-turbo (LoRA) | 동작 |
| LLM | Qwen3, Gemma 3, 직접 추가한 모델 (QLoRA) | 연결됨. 실제 모델 검증 전 |

## 설치 (Windows)

Python 3.10–3.12가 필요하고, NVIDIA 그래픽카드를 권장한다. ffmpeg는 있으면 쓴다.

1. 저장소를 받는다.
2. `start.bat` 실행. 처음에는 `install.bat`이 가상환경을 만들고 GPU에 맞는 PyTorch와 패키지를 설치한다.
3. 처음 화면 안내대로 GPT-SoVITS를 연결하거나 받는다. 그동안 데모 엔진으로 흐름을 먼저 볼 수 있다.

수동 설치:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install torch --index-url https://download.pytorch.org/whl/cu126
pip install -r requirements.txt
python run.py            # 앱 창
python run.py --browser  # 브라우저로 열기
```

데이터, 모델, 결과는 `data/`에 저장된다. 위치를 바꾸려면 `STUDIO_HOME` 환경 변수를 지정한다.

### GPT-SoVITS

[GPT-SoVITS](https://github.com/RVC-Boss/GPT-SoVITS) v2Pro 설치(`s2Gv2Pro.pth`, `s1v3.ckpt` 포함)가 필요하다. 연결 방법은 세 가지:

- 이미 설치된 폴더를 자동으로 찾기 (`api_v2.py`가 있는 폴더)
- 경로 직접 입력
- 공식 Windows 통합 패키지(약 7.7GB, 풀면 약 20GB)를 `data/engines`에 받아서 풀기

통합 패키지면 안에 든 `runtime` 파이썬을 쓴다. 학습 결과와 중간 파일은 전부 `data/models/<모델>`에 저장되고, GPT-SoVITS 폴더는 건드리지 않는다.

### 다른 모델 받기

왼쪽 메뉴 '모델 받기'에서 모델별 '준비하기'를 누른다. 가중치는 `data/engines/weights/<모델>`, 실행 환경은 `data/engines/envs/<모델>`에 따로 설치되어 서로 섞이지 않는다. 받기 전에 크기와 라이선스를 보여준다.

Whisper 학습에는 `transformers`, `peft`가 필요하다(STT 탭에서 설치 가능). 기본 모델 1.6GB는 처음 학습할 때 받는다.

## 로컬 API

앱이 켜져 있는 동안 같은 PC에서만 열린다(기본 `http://127.0.0.1:8765`). 다른 웹사이트에서는 호출할 수 없다.

| 요청 | 설명 |
|---|---|
| `GET /v1/models` | 사용 가능한 모델 목록 |
| `POST /v1/tts` | `model`, `text`, `speed`(0.5–2), `checkpoint` → wav |
| `POST /v1/audio/transcriptions` | 받아쓰기. OpenAI API와 같은 형식 |
| `POST /v1/chat/completions` | 대화. OpenAI API와 같은 형식, 스트리밍 지원 |

```python
import requests
wav = requests.post("http://127.0.0.1:8765/v1/tts", json={"model": "내 목소리", "text": "안녕하세요"}).content
open("out.wav", "wb").write(wav)
```

```python
from openai import OpenAI
client = OpenAI(base_url="http://127.0.0.1:8765/v1", api_key="studio")
print(client.audio.transcriptions.create(model="내 받아쓰기", file=open("meeting.m4a", "rb")).text)
```

## 구조

```
run.py                 FastAPI 서버 + pywebview 창
server/app.py          HTTP API
server/jobs.py         작업 대기열 (GPU 줄, 네트워크 줄), 일시정지·재개·취소
server/engines.py      엔진 정의와 고급 설정 항목
server/workers/        별도 프로세스로 도는 작업 (정리, 학습, 다운로드, 점검, 서빙)
server/llm_data.py     LLM 데이터 읽기 (카톡, 표, JSONL, 문서)
server/weights.py      가중치 안전하게 열기, 모델 종류 판별
ui/                    HTML/CSS/JS, 빌드 과정 없음
tests/                 pytest. 데모 엔진으로 실제 서버를 띄워 테스트
```

새 모델을 붙이는 방법은 [docs/ENGINES.md](docs/ENGINES.md), 개발 환경과 테스트는 [CONTRIBUTING.md](CONTRIBUTING.md) 참고.

## 라이선스

코드는 [Apache License 2.0](LICENSE). 모델 가중치는 포함하지 않으며, 연결하는 각 모델은 자체 라이선스를 따른다. XTTS v2(CPML)와 F5-TTS 공식 가중치(CC-BY-NC)는 비상업 용도로만 쓸 수 있다.

다른 사람의 목소리로 학습할 때는 본인 동의를 받아야 한다.

---

<a id="english"></a>

## English

Train Studio is a Windows desktop app for fine-tuning open-source TTS, STT and LLM models on your own PC without writing scripts. Each model type has its own tab with the same four steps: pick model and data, review and clean the data, train, try the result. The UI is in Korean.

- **TTS:** recordings are split into sentences and transcribed with faster-whisper; optional vocal isolation and de-reverb before that. GPT-SoVITS v2Pro works end to end (cloning, fine-tuning, resume, checkpoint scoring, export). XTTS v2, CosyVoice 2 and F5-TTS are connected but not yet verified with the real models.
- **STT:** LoRA fine-tuning of Whisper large-v3-turbo on the same recordings, with before/after CER on held-out clips.
- **LLM:** QLoRA fine-tuning of Qwen3 and Gemma 3 (or a Hugging Face / local model you add) on KakaoTalk exports, Q&A sheets, JSONL or documents. Chat in the app, OpenAI-compatible API, GGUF export for Ollama. Not yet verified with the real models.
- Pickle-based weights are only opened with `torch.load(weights_only=True)`, and code shipped with a model is never run. No weights are bundled.
- Local, OpenAI-compatible API while the app is open (`/v1/tts`, `/v1/audio/transcriptions`, `/v1/chat/completions`).

Install: Python 3.10–3.12 and preferably an NVIDIA GPU. Run `start.bat`. See the Korean section above for the manual setup.

License: Apache 2.0 for the code. Each model keeps its own license; some TTS weights are non-commercial. Only train on voices you have permission to use.
