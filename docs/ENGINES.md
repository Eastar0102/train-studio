# 엔진 연결 규칙 · How to connect a model

학습 스튜디오는 모델이 달라도 사용자가 같은 과정(데이터 → 정리 → 학습 → 결과 → 써 보기)을 거치도록 만들어요.
모델마다 다른 부분은 **어댑터** 하나에 모으고, 화면과 작업 관리, 데이터, 리포트는 모든 모델이 같이 써요.

```
사용자 ─ 같은 화면과 단계 ─┬─ 공통: 데이터 정리 · 작업 대기열 · 진행률/그래프 · 체크포인트 · 점검 · API
                           └─ 어댑터 (모델마다 하나)
                                ① 모델 파일   server/model_files.py  CATALOG
                                ② 실행 환경   server/envs.py         SPECS
                                ③ 학습        server/workers/<id>_train.py
                                ④ 말하기      server/workers/<id>_serve.py (serve_loop.py의 규칙)
```

연결된 예시
- **XTTS v2**: 빠른 복제 + 학습 (`XTTS`, `server/workers/xtts_*.py`). 학습까지 붙이는 예시예요.
- **CosyVoice 2**, **F5-TTS**: 빠른 복제만 (`CosyVoice2`, `F5TTS`, `server/workers/cosyvoice_serve.py`, `f5_serve.py`). 말하기만 붙이는 가장 짧은 예시예요.
- **LLM (Qwen3, Gemma 3)**: 다섯 모델이 실행 환경 하나(`llm`)를 함께 쓰고 모델 파일만 따로 받아요 (`LLM`, `server/workers/llm_*.py`). 대화는 같은 줄 규칙에 `{"id", "delta"}` 줄을 먼저 여러 번 보내고 마지막에 `{"id", "ok", "text"}`를 보내는 방식으로 흘려보내요. 사용자가 Hugging Face 주소나 PC의 폴더로 추가한 LLM(`server/llm_bases.py`)도 같은 `LLM` 클래스를 써요. 주소로 추가한 모델은 확인할 때의 커밋으로 고정해서 `model_files`에 들어가고, 폴더는 복사하지 않고 그 자리에서 읽어요.

## 사용자에게 보이는 것: 버튼 하나

사용자는 **모델 다운로드** 화면에서 모델마다 ‘준비하기’ 하나만 눌러요. `POST /api/engines/<id>/prepare`가 ①과 ②에서 빠진 것을 차례로 작업 대기열에 넣어요. 각각 따로 이어 받을 수 있고, 다 끝나면 그 모델이 ‘사용 가능’이 돼요. 화면은 `Engine.info()`의 `files`, `env`, `todo`로 그려지니 **새 모델을 붙일 때 화면 코드는 고치지 않아요.**

## ① 모델 파일 — `server/model_files.py`

- Hugging Face 저장소를 **커밋 하나에 고정**(`revision`)해서 받아요. 파일과 크기, 체크섬이 사용자 몰래 바뀌지 않아요.
- 실행할 때 라이브러리가 따로 받으려는 파일(예: F5-TTS의 vocos)이 있으면 `extra`에 같이 적어서 미리 받아요. 실행 중에는 인터넷을 쓰지 않아요.
- 필요한 파일만 `include`/`exclude`로 골라요. 예시 녹음, 다른 버전, TensorRT 파일은 빼요.
- `license`, `commercial`을 정확히 적어요. 화면이 받기 전에 사용자에게 보여 줘요.
- 가중치는 저장소에 넣지 않아요. 사용자가 버튼을 눌렀을 때만 받아요.
- 어댑터는 `model_files.folder(id)`에서 파일을 읽기만 해요. **받은 파일을 고치거나 덮어쓰지 않아요.** 변환이 필요하면 메모리에서 하거나 앱 폴더에 따로 저장해요.

## ② 실행 환경 — `server/envs.py`

- 모델마다 **자기 파이썬 환경**(`<데이터 폴더>/engines/envs/<id>`)을 따로 써요. 모델마다 필요한 라이브러리 버전이 부딪히기 때문이에요. 앱 자체의 환경에는 설치하지 않아요.
- `SPECS`에 설치할 패키지를 **버전까지 고정**해서 적어요. torch는 CUDA용 주소(`index`)에서 받아요.
- 설치는 사용자가 누를 때만, 작업 대기열의 인터넷 줄(`install`)에서 돌아요. 끝나면 `check`에 적은 코드로 실제로 불러와지는지 확인하고, 그다음에 완료 표시(`studio-env.json`)를 남겨요.
- 사양을 바꾸면 완료 표시가 맞지 않게 되어 화면이 다시 설치하라고 안내해요.
- 패키지로 나오지 않은 공식 코드(예: CosyVoice)는 `sources`에 GitHub의 **커밋 주소와 SHA-256**을 적어요. 설치할 때 받아서 확인하고 풀어서, 그 환경의 import 경로에만 넣어요.
- 공식 설치 목록이 Windows에서 깨지면, 실행에 필요한 패키지만 남기고 Windows용 휠이 있는 버전으로 맞춰요(이유를 주석으로 남겨요).

## ③ 학습 작업자 — `server/workers/<id>_train.py`

`Engine.train_job()`이 `{"args": [...], "python": <그 모델 환경의 python>, "env": {...}}`를 돌려주면 앱이 별도 프로세스로 실행해요.
작업 폴더는 앱 폴더라서 `-m server.workers.<id>_train`으로 부를 수 있어요. 단, 그 환경에는 앱의 라이브러리가 없으니 **작업자는 표준 라이브러리와 그 모델 환경의 패키지만** 써요(`server.config` 같은 앱 모듈을 불러오지 않아요).

