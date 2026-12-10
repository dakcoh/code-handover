<h1 align="center">
  <img src="docs/assets/code-handover-mark.svg" width="368" alt="Code Handover">
</h1>

<p align="center">소스코드에서 프로젝트의 구조와 업무 흐름을 읽고 인수인계 문서를 만듭니다.</p>

<p align="center">
  <a href="https://github.com/dakcoh/code-handover/actions/workflows/test.yml"><img src="https://github.com/dakcoh/code-handover/actions/workflows/test.yml/badge.svg" alt="tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/dakcoh/code-handover" alt="license"></a>
</p>

<p align="center"><a href="README.en.md">English</a> · 한국어</p>

<p align="center">
  <img src="docs/assets/supported-clients.svg" width="230" height="74" alt="지원 도구 두 가지, Codex와 Claude Code">
</p>

<p align="center">
  <a href="#결과-미리보기">결과 미리보기</a>
  &nbsp;·&nbsp;
  <a href="#폴더-구조">폴더 구조</a>
  &nbsp;·&nbsp;
  <a href="#설치">설치</a>
  &nbsp;·&nbsp;
  <a href="#첫-요청">첫 요청</a>
</p>

<p align="center">
  <img src="docs/assets/handover-flow.svg" width="840" alt="소스코드에서 업무 지도를 만들고, 코드 근거가 있는 인수인계 문서로 정리하는 과정">
</p>

## 결과 미리보기

가상의 상품 서비스로 구성한 첫 장 예시입니다. 업무마다 담당 구성과 처음 읽을 문서를 연결합니다.

<p align="center">
  <img src="docs/assets/handover-preview.svg" width="840" alt="상품 검색과 등록의 담당 구성, 처음 읽을 문서, 컴파일러 JDK 21, 컴파일 대상 Java 17, Gradle 8.7을 보여주는 첫 장 예시">
</p>

## 코드가 바뀌면 문서가 알려줍니다

인수인계 문서는 쓰는 순간부터 낡기 시작합니다. 이 스킬은 문서의 각 주장이 인용한 소스 줄을 지문으로 저장하고, 나중에 `check`로 다시 대조합니다. CI에 넣으면 코드를 고친 PR에서 낡은 문장을 바로 짚어 줍니다.

```text
::warning file=details/flows/cancel.md::Stale handover claim '실패하면 409': mvc/OrderController.java:15 changed
```

- 코드를 읽기만 합니다. 네트워크, 하위 프로세스, 코드 실행을 쓰지 않고 테스트로 강제합니다([SECURITY.md](SECURITY.md)).
- 파일은 지정한 출력 폴더에만 씁니다. 지문은 노트 옆 `.code-handover/`에 소스 본문과 절대 경로 없이 저장되므로, 문서 폴더를 커밋하면 팀과 CI가 같은 검사를 합니다.

GitHub Actions:

```yaml
- uses: dakcoh/code-handover@main
  with:
    docs: docs/shop_code-handover/shop_20261210090000
```

로컬에서는 `python handover.py --output <문서 폴더> check --root <소스> --strict`를 실행합니다. `--strict`는 낡은 주장이 있을 때뿐 아니라 문서 폴더나 소스 루트를 잘못 지정해 아무 주장도 검사하지 못했을 때, 근거 기록이 손상됐을 때도 실패합니다. 인용한 줄이 내용 그대로 위치만 옮겨졌다면 실패하지 않고 알림만 남깁니다. 손으로 고친 노트도 기록된 주장은 계속 검사합니다. `--discover <소스 경로...>`를 더하면 문서에 언급되지 않은 새 라우트 등록도 후보로 알려 줍니다. 전체 예시는 [handover-drift.yml](examples/handover-drift.yml)입니다.

## 폴더 구조

<p align="center">
  <img src="docs/assets/handover-folder.svg" width="840" alt="프로젝트 폴더 안의 날짜별 회차 폴더에 index.md와 details가 있습니다. details에는 아키텍처와 구성별 문서, 업무 흐름 문서가 있습니다.">
</p>

새 실행마다 `{프로젝트명}_code-handover/{프로젝트명}_YYYYMMDDHHmmss/`에 결과를 모읍니다. 해당 회차의 `index.md`를 열고 맡은 업무를 고르면 상세 문서로 이동합니다. 구조를 먼저 보려면 `details/architecture.md`, 처리 조건이나 실패 대응을 보려면 `details/flows/`를 엽니다. 회차 폴더를 통째로 공유하면 문서 링크도 함께 열립니다.

[업무 흐름 문서 예시](examples/java-order-cancellation.md) · [산출물 규격](plugins/code-handover/skills/code-handover/references/document-standard.md)

