# Gemini API 용도별 모델 카탈로그 (GitHub Hosting)

Google Gemini API(`https://generativelanguage.googleapis.com/v1beta/models`)에서 제공하는 전체 모델 목록을 실시간으로 가져와 **용도별(문서 작성, 이미지 제작, 음악 제작, 음성(TTS) 제작, 동영상 제작)**로 분류하고, **최신 모델 자동 추천 + 수동 추천 모델 직접 지정 + GitHub Pages 기반 JSON 공개 및 대시보드**까지 모두 GitHub에서 자동으로 제공하는 프로젝트입니다.

---

## 주요 기능

1. **실시간 Gemini API 동기화 (`Sync Gemini Models`)**
   - `pageSize` / `pageToken` 페이지네이션을 지원하여 전체 모델 목록을 누락 없이 수집합니다.
   - GitHub Actions 스케줄(`0 */6 * * *`, 6시간마다) 및 설정/코드 변경 시 자동 실행되며, `workflow_dispatch`로 언제든 수동 실행할 수 있습니다.
   - `contentHash` 비교를 통해 실제 모델/추천 변경이 있을 때만 `data/` 커밋을 생성합니다.
2. **용도별 자동 분류**
   - `document`: 문서 작성 (텍스트 및 일반 멀티모달 생성 모델)
   - `image`: 이미지 제작 (`gemini-*-image`, `imagen-*` 등)
   - `music`: 음악 제작 (`lyria-*`, 음악 생성 모델)
   - `tts`: 음성(TTS) 제작 (`*-tts*`, 음성 합성 모델)
   - `video`: 동영상 제작 (`veo-*`, `gemini-omni-*`, `genie-*` 등)
   - `other`: 기타 모델 (임베딩, Live, Decision, Gemma 등)
3. **최신 모델 자동 추천 + 수동 지정 지원**
   - 기본적으로 각 용도별 최신·안정 버전 모델을 자동으로 추천(`isRecommended: true`)합니다.
   - 특정 모델을 직접 추천 모델로 고정하거나 다시 자동 추천으로 되돌릴 수 있습니다.
   - 수동 지정 중 더 새로운 자동 추천 후보가 등장하면 `newerAutoModelAvailable: true`로 알려주며, 지정한 모델이 API 목록에서 사라진 경우 자동으로 대체 모델을 추천하고 `warning`을 기록합니다.
4. **GitHub 기반 공개 JSON & 웹 뷰어**
   - GitHub Pages 대시보드에서 용도별 모델 목록, 추천 모델, 엔드포인트 URL을 확인할 수 있습니다.
   - 외부 앱/서비스는 GitHub Pages URL 또는 `raw.githubusercontent.com` URL을 그대로 `GET` 요청하여 JSON을 소비할 수 있습니다.

---

## GitHub 저장소 연결 및 초기 설정 가이드

### 1. GitHub 저장소에 코드 올리기

```bash
git init
git add .
git commit -m "feat: initialize Gemini API purpose-categorized model catalog"
git branch -M main
git remote add origin https://github.com/<OWNER>/<REPO>.git
git push -u origin main
```

### 2. `GEMINI_API_KEY` 시크릿 등록

1. GitHub 저장소의 **Settings → Secrets and variables → Actions**로 이동합니다.
2. **New repository secret**을 클릭합니다.
3. Name에 `GEMINI_API_KEY`, Secret에 Google AI Studio에서 발급한 Gemini API 키를 입력하고 저장합니다.

> 보안상 API 키는 URL 쿼리스트링이 아닌 `x-goog-api-key` HTTP 헤더로만 전송됩니다.

### 3. GitHub Pages 활성화

1. GitHub 저장소의 **Settings → Pages**로 이동합니다.
2. **Build and deployment → Source**를 **GitHub Actions**로 선택합니다.

### 4. 첫 실시간 동기화 실행

1. 저장소의 **Actions → Sync Gemini Models** 워크플로우로 이동합니다.
2. **Run workflow** 버튼을 클릭하여 실행합니다.
3. 완료되면 `data/` 디렉터리에 최신 JSON 파일이 커밋되고 GitHub Pages가 배포됩니다.

---

## 공개 JSON 엔드포인트

`<OWNER>`와 `<REPO>`를 본인 저장소 이름으로 바꾸어 사용하세요.

### GitHub Pages URL (권장)

| 용도 | URL |
| :--- | :--- |
| 전체 모델 카탈로그 | `https://<OWNER>.github.io/<REPO>/models.json` |
| 용도별 추천 모델 요약 | `https://<OWNER>.github.io/<REPO>/recommended.json` |
| 문서 작성 모델 | `https://<OWNER>.github.io/<REPO>/categories/document.json` |
| 이미지 제작 모델 | `https://<OWNER>.github.io/<REPO>/categories/image.json` |
| 음악 제작 모델 | `https://<OWNER>.github.io/<REPO>/categories/music.json` |
| 음성(TTS) 제작 모델 | `https://<OWNER>.github.io/<REPO>/categories/tts.json` |
| 동영상 제작 모델 | `https://<OWNER>.github.io/<REPO>/categories/video.json` |
| 대시보드 웹 UI | `https://<OWNER>.github.io/<REPO>/` |

### GitHub Raw URL (대안)

