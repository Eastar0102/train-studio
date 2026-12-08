# 기여 안내 · Contributing

학습 스튜디오에 관심 가져 주셔서 고마워요! 한국어와 영어 모두 괜찮아요. Korean or English are both fine.

## 개발 환경

```bash
python -m venv .venv
.venv\Scripts\activate
pip install torch --index-url https://download.pytorch.org/whl/cu126
pip install -r requirements.txt
python run.py --server   # http://127.0.0.1:8765 에서 API와 화면을 띄워요
```

테스트용 데이터는 `STUDIO_HOME` 환경 변수로 다른 폴더를 지정하면 실제 데이터와 섞이지 않아요.

## 테스트

```bash
pip install pytest
python -m pytest tests
```

API 테스트는 임시 데이터 폴더로 실제 서버를 띄우고 데모 엔진으로 데이터 → 학습 → 리포트 → 점검 → 추천 → 정리 → 삭제, 멈춘 학습 이어 하기까지 돌려요(30초 안팎). GPT-SoVITS 설정 파일을 만드는 부분은 그래픽카드 없이 따로 검사하고, 이 PC에 GPT-SoVITS가 있으면 실제 설정 파일과도 맞춰 봐요. GPU나 GPT-SoVITS 없이도 돌아가고, GitHub Actions에서 Windows와 Linux로 자동 실행돼요.

## 어디를 고치면 되나요?

| 하고 싶은 일 | 파일 |
|---|---|
| 화면 수정 | `ui/js/*.js`, `ui/style.css` (빌드 과정 없음, `index.html`이 순서대로 불러와요) |
| 처음 실행 안내 | `server/setup.py`, `ui/js/pages.js` |
| API 추가 | `server/app.py` |
| 데이터 정리 방식 개선 | `server/workers/prep.py`, `server/audio.py`, 녹음 다듬기는 `server/workers/uvr_clean.py` |
| 새 모델 연결 | [`docs/ENGINES.md`](docs/ENGINES.md)의 규칙대로: `server/engines.py`, `server/model_files.py`, `server/envs.py`, `server/workers/<id>_*.py` (예시: XTTS v2) |
| 모델 다운로드 | 파일 목록 `server/model_files.py`, 실행 도구 `server/envs.py`, 받기 `server/workers/hf_download.py` · `env_install.py`, 화면 `ui/js/pages.js`의 `libraryPage` |
| STT 탭 | 화면 `ui/js/stt.js`, 학습 `server/workers/stt_train.py`, 받아쓰기 `server/stt.py` |
| LLM 탭 | 화면 `ui/js/llm.js`, 데이터 읽기 `server/llm_data.py`, 학습·대화·내보내기 `server/workers/llm_train.py`, `llm_serve.py`, `llm_export.py` (공통 `llm_common.py`), 직접 추가하는 모델 `server/llm_bases.py` |
| 가중치 종류 감지 | `server/weights.py`의 `SIGNATURES` |

## 새 엔진 붙이기

모델 파일, 전용 실행 환경, 학습 작업자, 말하기를 어떻게 나눠 붙이는지는 **[`docs/ENGINES.md`](docs/ENGINES.md)**에 정리해 뒀어요. 아래는 요약이에요.

1. `server/engines.py`에서 `Engine`을 상속하고 `ENGINES`에 등록해요.
   - `status(settings)`: 설치돼 있는지, 사용자에게 보여줄 안내 문구
   - `train_job(model_dir, manifest, params)`: 학습 작업자 실행 인자 (`args`, 필요하면 `cwd`, `env`, `python`)
   - `synth(model, text, opts, out_path)`: 문장을 읽어 wav로 저장
   - `train_options`: 고급 설정에 보여줄 설정 목록(범위, 기본값, 쉬운 설명). 화면이 이 목록으로 저절로 그려지고, 서버가 범위를 검사해서 `params["options"]`로 넘겨줘요.
   - `can_resume = True`: 작업자가 같은 모델 폴더에서 다시 실행됐을 때 저장해 둔 지점부터 이어서 할 수 있다면
   - `kind`: `"tts"`(기본) 또는 `"stt"`. 화면은 이 값으로 엔진과 모델을 탭별로 나눠요.
2. 학습 작업자는 별도 프로세스로 돌고, 표준 출력으로 진행 상황을 알려요.
   ```
   @@{"type": "progress", "pct": 42.0, "stage": "음색 익히기"}
   @@{"type": "checkpoint", "name": "50%", "pct": 50, "path": "..."}
   @@{"type": "result", "data": {...}}
   @@{"type": "info", "data": {"epochs": 8, "batch": 4}}          # 결과 리포트의 '학습 설정'
   @@{"type": "metric", "x": 120, "values": {"loss": 0.42}}      # 실시간 그래프 (이름은 ui/js/tts-results.js의 METRIC)
   ```
   `@@`로 시작하지 않는 줄은 화면의 "자세한 기록"에 그대로 보여요. `server/workers/demo_train.py`가 가장 간단한 예시예요.
3. 외부 저장소(GPT-SoVITS 등)는 고치지 말고 **감싸기만** 해요. 그래야 원래 프로젝트의 업데이트를 따라갈 수 있어요.

## 지켜 주세요

- **사용자 문구는 쉬운 말로.** 전문 용어는 '고급 설정'이나 '자세한 기록' 안에만 써요.
- **가중치 파일은 안전하게.** pickle 기반 파일을 `weights_only=True` 없이 `torch.load` 하는 코드는 받지 않아요.
- **모델 가중치나 다른 사람의 음성 데이터는 저장소에 올리지 않아요.**
- 연결하는 엔진의 라이선스를 `Engine.license_note`에 적어 주세요.

## PR 보내기

1. 이슈로 먼저 방향을 이야기하면 좋아요 (작은 수정은 바로 PR도 괜찮아요).
2. 브랜치를 만들어 작업하고, 무엇을 왜 바꿨는지와 어떻게 확인했는지 적어 주세요.
3. 기여한 코드는 Apache License 2.0으로 배포돼요.
