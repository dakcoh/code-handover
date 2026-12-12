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

테스트는 대상별로 묶여 있습니다. 공통 준비 코드는 `tests/support.py`에 있습니다.

| 다루는 범위 | 파일 |
|---|---|
| 소스 탐색과 읽기 | `test_probe.py`, `test_probe_commands.py`, `test_code_view.py`, `test_encodings.py` |
| 요청과 라우트 추적 | `test_web_links.py`, `test_web_trace_markup.py`, `test_decorator_routes.py` |
| 위험 후보와 빠진 내용 찾기 | `test_risks.py`, `test_reading_gaps.py` |
| 초안, 저장, 인용, 전달 검증 | `test_handover.py`, `test_draft.py`, `test_citations.py`, `test_evidence_validation.py`, `test_delivery_validation.py` |
| 코드 변경 감지 | `test_strict_check.py`(기본 동작은 `test_handover.py`) |
| 채점 도구 | `test_benchmark.py`, `test_docs_benchmark.py` |
| 출력, 훅, 보안, 패키지와 문서 | `test_jsonout.py`, `test_hook.py`, `test_security.py`, `test_package.py` |

동작을 바꾸면 해당 모듈에 회귀 사례를 추가해 주세요. 비공개 코드와 실제 서비스 경로는 테스트에 넣지 않습니다.

## 분석 도구 구조

`plugins/code-handover/skills/code-handover/scripts/`의 진입점은 `probe.py`(소스 탐색)와 `handover.py`(문서 저장·검증)입니다. 나머지 모듈은 아래 역할로 나뉩니다.

| 모듈 | 역할 |
|---|---|
| `source_scope.py`, `path_roles.py` | 분석할 파일 선택과 제외, 경로 역할 분류 |
| `web_links.py`, `nuxt_requests.py`, `nuxt_services.py`, `route_traces.py`, `deployment_routes.py`, `spring_routes.py` | HTTP 요청과 처리기 연결, Nuxt 추적, Compose·Nginx 전달 경로 |
| `code_view.py` | 여러 파일을 주석 없이 줄 번호와 함께 보여 주기(`probe.py code`) |
| `risk_hints.py` | 예외를 삼키는 곳, 읽지 않는 설정, 삭제 처리기 같은 위험 후보 목록(`probe.py risks`) |
| `java_evidence.py`, `source_lex.py`, `unused_java.py` | Java·웹 소스의 근거 줄, 주석 구분, 미사용 후보 |
| `jsonout.py` | 들여쓰기 없이 레코드를 한 줄씩 내는 JSON 출력 |
| `note_state.py`, `markdown_links.py`, `document_render.py` | 노트 상태 추적, 링크 검사와 전달 검사, 고정 템플릿 렌더링 |
| `evidence_changes.py`, `feature_coverage.py`, `citations.py` | 근거 변경 감지, 등록된 기능과 문서 설명의 대조, 인용 표기 정리와 확인 |
| `reading_gaps.py`, `decision_rules.py`, `number_check.py`, `claim_check.py` | `handover.py gaps`: 읽지 않은 계산 코드와 설정, 인용하지 않은 기준값, 근거와 다른 숫자, 근거 없는 설명 찾기 |
| `decorator_routes.py` | 데코레이터·라우터 호출로 쓴 라우트 등록(Python, NestJS, Go) |

`python tests/coverage_report.py [--min 90] [--missing probe.py]`는 표준 라이브러리만으로 스크립트의 줄 커버리지를 재고 실행되지 않은 줄을 함수별로 보여 줍니다(Python 3.12 이상, 하위 프로세스 포함). CI가 Python 3.13에서 최소 90%를 요구합니다.

근거 지문은 노트 옆 `.code-handover/`에 저장됩니다(`note_state.py`). 테스트에서 `CODE_HANDOVER_STATE_DIR`은 0.2.0 형식의 사용자별 상태를 읽는 호환 경로만 가리킵니다.

CI(`.github/workflows/test.yml`)는 단위 테스트 외에 `action` 작업에서 `action.yml`을 합성 인수인계에 실행해, 소스가 그대로면 통과하고 인용한 줄을 고치면 실패하는지 확인합니다.
