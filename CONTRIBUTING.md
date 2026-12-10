# Code Handover 기여 안내

## 문제 제보

실행한 스킬, 요청 문장, 예상 결과와 실제 결과를 적어주세요. 예를 들어 구성 요소를 빠뜨린 경우 어떤 선언과 진입점에서 그 구성 요소를 확인할 수 있는지 알려주세요. 재현이 필요하면 공개 예제나 작은 합성 저장소를 사용하고, 비공개 코드와 계정 정보는 제외해 주세요.

## 변경 제안

스킬 지침, 분석 도구, 문서 템플릿은 `plugins/code-handover/skills/`에 있습니다. 문서 형식을 바꾼다면 [문서 규격](plugins/code-handover/skills/code-handover/references/document-standard.md)과 사용 예시도 확인해 주세요.

PR에는 재현 방법, 확인한 결과, 실행 환경에서 더 확인할 항목을 적어주세요. 분석 정확도 변경은 입력 소스와 문서의 결과를 함께 제시하면 검토하기 쉽습니다.

## 테스트

단위 테스트는 `tests/`에 있고 합성 입력만 사용합니다. Python 3.9 이상이면 외부 패키지 없이 실행할 수 있으며, 시작 훅 테스트는 Node.js가 PATH에 있을 때만 실행됩니다.

```sh
python -m unittest discover -s tests
```

테스트는 대상 모듈별로 묶여 있습니다. 공통 준비 코드는 `tests/support.py`에 있습니다.

| 파일 | 다루는 범위 |
|---|---|
| `test_probe.py` | 프로젝트 탐색, 인용 검증, 진입점 목록, 미사용 Java 후보 |
| `test_web_links.py` | HTTP·Nuxt 요청 추적, 정책 상수, 배포 경로 |
| `test_handover.py` | 문서 저장·갱신, 실행 폴더, 근거 변경 감지, 기능 검증 |
| `test_benchmark.py` | 합성 주문 취소 소스에 대한 필수 연결·금지 결론 채점(`benchmarks/score_web_orders.py`) |
| `test_docs_benchmark.py` | 문서 채점기(`benchmarks/score_handover_docs.py`)와 변이 시험(`benchmarks/drift_mutation.py`). `benchmarks/build_web_orders_handover.py`가 만든 합성 인수인계를 사용 |
| (같은 파일) | `benchmarks/ab_compare.py`: 스킬을 쓴 실행과 쓰지 않은 실행의 결과 폴더를 같은 정답표로 나란히 채점 |
| `test_decorator_routes.py` | Flask·FastAPI·Django·NestJS·Go 라우트 등록 목록 |
| `test_probe_commands.py` | `probe.py`의 `search`·`read`·`web-trace`·`unused-java` 정상 경로와 한계 동작 |
| `test_encodings.py` | CP949 소스 디코딩과 보고, 서유럽 인코딩 미추측, CP949 파일의 근거 저장·변경 감지 |
| `test_delivery_validation.py` | 게시 폴더 검증(`validate`): 깨진 링크, 잘못된 제목·이미지, 닫히지 않은 코드 블록, Mermaid 라벨, 첫 장 링크 누락, 폴더 밖 링크 |
| `test_evidence_validation.py` | 잘못된 근거 입력(줄 번호, 발췌 불일치, 경로 형식, 읽을 수 없는 파일)이 저장 단계에서 이유와 함께 거부되는지 |
| `test_risks.py` | `probe.py risks`: 삼키는 예외, 읽지 않는 설정, 삭제 처리기, 캐시 유지 시간, 폐기 표시 후보 |
| `test_citations.py` | 본문의 인용이 파일명으로 짧아지고 전체 경로가 노트 끝에 모이는지, 여러 파일에 맞는 이름과 파일 끝을 넘는 줄이 거부되는지 |
| `test_draft.py` | Markdown 초안 폴더의 저장·갱신, 제목 누락 안내, 읽기 어려운 줄 보고 |
| `test_reading_gaps.py` | `handover.py gaps`: 문서가 인용한 코드가 쓰지만 읽지 않은 계산 파일, 언급하지 않은 운영 항목 |
| `test_web_trace_markup.py` | `web-trace`의 XML·템플릿 해석: MyBatis 매퍼, `web.xml`, ORM 설정, 주석 처리된 마크업, XML 엔티티 거부 |
| `test_strict_check.py` | `check --strict`가 아무것도 검사하지 못한 경우(문서 폴더·소스 루트 오지정), 손상되거나 형식이 틀린 근거 기록, 손으로 고친 노트의 계속 검사, 위치만 옮겨진 줄의 알림, `.code-handover/` 탐색 제외 |
| `test_security.py` | 도구가 네트워크·프로세스 모듈, `eval`·`exec`을 쓰지 않는지, 훅이 `node:fs`·`node:path`만 쓰는지 |
| `test_jsonout.py` | 한 줄당 레코드 출력과 많은 파일 목록의 디렉터리별 요약 |
| `test_hook.py` | 세션 시작 훅 안내와 작업 폴더 처리 |
| `test_package.py` | manifest 버전 일치, 마켓플레이스·훅 경로, 문서 링크, 문서에 적힌 명령과 CLI의 일치 |

