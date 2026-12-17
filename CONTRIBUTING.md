# Contributing

이슈와 PR은 한국어, 영어 모두 받습니다. Korean or English is fine.

## 개발 환경

```bash
python -m venv .venv
.venv\Scripts\activate
pip install torch --index-url https://download.pytorch.org/whl/cu126
pip install -r requirements.txt
python run.py --server   # http://127.0.0.1:8765
```

테스트할 때는 `STUDIO_HOME`으로 다른 데이터 폴더를 지정하면 실제 데이터와 섞이지 않는다.

## 테스트

```bash
pip install pytest
python -m pytest tests
```

임시 데이터 폴더로 실제 서버를 띄우고 데모 엔진으로 데이터 정리부터 학습, 리포트, 점검, 삭제, 이어 하기까지 돌린다(1분 안팎). GPU나 GPT-SoVITS 없이 돌아가고, GitHub Actions에서 Windows와 Linux로 실행된다. GPT-SoVITS가 설치된 PC에서는 실제 설정 파일과의 호환도 같이 검사한다.

## 파일 위치

| 하고 싶은 일 | 파일 |
|---|---|
| 화면 | `ui/js/*.js`, `ui/style.css` (빌드 없음, `index.html`이 순서대로 불러옴) |
| 처음 실행 안내 | `server/setup.py`, `ui/js/pages.js` |
| API 추가 | `server/app.py` |
| 데이터 정리 방식 개선 | `server/workers/prep.py`, `server/audio.py`, 녹음 다듬기는 `server/workers/uvr_clean.py` |
| 새 모델 연결 | [`docs/ENGINES.md`](docs/ENGINES.md)의 규칙대로: `server/engines.py`, `server/model_files.py`, `server/envs.py`, `server/workers/<id>_*.py` (예시: XTTS v2) |
| 모델 다운로드 | 파일 목록 `server/model_files.py`, 실행 도구 `server/envs.py`, 받기 `server/workers/hf_download.py` · `env_install.py`, 화면 `ui/js/pages.js`의 `libraryPage` |
| STT 탭 | 화면 `ui/js/stt.js`, 학습 `server/workers/stt_train.py`, 받아쓰기 `server/stt.py` |
| LLM 탭 | 화면 `ui/js/llm.js`, 데이터 읽기 `server/llm_data.py`, 학습·대화·내보내기 `server/workers/llm_train.py`, `llm_serve.py`, `llm_export.py` (공통 `llm_common.py`), 직접 추가하는 모델 `server/llm_bases.py` |
| 가중치 종류 감지 | `server/weights.py`의 `SIGNATURES` |

## 새 엔진 붙이기

자세한 규칙은 [`docs/ENGINES.md`](docs/ENGINES.md). 요약:

1. `server/engines.py`에서 `Engine`을 상속하고 `ENGINES`에 등록한다.
   - `status(settings)`: 설치돼 있는지, 사용자에게 보여줄 안내 문구
   - `train_job(model_dir, manifest, params)`: 학습 작업자 실행 인자 (`args`, 필요하면 `cwd`, `env`, `python`)
   - `synth(model, text, opts, out_path)`: 문장을 읽어 wav로 저장
   - `train_options`: 고급 설정 항목(범위, 기본값, 설명). 화면은 이 목록으로 그려지고, 서버가 범위를 검사해 `params["options"]`로 넘긴다.
   - `can_resume = True`: 같은 모델 폴더로 다시 실행하면 저장 지점부터 이어서 할 수 있는 경우
   - `kind`: `"tts"`(기본), `"stt"`, `"llm"`. 탭 구분에 쓴다.
2. 학습 작업자는 별도 프로세스로 돌고 표준 출력으로 진행 상황을 보낸다.
   ```
   @@{"type": "progress", "pct": 42.0, "stage": "음색 익히기"}
   @@{"type": "checkpoint", "name": "50%", "pct": 50, "path": "..."}
   @@{"type": "result", "data": {...}}
   @@{"type": "info", "data": {"epochs": 8, "batch": 4}}          # 결과 리포트의 '학습 설정'
   @@{"type": "metric", "x": 120, "values": {"loss": 0.42}}      # 실시간 그래프 (이름은 ui/js/tts-results.js의 METRIC)
   ```
   `@@`로 시작하지 않는 줄은 '자세한 기록'에 그대로 나온다. 가장 간단한 예시는 `server/workers/demo_train.py`.
3. GPT-SoVITS 같은 외부 저장소는 고치지 않고 감싸서 쓴다. 원래 프로젝트 업데이트를 따라가기 위해서.

## 규칙

- 화면 문구는 쉬운 말로. 전문 용어는 '고급 설정'과 '자세한 기록'에만.
- pickle 기반 파일을 `weights_only=True` 없이 `torch.load`하는 코드는 받지 않는다.
- 모델 가중치나 다른 사람의 음성 데이터는 저장소에 올리지 않는다.
- 연결하는 엔진의 라이선스는 `Engine.license_note`에 적는다.

## PR 보내기

1. 큰 변경은 이슈로 먼저 방향을 맞춘다. 작은 수정은 바로 PR.
2. PR에는 무엇을 왜 바꿨는지, 어떻게 확인했는지 적는다.
3. 기여한 코드는 Apache License 2.0으로 배포된다.