- `https://raw.githubusercontent.com/<OWNER>/<REPO>/main/data/models.json`
- `https://raw.githubusercontent.com/<OWNER>/<REPO>/main/data/recommended.json`
- `https://raw.githubusercontent.com/<OWNER>/<REPO>/main/data/categories/<category>.json`

### `recommended.json` 응답 구조 예시

```json
{
  "schemaVersion": "1.0.0",
  "syncStatus": "synced",
  "generatedAt": "2026-12-06T00:00:00Z",
  "recommendedModels": {
    "document": "gemini-4-carbon",
    "image": "imagen-3.0-generate-002",
    "music": "lyria-3.5",
    "tts": "gemini-3.8-flash-tts",
    "video": "veo-3.1-generate-preview"
  }
}
```

---

## 추천 모델 직접 수정 및 지정 방법

### 방법 1: GitHub Actions UI로 즉시 변경 (권장)

1. GitHub 저장소의 **Actions → Set Recommended Model** 워크플로우로 이동합니다.
2. **Run workflow**를 클릭하고 아래 값을 입력합니다.
   - `category`: `document`, `image`, `music`, `tts`, `video` 중 선택
   - `mode`: `manual`(직접 지정) 또는 `auto`(최신 모델 자동 추천으로 복귀)
   - `model_id`: `manual`일 때 추천할 모델 ID 입력 (예: `gemini-2.5-pro`)
   - `note`: 변경 사유 메모 (선택)
   - `sync_and_deploy`: `true` 유지 시 `config/recommendations.json` 반영과 동시에 JSON 재생성 및 GitHub Pages 배포까지 한 번에 완료됩니다.

### 방법 2: GitHub 웹에서 `config/recommendations.json` 직접 편집

[config/recommendations.json](config/recommendations.json) 파일을 GitHub 웹 에디터에서 열어 원하는 카테고리의 `mode`와 `recommendedModel`을 수정한 뒤 `main` 브랜치에 커밋(또는 PR 병합)합니다.

```json
{
  "schemaVersion": "1.0.0",
  "categories": {
    "document": {
      "mode": "manual",
      "recommendedModel": "gemini-4-neon",
      "note": "속도와 비용 균형을 위해 Neon 모델 고정"
    },
    "image": {
      "mode": "auto",
      "recommendedModel": null,
      "note": ""
    }
  },
  "categoryOverrides": {},
  "excludeModels": [],
  "extraModels": []
}
```

`main` 브랜치에 `config/**` 변경이 푸시되면 `Sync Gemini Models` 워크플로우가 자동으로 실행되어 JSON과 Pages를 갱신합니다.

---

## 자동 추천 순위 기준 및 고급 커스터마이징

### 자동 추천(`mode: "auto"`) 순위 기준

동일 카테고리 내 모델은 아래 우선순위에 따라 자동 순위(`autoRank`)가 매겨집니다.

1. 지원 중단(`deprecated` / `discontinued`) 모델 제외
2. 정식/프리뷰(`stable`, `preview`) 모델을 `experimental`보다 우선
3. 날짜 기반 별칭(`*-latest`)보다 명시적 버전 표기 모델 우선
4. 모델 버전 번호 (예: `4.0` > `3.8` > `3.1` > `2.5`)
5. 안정성 단계 (`stable` > `preview` > `experimental`)
6. 모델 티어 (`carbon`/`ultra` > `neon`/`pro` > `hydrogen`/`flash` > `lite`/`mini`)
7. 날짜 스냅샷(`-05-06`, `-001`)보다 대표 모델 ID 우선, 스냅샷 간에는 최신 날짜/리비전 우선

> 참고: 동영상 카테고리처럼 서로 다른 모델 계열(`veo-3.1-*` vs `gemini-omni-1.2-*`)이 공존하는 경우 버전 숫자 기준으로 우선순위가 결정되므로, 특정 계열을 우선 노출하려면 `Set Recommended Model`로 원하는 모델을 고정할 수 있습니다.

### 고급 설정 (`config/recommendations.json`)

- `categoryOverrides`: 특정 모델의 분류를 강제로 지정합니다.
  ```json
  "categoryOverrides": {
    "gemini-4-live": ["tts", "other"]
  }
  ```
- `excludeModels`: JSON 목록에서 제외할 모델 ID 배열입니다.
- `extraModels`: `v1beta/models` 응답에 일시적으로 포함되지 않는 모델을 수동 추가할 때 사용합니다.

---

## 로컬 개발 및 테스트

외부 패키지 설치 없이 Python 3.10 이상 표준 라이브러리만으로 동작합니다.

### PowerShell (Windows)

```powershell
# 단위 테스트 실행
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v

# 설정 및 생성 JSON 검증
python -m gemini_models validate

# 샘플 픽스처로 오프라인 동기화 및 대시보드 번들 생성 테스트
python -m gemini_models sync --input-file tests/fixtures/sample_api_models.json --output-dir .tmp_verify/data --pages-dir .tmp_verify/site

# 실제 Gemini API 키로 로컬 동기화 실행
$env:GEMINI_API_KEY = "YOUR_API_KEY"
python -m gemini_models sync --output-dir data --pages-dir _site
```

### Bash (macOS / Linux)

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m gemini_models validate
PYTHONPATH=src python -m gemini_models sync --input-file tests/fixtures/sample_api_models.json --output-dir .tmp_verify/data --pages-dir .tmp_verify/site
```
