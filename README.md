<p align="center"><img src="docs/assets/logo.svg" width="88" alt="Code Handover 로고"></p>

<h1 align="center">Code Handover</h1>

<p align="center">
  <b>처음 보는 코드를 인수인계 문서로 정리하고,<br>코드가 바뀌면 다시 확인할 설명을 알려 줍니다.</b>
</p>

<p align="center">
  <a href="https://github.com/dakcoh/code-handover/actions/workflows/test.yml"><img src="https://github.com/dakcoh/code-handover/actions/workflows/test.yml/badge.svg" alt="tests"></a>
  <a href="https://github.com/dakcoh/code-handover/releases"><img src="https://img.shields.io/github/v/release/dakcoh/code-handover" alt="release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/dakcoh/code-handover" alt="license"></a>
</p>

<p align="center">Codex와 Claude Code에서 쓸 수 있습니다 · <a href="README.en.md">English</a></p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg">
  <img src="docs/assets/hero-light.svg" width="880" alt="OrderService.java의 취소 조건이 바뀌자, 그 줄을 인용한 인수인계 문서의 설명에 다시 확인이 필요하다고 표시된 모습">
</picture>

## 시작하기

**1. 설치합니다.** 인수인계할 프로젝트 폴더에서 실행합니다.

```sh
npx skills add dakcoh/code-handover --skill code-handover --skill handover-review --skill handover-audit
```

**2. 새 채팅에서 요청합니다.** Codex에서는 `/` 대신 `$`를 붙입니다.

```text
/code-handover 이 프로젝트 전체를 인수인계 문서로 정리해줘. 결과는 docs/ 아래에 저장해줘.
```

범위를 정하지 않으면 구성과 주요 업무를 먼저 보여 주고, 어디까지 정리할지 묻습니다. 코드를 읽는 도구에는 Python 3.9 이상이 필요합니다. 플러그인으로 설치하는 방법은 [설치 안내](docs/INSTALLATION.md)에 있습니다.

<details>
<summary><b>이렇게도 요청할 수 있습니다</b></summary>

| 알고 싶은 것 | 요청 예시 |
|---|---|
| 특정 동작의 결과와 실패 조건 | `/code-handover` 주문 취소 버튼에서 저장과 후속 이벤트까지 따라가줘. |
| 구성 요소의 역할 | `/code-handover` 웹, API, 배치가 각각 무엇을 맡는지 정리해줘. |
| 문서가 최신 코드와 맞는지 | `/handover-review` 이 인수인계 문서를 현재 코드와 대조해줘. |
| 인수인계에서 빠진 것 | `/handover-audit` 인수인계할 때 부족한 부분을 점검해줘. |

</details>

## 무엇을 만들어 주나요?

`index.md` 하나만 열면 됩니다. 맡은 업무를 고르면 상세 문서로 이어집니다.

```text
docs/shop_code-handover/shop_20261210090000/
├── index.md               먼저 열기 · 서비스 요약, 구성도, 읽을 순서
└── details/
    ├── architecture.md    실행 구성과 데이터 흐름
    ├── order-api.md       구성 요소의 역할과 담당 기능
    └── flows/
        └── cancel.md      업무 흐름 · 조건, 저장, 실패와 복구
```

### 예시: 쇼핑몰 인수인계

가상의 서비스입니다. 고객이 상품을 주문하고 취소합니다. 웹이 주문 API를 부르고 정산 배치가 밤마다 주문을 모읍니다.

```mermaid
flowchart LR
  customer([고객]) -->|주문과 취소| web[쇼핑몰 웹]
  web -->|요청| api[주문 API]
  api -->|저장| db[(주문 DB)]
  batch[정산 배치] -->|매일 조회| db
```

| 주요 업무 | 사용자가 얻는 결과 | 처음 열 문서 |
|---|---|---|
| 주문 취소 | 배송 전이면 바로 취소되고 환불이 시작됩니다 | `flows/cancel.md` |
| 매출 정산 | 전날 매출을 아침에 확인합니다 | `flows/settlement.md` |

**취소가 거절되는 경우** · 배송이 시작된 주문은 취소할 수 없습니다. 고객에게는 ‘이미 배송 중인 주문입니다’라고 보입니다. (`OrderService.java:37`)

## 코드가 바뀌면 알려 줍니다

문서의 설명마다 근거가 된 코드 줄을 기억해 둡니다. 그 줄이 바뀌면 다시 확인할 설명을 짚어 줍니다. GitHub Actions에 넣으면 PR마다 자동으로 검사합니다.