입력
- `argv`: 모델 폴더, `train_clips.json`
- `train_clips.json`: 문장 목록 `[{"id", "path"(wav), "text", "dur", "dataset", "flags", "checked"}, ...]`. 정리 단계에서 사용자가 고른 문장만 들어 있어요.
- `STUDIO_TRAIN_OPTS`: 고급 설정 값(JSON). `train_options`에 적은 것만, 범위 안의 값으로 들어와요. 빈 값은 "자동"이에요.
- `STUDIO_LANG`: 데이터 언어(`ko`, `en`, `ja`, `zh`)

출력 — 표준 출력에 한 줄씩
```
@@{"type": "info", "data": {"epochs": 8, "batch": 4, "lr": 5e-06}}      # 결과 리포트의 '학습 설정'
@@{"type": "progress", "pct": 42.0, "stage": "음색 익히기"}             # stage는 Engine.stages의 이름
@@{"type": "metric", "x": 120, "values": {"loss": 0.42}}               # 실시간 그래프
@@{"type": "checkpoint", "name": "반복 3회", "pct": 50, "path": "..."}   # 써 보기와 점검에서 고를 수 있어요
@@{"type": "result", "data": {"best": "반복 3회", ...}}                 # best가 있으면 기본으로 골라 둬요
@@{"type": "error", "message": "사용자에게 보여 줄 문장"}
```
`@@`로 시작하지 않는 줄은 화면의 "자세한 기록"에 그대로 보여요.

지켜야 할 것
- **인터넷을 쓰지 않아요.** 모든 파일은 ①에서 받아 둔 것만 써요(`HF_HUB_OFFLINE=1`).
- **pickle 파일은 `torch.load(..., weights_only=True)`로만** 열어요. 저장은 가능하면 `.safetensors`로 해요.
- **이어서 학습**(`can_resume = True`): 같은 모델 폴더로 다시 실행되면 저장해 둔 체크포인트를 다시 알리고(`checkpoint` 이벤트) 그다음부터 이어 가요.
- 체크포인트는 써 보기에 필요한 부분만 저장해요. 옵티마이저 상태처럼 큰 파일은 남기지 않아요(`disk_gb`에 필요한 공간을 적어요).
- 그래픽카드 메모리에 맞춰 batch를 자동으로 정하고, 메모리가 부족하면 무엇을 줄이면 되는지 알려 줘요.

## ④ 말하기 — `Engine.synth(model, text, opts, out_path)`

- `opts["checkpoint"]`: 고른 체크포인트 이름, `"base"`(학습 전 기본 모델), 또는 없음(추천된 것 또는 마지막 것)
- `opts["checkpoints"]`: 모델의 체크포인트 목록(`name`, `path`)
- `model["ref"]`: 목소리를 참고할 문장(`path`, `text`). 빠른 복제도 이걸로 해요.
- 엔진 클래스는 `ServedEngine`을 상속하면 돼요. 그 모델 환경에 프로세스 하나(`serve_module`)를 띄워 두고 한 줄 JSON으로 요청을 보내요. 규칙은 `server/workers/serve_loop.py`에 있고, 작업자는 `serve(load, speak)`만 채우면 돼요.
- 요청에는 `text`, `lang`, `ref`(참고 음성), `ref_text`(그 문장), `ckpt`(학습한 가중치, 없으면 기본 모델), `out`, `speed`가 들어 있어요.
- 학습이 시작되면 모든 엔진의 `before_train()`이 불려서 그 프로세스를 끄고 그래픽카드 메모리를 비워요. 학습 중에 말하기를 부르면 CPU로 띄워요.

## 엔진 클래스 — `server/engines.py`

```python
class MyModel(ServedEngine):               # 말하기만: 이것으로 끝
    id, name = "my_model", "My Model"
    desc, tags = "한 문장 설명", ["한국어", "빠른 복제"]
    files = env = "my_model"                 # ①, ②의 id. 둘 다 준비돼야 ready가 돼요
    serve_module, files_env = "server.workers.my_model_serve", "MY_MODEL_FILES"
    rec_min, vram_gb = 1, 8                  # 권장 녹음(분), 그래픽카드 메모리(GB)
    license_note = "라이선스 (상업적 사용 가능 여부)"

class MyTrainable(ServedEngine):           # 학습까지: XTTS를 보세요
    can_train = can_resume = True
    disk_gb = 4
    stages = [["준비", 0, 10], ["학습", 10, 100]]
    train_options = [dict(key="epochs", group="반복", label="학습 반복 횟수", type="int", min=1, max=50, step=1, default=6, hint="쉬운 설명")]
    def train_job(self, model_dir, manifest, params): ...   # {"args", "python": envs.python(id), "env"}
    def _ckpt(self, model, opts): ...                       # 고른 체크포인트 → 가중치 파일 경로
```

`files`와 `env`를 적으면 상태 확인, 준비 버튼, 모델 다운로드 카드, TTS 1단계의 준비 안내, 고급 설정이 모두 저절로 생겨요.

## 확인

- `tests/`에 가짜 작업자나 가짜 허브로 돌아가는 테스트를 넣어요. 그래픽카드와 실제 모델 없이 GitHub Actions에서 돌아야 해요.
- 실제 모델로는 손으로 한 번 확인해요: 준비하기 → 빠른 복제 → (학습이 있으면) 짧은 학습(반복 1~2회) → 체크포인트로 말하기 → 이어서 학습.
