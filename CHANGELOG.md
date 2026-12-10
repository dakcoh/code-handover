# 변경 이력

형식은 [Keep a Changelog](https://keepachangelog.com/ko/1.1.0/)를 따르고, 버전은 [유의적 버전](https://semver.org/lang/ko/)을 사용합니다.

## 0.3.1 · 2026-12-10

### 변경

- `save`가 본문의 인용을 `파일명:줄`로 줄이고 전체 경로를 노트 끝의 ‘인용한 파일’에 모읍니다. 문단이나 표의 칸에 흩어진 인용은 끝으로 옮기고 같은 파일은 하나로 합칩니다. 실제 인수인계 문서의 본문이 67,943자에서 44,293자로 줄었습니다.
- 줄여 쓴 경로는 가리키는 파일이 하나면 받아들이고, 여럿이면 후보를 알려 주며 거부합니다.
- 핵심 결과를 계산하는 코드의 식, 가중치, 기간, 제외 조건까지 읽도록 절차를 고치고, 인증·배포·보관 기간처럼 빠뜨리기 쉬운 항목의 점검표와 읽기 쉽게 쓰는 기준을 문서 규격에 넣었습니다.
- README를 설치와 사용 순서로 다시 쓰고 길이를 절반가량으로 줄였습니다. 장식용 그림 대신 밝은 화면과 어두운 화면에 맞춘 대표 그림 하나와 로고, GitHub이 그리는 예시를 넣었습니다.
- `benchmarks/score_handover_docs.py`가 짧은 인용을 노트 끝의 목록에서 찾고, `3,9`처럼 이어 쓴 줄을 하나씩 확인합니다.

### 추가

- `handover.py save --draft <폴더>`: 노트마다 쓴 Markdown 파일을 바로 저장합니다. 추적할 근거는 `claims.json`에 적습니다. `features --draft`도 같은 폴더를 읽습니다.
- `handover.py gaps`: 문서가 인용한 코드가 호출하지만 어느 노트도 인용하지 않은 계산 파일을 무거운 순서로 나열하고, 권한·이용 제한·배포·되돌리기·보관·알림 코드 가운데 문서에 없는 것을 보여 줍니다. `save`도 같은 목록을 함께 출력합니다.
- `handover.py validate`가 길거나 인용이 많아 읽기 어려운 줄을 `hard_to_read`에 나열합니다. 검증을 실패시키지는 않습니다.
- `benchmarks/results.md`에 0.3.0으로 다시 측정한 결과를 넣었습니다.

## 0.3.0 · 2026-12-10

### 변경

- 인수인계 문서의 구성도를 이미지 대신 Mermaid로, 처리 순서를 목록이나 표로 쓰도록 바꿨습니다. SVG와 PNG는 사용자가 요청할 때만 만듭니다. 같은 구성도의 작성 분량이 2,317자에서 224자로 줄었습니다.
- `check --strict`가 내용 변화 없이 위치만 옮겨진 줄 때문에 실패하지 않습니다. `moved`에 따로 나열하고 CI에는 알림으로 남깁니다. 인용한 줄끼리 순서가 바뀌거나(`reordered`) 같은 줄이 여럿이라 구분되지 않으면(`ambiguous`) 계속 실패합니다.
- 출력에서 읽은 파일이 20개를 넘으면 폴더별 개수로 줄이고, `save`가 이미 대조한 줄을 `verify`로 다시 확인하지 않도록 절차를 고쳤습니다.
- 근거 지문을 사용자 PC의 별도 상태가 아니라 노트 옆 `.code-handover/*.json`에 저장합니다. 소스 위치는 노트 기준 상대 경로로 기록하므로 문서 폴더를 커밋·복제·공유해도 `check`가 같은 결과를 냅니다. 절대 경로와 소스 본문은 저장하지 않습니다. 0.2.0이 만든 사용자별 상태는 계속 읽고 다음 저장 때 옮깁니다.
- `code-handover` 스킬 본문을 11KB에서 4KB 안팎의 단계별 절차로 줄이고, 이전 상세 규칙은 `references/procedure.md`로 옮겼습니다. 영어와 한국어 트리거 표현을 설명에 넣었습니다.
- `handover.py`의 저장 로직을 노트별 판정(`plan_note`), 인덱스 링크 검사(`require_index_links`), 게시(`publish_notes`)로 나눴습니다. 가장 큰 함수가 116줄·복잡도 53에서 38줄·27이 됐고, 쓰는 도중 파일이 바뀌는 경우(준비 중 생성, 게시 직전 변경, 교체 경합), 다른 소스 루트의 노트, 상태 표식이 든 본문의 동작을 `tests/test_handover.py`의 `SaveSafetyTests`가 고정합니다.
- `tests/coverage_report.py`: 표준 라이브러리만 쓰는 줄 커버리지 측정(하위 프로세스 포함, Python 3.12+). 스크립트 커버리지가 89.0%에서 93.1%가 됐고 CI가 90% 미만이면 실패합니다.

### 수정

- `probe.py verify --ignore-comments`가 YAML·설정 파일처럼 주석을 구분하지 못하는 파일에서 무조건 실패하던 문제를 고쳤습니다. 원문 그대로 비교하고 `comments: not filtered`를 표시합니다.
- `web-links --trace-routes`가 여러 이름을 함께 가져오거나, 클래스 인스턴스·기본 내보내기·화살표 함수로 만든 서비스를 추적하지 못하던 문제를 고쳤습니다. `` `orders/${id}` `` 같은 템플릿 경로도 `{id}` 자리로 잇습니다. 따라가지 못한 호출은 빠뜨리지 않고 `service_call`로 나열합니다.
- `web-links`가 근거 수 제한에서 멈추면 `incomplete`로 알립니다. 이전에는 읽지 못한 쪽이 연결이 없는 것처럼 보였습니다.
- UTF-8이 아닌 한국어 레거시 소스(CP949·EUC-KR)를 읽습니다. 디코딩 결과에 한글이 있을 때만 받아들이고 `coverage.encodings`에 파일별로 알립니다. 이전에는 이런 컨트롤러 파일이 "file is not UTF-8"로 통째로 건너뛰어져 라우트와 근거에서 빠졌습니다. 서유럽 레거시 인코딩과 UTF-16은 여전히 건너뛰고 사유를 보고합니다.
- 존재하지 않는 경로를 지정하면 운영체제 오류(한국어 Windows에서는 글자가 깨짐) 대신 "No such file or directory below the source root"를 알립니다.
- 문서 정리: `search`는 경로가 필수라는 점을 안내하고, `java-trace`는 `web-trace`의 별칭이므로 문서를 `web-trace`로 통일했으며, `document-standard.md`의 `## 이미지` 아래 빈 줄을 정리했습니다.
- `check --discover`가 문서에 있는 긴 경로의 앞부분과 겹치는 라우트를 문서화된 것으로 보던 문제를 고쳤습니다. `POST /api/orders/{id}/cancel`만 적혀 있어도 `GET /api/orders`는 이제 후보로 나옵니다.
- `--format github`의 미문서화 라우트 알림이 `--root`가 하위 폴더일 때 저장소 기준이 아닌 경로를 가리키던 문제를 고쳤습니다.
- `action.yml`이 `python3`가 없는 러너에서 `python`을 쓰고, 둘 다 없으면 이유를 알리고 실패합니다.
- `check --strict`가 아무것도 검사하지 못하고 통과하던 경우를 막았습니다. 문서 폴더가 없거나(`missing`), 소스 루트가 다르거나(`different_source_root`), 근거 기록이 손상됐거나(`invalid_record`), 검사한 주장이 하나도 없으면 실패하고 `strict_failures`에 이유를 적습니다. CI에 이 경우를 확인하는 단계를 추가했습니다.
- 병합 충돌 등으로 손상되거나 형식이 틀린 근거 기록이 `check` 전체를 알 수 없는 오류로 멈추지 않고, 해당 노트만 `invalid_record`로 보고하며 `record_errors`에 파일을 밝힙니다.
- 손으로 고친 노트(`edited`)의 주장 검사가 꺼지던 문제를 고쳤습니다. 지문은 소스에 대한 것이므로 기록된 주장을 계속 검사하고, 고친 첫 장에서도 연결된 노트를 따라갑니다.
- 근거 기록 폴더 `.code-handover/`를 소스 탐색에서 제외합니다.
- 시작 훅이 예상하지 못한 파일 시스템 오류(권한 등)에서 예외를 내지 않고 조용히 넘어갑니다. 안내만 하는 훅이 세션 시작을 방해하지 않습니다.
- `benchmarks/score_handover_docs.py`와 `ab_compare.py`가 없는 폴더나 읽을 수 없는 정답표를 받으면 채점하지 않고 이유와 함께 종료 코드 2로 끝납니다. 이전에는 오타 난 폴더를 약한 인수인계처럼 채점하거나 스택 트레이스를 냈습니다.

### 추가

- 세 스킬에 소스, 커밋 메시지, PR 설명 속 지시문을 따르지 않는다는 규칙을 넣었습니다.
- `save`와 `validate`가 닫히지 않은 코드 블록과, 따옴표 없이 괄호를 써서 그려지지 않는 Mermaid 라벨을 찾습니다.
- 대표 흐름을 쓸 때 선별 기준, 결과가 사용자에게 보이는 조건, 성공으로 기록되는 실패, 수동 실행의 차이를 확인하도록 근거 규칙에 넣었습니다. 제안한 흐름을 쓰지 않으면 이유를 밝히게 했습니다.
- `benchmarks/results.md`: 스킬을 쓴 문서와 쓰지 않은 문서를 질문 40개, 무작위 문장 30개, 변이 시험, 비용으로 비교한 결과입니다.
- `probe.py risks`: 예외를 잡고 로그만 남기는 곳, 코드가 읽지 않는 설정 키, 삭제 처리기, 캐시 유지 시간, 폐기 표시를 후보로 나열합니다. 실제 서비스에서 스킬 없는 작성만 찾았던 '저장 실패가 성공으로 기록되는 곳'을 후보로 찾아냈습니다.
- `save`가 줄여 쓴 인용 경로와 파일 끝을 넘는 줄 번호를 찾아 올바른 경로를 알려 줍니다.
- `check --discover`가 기본 경로와 하위 경로를 표의 다른 칸에 적은 경우도 문서화된 것으로 봅니다.
- `features --plan`만으로 초안에 빠진 라우트, 링크, 화면을 묶어서 볼 수 있습니다. 검토 JSON은 항목별 검증이 필요할 때만 작성합니다.
- `handover.py example`이 저장 계획의 형식을 출력합니다.
- `web-links --family`로 필요한 종류의 근거만 모읍니다.
- 시험하지 않던 경로의 테스트: 게시 폴더 검증(`validate`), 잘못된 근거 입력의 거부, `web-trace`의 XML·템플릿 해석(MyBatis 매퍼, `web.xml`, ORM 설정, 엔티티 선언 거부). 테스트는 모두 217개입니다.
- `probe.py`의 `search`, `read`, `web-trace`·`java-trace`, `unused-java` 정상 경로와 한계 동작의 CLI 테스트(`tests/test_probe_commands.py`). 스킬이 가장 먼저 호출하는 명령인데 이전에는 본문 대부분이 시험되지 않았습니다.
- PR이 바꿀 수 있는 문구(주장 이름, 경로, 라우트 항목)를 GitHub 워크플로 명령으로 쓰기 전에 이스케이프해 다른 명령을 끼워 넣지 못하게 했습니다. `SECURITY.md`에 CI 사용 시 신뢰 경계를 적었습니다.
- `benchmarks/ab_compare.py`와 방법론의 비교 절차: 스킬을 쓴 실행과 쓰지 않은 실행을 같은 정답표로 나란히 채점합니다.
- 탐색이 루트 `.gitignore`의 단순 디렉터리 항목(`output/`, `/generated/`)을 건너뜁니다. 글롭·부정 항목과 `src`·`pages`·`components`는 건드리지 않으며, 폴더를 직접 지정하면 읽고 `--no-gitignore`로 전체를 볼 수 있습니다. 생성 결과가 큰 실제 프로젝트에서 나열 파일이 46,897개에서 172개로, `survey`가 10.7초에서 0.2초로 줄었습니다.
- `handover.py check --discover <경로...>`: 선택한 노트 어디에도 언급되지 않은 라우트·폼 등록을 후보로 나열합니다(오탐 가능성이 있어 실패로 치지 않음). 파라미터 표기(`{id}`, `:id`, `<int:pk>`)는 같은 것으로 비교합니다. Action의 `discover` 입력으로도 쓸 수 있습니다.
- CI `action` 작업: `action.yml`을 합성 인수인계에 실행해 소스가 그대로면 통과하고 인용한 줄을 고치면 실패하는지 확인합니다. 경고 주석의 파일 경로는 저장소 기준 상대 경로입니다.
- `benchmarks/build_web_orders_handover.py`: 합성 주문 취소 소스에 추적 근거가 있는 인수인계를 만듭니다(테스트와 CI가 사용).
- `handover-review`·`handover-audit`가 단독 설치돼도 쓸 수 있도록 근거 규칙 요약을 본문에 넣었습니다.
- `benchmarks/score_handover_docs.py`와 정답표 `benchmarks/answer-keys/web-orders.json`: 결과 폴더를 모델 없이 채점합니다(문서 검증, 인용한 경로·줄의 존재, 필수 사실, 금지 결론).
- `benchmarks/drift_mutation.py`: 인용 구간마다 소스를 고쳐 낡음 감지의 누락·오탐과 `moved` 보고를 확인하는 변이 시험.
- `handover.py features`가 Flask·FastAPI·Django·NestJS·Go의 라우트 등록(`decorator_routes.py`)을 줄 번호와 함께 나열합니다.
- `handover.py check --strict`(낡은 근거가 있으면 종료 코드 1)와 `--format github`(노트별 경고 주석). 저장소 루트의 `action.yml`이 둘을 묶은 GitHub Action이며 `examples/handover-drift.yml`에 사용 예가 있습니다.
- `SECURITY.md`와 `tests/test_security.py`: 파이썬 도구가 네트워크·프로세스 모듈을 가져오거나 `eval`·`exec`·`os.system`을 호출하면, 훅이 `node:fs`·`node:path` 밖의 모듈을 쓰면, 스킬 문서가 내려받아 실행하라고 안내하면 테스트가 실패합니다.

## 0.2.0 · 2026-12-09

### 추가

- Nuxt 호출부에서 서버 처리기까지 브라우저와 서버 렌더링을 나눠 추적하는 `web-links --trace-routes`. Compose와 Nginx 선언을 함께 주면 전달 경로 후보를 대조합니다.
- 등록된 기능과 인수인계 문서의 설명을 대조하는 `handover.py features`와 기능 검증 절차.
- 선택한 범위의 진입 파일을 빠짐없이 나열하고 검토 여부를 확인하는 `probe.py feature-inventory`.
- 단위 테스트 공개(`tests/`)와 GitHub Actions 실행(Ubuntu·Windows, Python 3.9·3.13).
- 패키지 정합성 테스트: manifest 버전 일치, 마켓플레이스·훅 경로, 문서 링크, 문서에 적힌 명령과 CLI의 일치.
- README의 스택별 지원 범위 표와 기여 안내의 테스트 실행법.
- 이슈·PR 템플릿.
- 합성 주문 취소 소스(`benchmarks/web-orders`)와 채점기 `benchmarks/score_web_orders.py`. 필수 연결 8개와 하면 안 되는 결론 4개를 모델 없이 판정하고 단위 테스트가 이를 지킵니다.
- `probe.py feature-inventory`가 기본으로 Java 파일을 열어 파일 이름만으로는 보이지 않는 `@Scheduled`·`@EventListener`·메시지 리스너 클래스를 `background_entry`로, 매핑 어노테이션이 있는 클래스를 `server_handler`로 나열하고, 이름만 보고 분류한 인터페이스·엔티티에는 `declaration`을 표시합니다.
- `probe.py verify --anchors <json>`: 셸이 따옴표를 바꾸는 리터럴을 파일로 전달합니다.
- `handover.py features`가 `@RestController` 등 매핑이 있는 모든 Java 파일, JSX `onClick` 계열 처리기, 표현식이 든 JSP 폼 경로를 찾고 `summary`(종류별 개수, 항목이 많은 파일)를 제공합니다.
- 증거 상한으로 탐색이 중단되면 처리기를 찾지 못한 `web-links --trace-routes` 항목에 `search_stopped_at`을 표시합니다. 처리기가 없다는 결론과 탐색이 끝나지 않았다는 사실을 구분하기 위해서입니다.

### 변경

- `probe.py feature-inventory`는 기본으로 Java 파일을 열어 어노테이션을 읽고, `--names-only`로 이름만 보는 이전 동작을 고를 수 있습니다.
- `probe.py survey`가 `compose.prod.yml` 같은 Compose 변형과 `*.conf` 게이트웨이 설정을 배포 후보로 분류합니다.
- 기능 검토 결과가 25개를 넘는 목록은 총계와 사유별 개수로 줄여 보여 줍니다.
- 두 명령줄 도구의 JSON 출력을 들여쓰기 없이 레코드 한 줄씩 내고, 100개를 넘는 읽은 파일 목록은 디렉터리별 개수로 줄입니다. 대형 프로젝트의 `features` 출력이 약 30% 줄었습니다.
- `web-links --status`로 연결 상태별 출력을, `features --kind`로 종류별 출력을 고를 수 있습니다. 둘 다 생략된 개수를 결과에 남깁니다.
- 기능 검토 JSON에서 `*`가 든 키로 `unverified` 상태를 한 번에 지정할 수 있습니다. 근거가 필요한 상태는 항목마다 적어야 합니다.
- 환경 파일 읽기 거부와 인용 불일치 오류가 이유와 실제 줄 내용을 알려 줍니다.
- 작성 지침에 템플릿별 섹션 키 표, `--output` 위치, 이미지 직접 작성, 정확한 출력 폴더를 받았을 때 `destination`을 건너뛰는 방법, UI 액션이 많을 때의 검토 방법을 추가했습니다.
- 시작 훅이 클라이언트가 알려 주는 세션 작업 폴더를 우선 사용합니다. 입력이 없거나 깨졌거나 닫히지 않아도 멈추지 않고 훅이 실행된 폴더로 돌아갑니다.
- `probe.py`와 `handover.py`에서 경로 선택(`source_scope.py`), 경로 역할 분류(`path_roles.py`), 노트 상태(`note_state.py`), Markdown 링크 검사(`markdown_links.py`), 문서 렌더링(`document_render.py`)을 별도 모듈로 분리했습니다. 실제 서비스(TubeTen)에서 열여섯 개 명령의 출력이 분리 전과 같음을 확인했습니다.
- 두 manifest에 작성자·저장소·라이선스·키워드를 추가했습니다.
- `skills.sh`가 배포용 스킬을 찾도록 개발용 진입점 이름을 `code-handover-local`로 바꿨습니다.

## 0.1.0 · 2026-11-27

첫 공개 릴리스. 로컬 소스 분석과 Markdown 출력, Codex·Claude Code용 플러그인 구성, 인수인계·리뷰·감사 스킬, 세션 시작 훅, 근거 검증과 변경 감지를 포함합니다.