## 설치

프로젝트에서 스킬을 바로 설치하려면 아래 명령을 실행합니다. 세 스킬은 탐색 도구를 함께 쓰므로 같이 설치합니다. 문서 작성만 필요하면 `--skill code-handover`만 지정해도 됩니다.

```sh
npx skills add dakcoh/code-handover --skill code-handover --skill handover-review --skill handover-audit
```

### 시작 훅을 포함한 설치

플러그인 버전 **0.3.0** · [변경 이력](CHANGELOG.md)

```sh
git clone https://github.com/dakcoh/code-handover.git
cd code-handover
```

**Codex** · `codex plugin marketplace add .` 실행 후 앱의 **플러그인 → Code Handover**에서 설치합니다.

**Claude Code** · 같은 폴더에서 아래 명령을 실행합니다.

```sh
claude plugin marketplace add .
claude plugin install code-handover@code-handover
```

코드 탐색 도구에는 Python 3.9 이상이 필요합니다. 시작 훅을 사용하려면 Node.js가 필요합니다.

- [상세 설치와 스킬 호출 방법](docs/INSTALLATION.md)

## 첫 요청

> 이 프로젝트 전체를 인수인계 문서로 정리해줘. 첫 장에 주요 업무, 기술과 버전을 보여주고 결과는 `docs/` 아래에 저장해줘.

스킬을 바로 설치했다면 새 채팅에서 Codex의 `$code-handover` 또는 Claude Code의 `/code-handover`와 함께 요청을 입력합니다. 플러그인 설치 시에는 `$code-handover:code-handover` 또는 `/code-handover:code-handover`를 사용합니다. 상위 폴더를 지정하면 그 아래 프로젝트 폴더와 날짜별 회차 폴더를 만듭니다. 결과 폴더를 직접 지정하거나 채팅으로만 받을 수도 있습니다.

| 알고 싶은 것 | 이렇게 요청하세요 |
|---|---|
| 프로젝트 전체의 구조와 역할 | “웹, API, 배치가 각각 무엇을 맡는지 정리해줘.” |
| 특정 동작의 결과와 실패 조건 | “주문 취소 버튼에서 저장과 후속 이벤트까지 따라가줘.” |
| 브라우저와 서버 렌더링의 요청 경로 | “화면에서 호출한 API가 실행 위치에 따라 어디로 가는지 정리해줘.” |
| 기존 문서가 최신 코드와 맞는지 | `handover-review`에 “이 인수인계 문서를 현재 코드와 대조해줘.” |

## 보안

파이썬 도구는 표준 라이브러리만 쓰며 네트워크 요청이나 다른 프로그램 실행을 하지 않습니다. 읽는 곳은 지정한 소스 폴더, 쓰는 곳은 지정한 출력 폴더뿐이고 [테스트](tests/test_security.py)가 이를 매번 확인합니다. 자세한 내용은 [SECURITY.md](SECURITY.md)입니다.

## 지원 범위

| 수준 | 대상 | 제공하는 것 |
|---|---|---|
| 전용 추적 | Java Spring MVC·Servlet/JSP, MyBatis·JPA | 요청에서 처리기, 저장소와 이벤트 발행까지 연결하고 미사용 비공개 메서드 후보를 찾습니다. 처리기와 스케줄러는 클래스 이름이 아니라 매핑·`@Scheduled` 같은 어노테이션으로도 찾습니다. |
| 전용 추적 | Nuxt·Vue | 호출부에서 서버 처리기까지 브라우저와 서버 렌더링을 나눠 추적하고 Compose·Nginx 전달 경로 후보를 대조합니다. |
| 부분 지원 | React·Express·정적 HTML·JSP 폼 | 소스에 적힌 요청 경로와 라우트를 대조하고, 화면 진입점과 `onClick` 같은 이벤트 처리기, 폼 전송 경로를 목록으로 만듭니다. |
| 등록 목록 | Python(Flask·FastAPI·Django), NestJS, Go | `handover.py features`가 데코레이터·라우터 호출의 `METHOD /path` 등록을 줄 번호와 함께 나열해 문서에 빠진 기능을 찾습니다. 처리기 호출 연결은 소스를 직접 읽어 확인합니다. |
| 인코딩 | UTF-8, 한국어 레거시 CP949(EUC-KR) | CP949 소스는 한글이 확인될 때 읽고 어느 파일을 그렇게 읽었는지 알립니다. UTF-16과 서유럽 레거시 인코딩은 건너뛰고 사유를 보고합니다. |
| 공통 탐색 | Python·Go·.NET·Ruby·PHP·Rust 등 그 밖의 스택 | 빌드·잠금 파일에서 구성과 버전 단서를 찾고, 검색·발췌·근거 검증을 제공합니다. 호출 연결은 소스를 직접 읽어 확인합니다. |