```yaml
- uses: dakcoh/code-handover@v0.4.0
  with:
    docs: docs/shop_code-handover/shop_20261210090000
```

전체 예시는 [handover-drift.yml](examples/handover-drift.yml)에 있습니다.

<details>
<summary><b>내 PC에서 검사하기와 판정 기준</b></summary>

```sh
python handover.py --output <문서 폴더> check --root <소스 폴더> --strict
```

| 상황 | 결과 |
|---|---|
| 인용한 줄의 내용이 바뀜 | 실패하고 다시 확인할 설명을 알려 줍니다 |
| 문서 폴더나 소스 폴더를 잘못 지정함 | 실패합니다. 아무것도 검사하지 못한 채 통과하지 않습니다 |
| 내용은 그대로이고 위치만 옮겨짐 | 통과하고 알림만 남깁니다 |
| 문서를 손으로 고침 | 기록된 근거로 계속 검사합니다 |
| 인용하지 않은 줄이 바뀜 | 알리지 않습니다 |
| 문서에 없는 새 라우트 | `--discover <소스 폴더>`를 붙이면 후보로 알려 줍니다 |

</details>

## 효과는 어느 정도인가요?

**0.4.0 사용 시험.** 공개 프로젝트 [Spring PetClinic Microservices](https://github.com/spring-petclinic/spring-petclinic-microservices)의 2026년 10월 코드로 인수인계 문서를 만들고, 두 달 뒤의 코드와 대조했습니다.

| 확인한 것 | 결과 |
|---|---|
| 문서 작성 | 문서 12개, 5분 29초 |
| 코드와 어긋난 설명 | 약 230개 중 2개 |
| 코드가 바뀐 뒤 다시 확인하라고 알린 설명 | 12개 |

예를 들어 ‘반려동물을 수정할 때 주소의 번호를 무시한다’는 설명을 짚었고, 실제로 그 오류가 고쳐져 있었습니다. 다만 문서가 인용하지 않은 줄이 바뀐 설명 하나는 알리지 못했습니다.

**스킬이 없을 때와 비교.** 0.3.0까지는 실제 서비스 하나를 같은 모델로 인수인계해 비교했습니다. 한 번씩 실행한 결과라 경향으로만 보세요.

| | 0.3.0 이전 | 0.3.0 | 스킬 없음 |
|---|:---:|:---:|:---:|
| 문서만 읽고 답할 수 있는 질문 (40점 만점) | **27.0** | 25.5 | 24.0 |
| 무작위로 뽑은 문장 30개 중 정확한 문장 | 28 | 26 | **30** |
| 작성 시간 | 13.7분 | 15.6분 | **8.4분** |

**처음 쓰는 문서는 스킬이 더 낫다고 말할 수 없습니다.** 장점은 코드가 바뀐 뒤에 나타납니다. 문서가 인용한 코드를 155번 고쳐 본 시험에서 틀려진 설명을 모두 찾았고, 잘못 짚은 것은 없었습니다. 영역별 점수와 이후 버전의 결과, 한계는 [비교 결과](benchmarks/results.md)에 있습니다.

## 어떤 기술을 지원하나요?

언어와 관계없이 문서를 만들 수 있고, 아래 기술은 도구가 코드를 더 깊이 따라갑니다.

| 기술 | 자동으로 찾아 주는 것 |
|---|---|
| Java (Spring, JSP, MyBatis, JPA) | 요청에서 처리 코드, DB, 이벤트까지의 연결 |
| Nuxt, Vue | 화면에서 서버까지의 요청 경로 |
| React, Express, 정적 HTML | 화면의 요청과 서버 라우트 |
| Flask, FastAPI, Django, NestJS, Go | 라우트 목록 |

한국어 레거시 인코딩(CP949, EUC-KR) 소스도 읽습니다.

## 안전한가요?

코드를 **읽기만** 하고 지정한 폴더에만 문서를 씁니다. 도구는 네트워크에 접속하거나 다른 프로그램을 실행하지 않으며, [테스트](tests/test_security.py)가 이를 매번 확인합니다. 자세한 내용은 [보안 정책](SECURITY.md)에 있습니다.

---

현재 버전 **0.4.0** · [변경 이력](CHANGELOG.md) · [기여 안내](CONTRIBUTING.md) · [MIT 라이선스](LICENSE)