동작을 바꾸면 해당 모듈에 회귀 사례를 추가해 주세요. 비공개 코드와 실제 서비스 경로는 테스트에 넣지 않습니다.

## 분석 도구 구조

`plugins/code-handover/skills/code-handover/scripts/`의 진입점은 `probe.py`(소스 탐색)와 `handover.py`(문서 저장·검증)입니다. 나머지 모듈은 아래 역할로 나뉩니다.

| 모듈 | 역할 |
|---|---|
| `source_scope.py`, `path_roles.py` | 분석할 파일 선택과 제외, 경로 역할 분류 |
| `web_links.py`, `nuxt_requests.py`, `nuxt_services.py`, `route_traces.py`, `deployment_routes.py`, `spring_routes.py` | HTTP 요청과 처리기 연결, Nuxt 추적, Compose·Nginx 전달 경로 |
| `risk_hints.py` | 예외를 삼키는 곳, 읽지 않는 설정, 삭제 처리기 같은 위험 후보 목록(`probe.py risks`) |
| `java_evidence.py`, `source_lex.py`, `unused_java.py` | Java·웹 소스의 근거 줄, 주석 구분, 미사용 후보 |
| `jsonout.py` | 들여쓰기 없이 레코드를 한 줄씩 내는 JSON 출력 |
| `note_state.py`, `markdown_links.py`, `document_render.py` | 노트 상태 추적, 링크 검사와 전달 검사, 고정 템플릿 렌더링 |
| `evidence_changes.py`, `feature_coverage.py`, `citations.py` | 근거 변경 감지, 등록된 기능과 문서 설명의 대조, 인용 표기 정리와 확인 |
| `reading_gaps.py` | 인용한 코드에서 이어지는 파일 중 작성자가 열지 않은 계산 코드와 운영 항목 찾기(`handover.py gaps`) |
| `decorator_routes.py` | 데코레이터·라우터 호출로 쓴 라우트 등록(Python, NestJS, Go) |

`python tests/coverage_report.py [--min 90] [--missing probe.py]`는 표준 라이브러리만으로 스크립트의 줄 커버리지를 재고 실행되지 않은 줄을 함수별로 보여 줍니다(Python 3.12 이상, 하위 프로세스 포함). CI가 Python 3.13에서 최소 90%를 요구합니다.

근거 지문은 노트 옆 `.code-handover/`에 저장됩니다(`note_state.py`). 테스트에서 `CODE_HANDOVER_STATE_DIR`은 0.2.0 형식의 사용자별 상태를 읽는 호환 경로만 가리킵니다.

CI(`.github/workflows/test.yml`)는 단위 테스트 외에 `action` 작업에서 `action.yml`을 합성 인수인계에 실행해, 소스가 그대로면 통과하고 인용한 줄을 고치면 실패하는지 확인합니다.