전용 추적이 없는 스택도 같은 문서 형식과 근거 검증을 사용하지만, 요청과 처리기의 자동 연결 후보는 제공하지 않습니다.

실행 구성은 로컬 코드에서 확인합니다. 전체 인수인계는 메뉴·라우트와 주요 화면 동작을 문서에서 찾을 수 있는지 대조합니다. 동작과 버전에는 소스 경로·심볼이나 설정 근거를 붙이고, 실제 운영 환경에서 확인할 사항은 문서에 표시합니다.

## 검증 상태

- **단위 테스트**: `py -m unittest discover -s tests`로 실행합니다. Python 3.13과 3.14에서 통과했고, CI는 Ubuntu·Windows에서 3.9와 3.13으로 실행합니다.
- **문서 채점**: `python benchmarks/score_handover_docs.py --docs <결과 폴더> --root <소스>`가 어떤 실행의 결과든 모델 없이 채점합니다. 인용한 `경로:줄`이 실제로 있는지, 정답표의 필수 사실과 하면 안 되는 결론, 문서 검증 결과를 확인하므로 스킬을 쓴 실행과 쓰지 않은 실행을 같은 기준으로 비교할 수 있습니다(`benchmarks/ab_compare.py`가 두 폴더를 나란히 채점하며 절차는 [성능 비교](benchmarks/methodology.md)에 있습니다).
- **변이 시험**: `python benchmarks/drift_mutation.py --docs <결과 폴더> --root <소스>`가 인용된 구간마다 소스를 고쳐 보고 `check`가 그 구간을 인용한 설명만 정확히 찾는지(누락·오탐), 구간 밖 수정은 조용한지, 위쪽에 줄을 넣으면 `changed`가 아니라 `moved`로 나오는지 확인합니다.
- **도구 단독 측정**: 합성 주문 취소 소스에서 `python benchmarks/score_web_orders.py`가 필수 연결 8개를 찾고 잘못된 결론 4개를 내지 않는지 판정합니다. 측정 방법은 [성능 비교](benchmarks/methodology.md)에 있습니다.
- **문서 갱신 감지**: 820개 파일 규모의 공개 프로젝트에서 인수인계 문서가 인용한 줄 하나를 바꾸면 영향받은 설명을 찾았고(변이 68회, 누락·오탐 0), 인용 구간 밖의 변경은 표시하지 않았습니다. 파일 위쪽에 줄이 추가돼 위치만 밀린 경우는 `moved`로 알려 주고, 같은 줄이 여럿이면 `ambiguous`로 남깁니다.

### 스킬을 쓰면 무엇이 달라지나요?

Spring Boot와 Nuxt로 만든 실제 서비스를 같은 모델로 한 번씩 인수인계해 비교했습니다.

| 항목 | 스킬 사용 | 스킬 없음 |
|---|---:|---:|
| 소스 변경을 추적하는 설명 | **97개** | 0개 |
| 인용한 줄을 155회 고쳤을 때 낡은 설명 찾기 | **누락 0, 오탐 0** | 기능 없음 |
| 문서만 읽고 답할 수 있는 질문 (40점 만점) | 27.0점 | 24.0점 |
| └ 그중 핵심 계산 흐름 (8점 만점) | 4.0점 | **7.5점** |
| 무작위 문장 30개 중 정확한 문장 | 28개 | **30개** |
| 작성 시간 / 도구 호출 | 13.7분 / 142회 | **8.4분 / 86회** |

**처음 쓰는 문서의 정확도와 비용에서는 스킬이 앞서지 않았습니다.** 장점은 소스가 바뀐 뒤 고쳐야 할 설명을 찾아 주는 것입니다. 이 비교에서 드러난 약점은 고쳤지만 다시 측정하지는 않았습니다.

조건마다 1~2회 실행한 결과이므로 경향으로만 보세요. 영역별 점수, 이전 비교, 측정의 한계는 [스킬 유무 비교 결과](benchmarks/results.md)에 있습니다.

## 더 알아보기

- [코드 탐색 도구](plugins/code-handover/skills/code-handover/references/probe.md) · [문서 갱신과 검증](plugins/code-handover/skills/code-handover/references/workflow.md)
- [기여 안내](CONTRIBUTING.md) · [MIT 라이선스](LICENSE) · [아이콘 크레딧](docs/assets/LOBE-ICONS-LICENSE.txt)
