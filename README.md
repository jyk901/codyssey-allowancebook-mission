# 나만의 용돈 기입장

수입과 지출을 터미널에서 관리하는 콘솔 가계부입니다. Python 3.10 이상과 **표준 라이브러리만** 사용하므로 `pip install`이 필요 없습니다.

**주요 설명 바로가기**

- [명령별 실행 예시](#명령별-실행-예시) / [오류 출력과 종료 코드](#오류-출력과-종료-코드)
- [재실행해도 데이터가 남는지 검증한 결과](#영구-저장-검증-재실행-전후-비교)
- [JSONL과 CSV 비교](#저장-형식-선택-jsonl과-csv-비교) / [CSV 스키마와 검증 규칙](#importexport-csv-스키마와-검증-규칙)
- [두 클래스의 책임 경계](#클래스-책임-경계-transactionrepository와-budgetservice) / [요청-처리-저장 흐름](#요청-처리-저장-흐름)
- [10만 건 성능 측정](#성능-측정-거래-10만-건)

## 실행 방법

이 README가 있는 폴더에서 실행합니다.

```
python -m budget_app <command> [options]
python -m budget_app --help
python -m budget_app budget set --help
```

테스트:

```
python -m unittest
```

## 명령

| 명령 | 설명 | 옵션 |
| --- | --- | --- |
| `add` | 거래 추가 (대화형) | |
| `list` | 최신순 목록 | `--limit N` (기본 20) |
| `search` | 조건 검색, 최신순 | `--from` `--to` `--category` `--type` `--q` `--tag` |
| `summary` | 월별 요약 | `--month YYYY-MM` (필수), `--top N` (기본 5) |
| `update` | 거래 수정 (**옵션 방식으로 고정**) | `--id` (필수), `--date` `--type` `--category` `--amount` `--memo` `--tags` |
| `delete` | 거래 삭제 | `--id` (필수) |
| `budget set` / `budget list` | 예산 저장 / 조회 | `--month`, `--amount` |
| `category add` / `list` / `remove` | 카테고리 관리 | `--name` (생략 시 대화형), `--replace-with` (remove) |
| `import` | CSV 일괄 등록 | `--from <csv>` (필수), `--strict` (잘못된 행이 있으면 전체 취소) |
| `export` | CSV 저장 | `--out <csv>` (필수), `--month` 또는 `--from`/`--to` 중 하나 이상 필수 |
| `recurring add` / `list` / `remove` / `generate` | 반복 내역 (보너스) | `--id` (remove), `--month` (generate) |
| `backup` | 백업 파일 생성 (보너스) | |

모든 명령에서 `--help`와 `--data-dir <폴더>`를 쓸 수 있습니다.

### 명령별 실행 예시

아래는 실제 실행 결과입니다. 파일 경로는 짧게 바꿔 적었습니다.

**거래 추가 (add, 대화형)**

```
$ python -m budget_app add
날짜(YYYY-MM-DD): 2024-01-15
타입(income/expense): expense
(등록된 카테고리: food, transport, rent, salary, etc)
카테고리: food
금액(양수): 15000
메모(선택): 점심
태그(쉼표로 구분, 없으면 엔터): meal
[저장 완료] id=TX-000001
```

이어지는 예시는 CSV로 거래 4건을 가져온 새 데이터 폴더에서 차례로 실행한 것입니다.

**가져오기, 목록, 검색 (import, list, search)**

```
$ python -m budget_app import --from import.csv
[완료] imported=4, skipped=0

$ python -m budget_app list --limit 2
ID        | 날짜       | 타입    | 카테고리     |          금액 | 메모                     | 태그
----------+------------+---------+--------------+---------------+--------------------------+-----------------
TX-000004 | 2024-01-22 | expense | transport    |        20,000 | 버스                     |
TX-000003 | 2024-01-20 | expense | rent         |       150,000 | 월세                     |

$ python -m budget_app search --type expense --q 점심
ID        | 날짜       | 타입    | 카테고리     |          금액 | 메모                     | 태그
----------+------------+---------+--------------+---------------+--------------------------+-----------------
TX-000002 | 2024-01-15 | expense | food         |        45,000 | 점심                     | meal,work
```

**예산 저장 → 조회 → 월 요약 (budget, summary)**

`budget set`으로 저장한 월 예산을 `summary`가 같은 월의 총 지출과 비교해 사용률과 초과 여부를 보여 줍니다. `budget list`는 저장된 예산 금액만 보여 줍니다.

```
$ python -m budget_app budget set --month 2024-01 --amount 500000
[저장 완료] 2024-01 예산 500,000원

$ python -m budget_app budget list --month 2024-01
2024-01 | 500,000원

$ python -m budget_app summary --month 2024-01 --top 3
[2024-01 요약]
총 수입: 3,000,000원
총 지출: 215,000원
잔액: 2,785,000원
예산: 500,000원 (사용률 43.0%)

지출 TOP 3
1) rent 150,000원
2) food 45,000원
3) transport 20,000원
```

예산을 200,000원으로 낮추면 같은 달 요약에 경고가 나옵니다.

```
$ python -m budget_app budget set --month 2024-01 --amount 200000
$ python -m budget_app summary --month 2024-01 --top 3
...
예산: 200,000원 (사용률 107.5%)
[경고] 예산을 15,000원 초과했습니다!
```

**사용 중인 카테고리 삭제와 대체 (category)**

```
$ python -m budget_app category remove --name food
[오류] 거래 또는 반복 내역에서 사용 중인 카테고리입니다: food
[힌트] 대체 카테고리를 지정하세요: category remove --name food --replace-with <카테고리>

$ python -m budget_app category remove --name food --replace-with etc
[삭제 완료] category=food

$ python -m budget_app search --category etc
ID        | 날짜       | 타입    | 카테고리     |          금액 | 메모                     | 태그
----------+------------+---------+--------------+---------------+--------------------------+-----------------
TX-000002 | 2024-01-15 | expense | etc          |        45,000 | 점심                     | meal,work
```

food를 쓰던 거래가 etc로 옮겨진 뒤 food가 삭제되었습니다.

**수정, 삭제, 내보내기 (update, delete, export)**

```
$ python -m budget_app update --id TX-000002 --amount 50000
[수정 완료] id=TX-000002
ID        | 날짜       | 타입    | 카테고리     |          금액 | 메모                     | 태그
----------+------------+---------+--------------+---------------+--------------------------+-----------------
TX-000002 | 2024-01-15 | expense | etc          |        50,000 | 점심                     | meal,work

$ python -m budget_app delete --id TX-000004
[삭제 완료] id=TX-000004

$ python -m budget_app export --out export.csv --month 2024-01
[완료] export.csv (3 records)
```

**반복 내역, 백업 (보너스)**

```
python -m budget_app recurring add
python -m budget_app recurring generate --month 2024-01
python -m budget_app backup
```

### 오류 출력과 종료 코드

오류는 스택트레이스 대신 원인과 해결 힌트로 출력합니다.

```
$ python -m budget_app delete --id TX-999999
[오류] 없는 데이터입니다: id=TX-999999
[힌트] list 또는 search 명령으로 id를 확인하세요.

$ python -m budget_app summary --month 2024-13
[오류] 명령을 이해할 수 없습니다: argument --month: 월 형식이 올바르지 않습니다 (YYYY-MM). 예: 2024-01
[힌트] python -m budget_app summary --help 로 사용법을 확인하세요.

$ python -m budget_app export --out x.csv
[오류] 내보낼 기간이 없습니다.
[힌트] --month YYYY-MM 또는 --from YYYY-MM-DD --to YYYY-MM-DD를 지정하세요.
```

| 종료 코드 | 의미 | 예 |
| --- | --- | --- |
| `0` | 정상 종료 | 저장 완료, 조회 결과가 "데이터 없음"인 경우 포함 |
| `1` | 처리 중 오류 | 없는 id, 사용 중인 카테고리 삭제, 손상된 파일 |
| `2` | 명령 사용법 오류 | 필수 옵션 누락, 잘못된 월 형식이나 금액 |
| `130` | 사용자 취소 | Ctrl+C |

## 저장 파일

기본 위치는 실행한 폴더의 `./data`이고 `--data-dir`로 바꿀 수 있습니다. 형식은 **JSONL**(한 줄에 JSON 하나, UTF-8)이며, 파일이 없으면 자동으로 만듭니다. 프로그램을 종료하고 다시 실행해도 데이터가 그대로 남는 것을 [재실행 전후 비교](#영구-저장-검증-재실행-전후-비교)로 확인했습니다.

| 파일 | 내용 | 한 줄 예시 |
| --- | --- | --- |
| `transactions.jsonl` | 거래 | `{"id": "TX-000001", "type": "expense", "date": "2024-01-15", "amount": 15000, "category": "food", "memo": "점심", "tags": ["meal"], "source": ""}` |
| `categories.jsonl` | 카테고리 | `{"name": "food"}` |
| `budgets.jsonl` | 월 예산 | `{"month": "2024-01", "amount": 500000}` |
| `recurring.jsonl` | 반복 내역 | `{"id": "RC-000001", "type": "expense", "day": 25, ...}` |
| `sequences.jsonl` | 마지막 id 번호 | `{"name": "TX", "last": 1}` |
| `app.log` | 실행 로그 (거래 내용은 기록하지 않음) | |
| `backups/` | `backup_YYYYMMDD_HHMMSS_ffffff.zip` | |

`data/`는 개인 정보이므로 `.gitignore`로 제외했습니다. 백업을 복구하려면 zip 안의 파일을 데이터 폴더에 덮어쓰면 됩니다.

### 영구 저장 검증: 재실행 전후 비교

이 프로그램은 명령을 한 번 실행할 때마다 프로세스가 완전히 종료됩니다. 따라서 다음 명령이 보여 주는 데이터는 메모리가 아니라 파일에서 다시 읽은 것입니다. 아래는 같은 `--data-dir`로 실제 실행한 결과입니다.

**1) 데이터 저장** (거래 2건은 `add`로 대화형 입력, 각각 실행 후 종료)

```
$ python -m budget_app add --data-dir ./demo-data
[저장 완료] id=TX-000001
$ python -m budget_app add --data-dir ./demo-data
[저장 완료] id=TX-000002
$ python -m budget_app budget set --month 2024-01 --amount 500000 --data-dir ./demo-data
[저장 완료] 2024-01 예산 500,000원
```

**2) 첫 번째 조회 (재실행 전)**

```
$ python -m budget_app list --data-dir ./demo-data
TX-000001 | 2024-01-15 | expense | food         |        15,000 | 점심                     | meal
TX-000002 | 2024-01-14 | income  | salary       |     3,000,000 | 월급                     |

$ python -m budget_app summary --month 2024-01 --data-dir ./demo-data
총 수입: 3,000,000원
총 지출: 15,000원
잔액: 2,985,000원
예산: 500,000원 (사용률 3.0%)
```

**3) 프로그램 종료 후 같은 폴더로 다시 조회 (재실행 후)**

```
$ python -m budget_app list --data-dir ./demo-data
TX-000001 | 2024-01-15 | expense | food         |        15,000 | 점심                     | meal
TX-000002 | 2024-01-14 | income  | salary       |     3,000,000 | 월급                     |

$ python -m budget_app summary --month 2024-01 --data-dir ./demo-data
총 수입: 3,000,000원
총 지출: 15,000원
잔액: 2,985,000원
예산: 500,000원 (사용률 3.0%)
```

(폴더 경로는 짧게 바꿔 적었고, 표 제목 줄과 지출 TOP 부분은 줄였습니다.)

| 확인 항목 | 재실행 전 | 재실행 후 | 결과 |
| --- | --- | --- | --- |
| 거래 (`transactions.jsonl`) | 2건, TX-000001 / TX-000002 | 2건, TX-000001 / TX-000002 | 동일 |
| 예산 (`budgets.jsonl`) | 500,000원 | 500,000원 | 동일 |
| 카테고리 (`categories.jsonl`) | 5개 | 5개 | 동일 |

`list`, `summary`, `category list`의 전체 출력을 `diff`로 비교해 차이가 없었고, JSONL 파일의 SHA-256 해시도 같았습니다. 같은 검증을 `tests/test_app.py`의 `test_data_survives_restart`가 매번 별도 프로세스를 띄워 자동으로 확인합니다.

### 저장 형식 선택: JSONL과 CSV 비교

**저장은 JSONL, 교환은 CSV**로 나누었습니다. 저장 파일은 프로그램이 정확하게 다시 읽는 것이 중요하고, 교환 파일은 사람이 엑셀 같은 다른 프로그램에서 여는 것이 중요하기 때문입니다.

| 기준 | JSONL | CSV | 저장에 유리 | 교환에 유리 |
| --- | --- | --- | --- | --- |
| 자료형 | 숫자, 문자열, 목록이 구분됨 | 모든 값이 문자열이라 읽을 때 변환 필요 | JSONL | - |
| 태그(여러 값) | `["meal", "work"]` 목록 그대로 저장 | `"meal,work"`처럼 합치고 다시 나눠야 함 | JSONL | - |
| 필드 추가 | 줄마다 필드 이름이 있어, 기본값이 있는 필드는 옛 데이터에 없어도 읽힘 | 헤더와 모든 행의 열을 함께 맞춰야 함 | JSONL | - |
| 메모 속 줄바꿈 | `\n`으로 바뀌어 항상 한 줄이 거래 1건 | 따옴표 안에서 여러 줄이 될 수 있음 | JSONL | - |
| 스트리밍 | 한 줄씩 읽고, 줄 위치로 바로 이동 가능 | 한 행씩 읽을 수 있으나 줄과 행이 다를 수 있음 | JSONL | - |
| 파일 크기 | 필드 이름이 반복되어 큼 | 헤더가 한 번뿐이라 작음 | CSV | CSV |
| 엑셀/스프레드시트 | 바로 열기 어려움 | 표로 열어 편집 가능 | - | CSV |

**저장에 JSONL을 고른 이유**

1. 금액은 정수, 태그는 목록으로 자료형이 유지되어 저장하고 읽는 과정에서 값이 달라질 위험이 적습니다.
2. "한 줄 = 거래 1건"이 보장되어 제너레이터로 한 줄씩 읽기 쉽습니다. 최신순 조회(`iter_latest`)도 줄 위치를 이용합니다.
3. 파일이 손상되면 몇 번째 줄이 문제인지 정확히 알려 줄 수 있습니다.

대신 파일이 CSV보다 커지는 단점은 받아들였습니다. 같은 거래 10만 건을 저장하면 JSONL은 15.4MB, CSV는 4.9MB로 약 3배입니다. 다만 한 건에 약 150바이트이므로, 개인 가계부 규모에서는 용량보다 정확성이 더 중요하다고 판단했습니다.

**교환에 CSV를 고른 이유**

1. 엑셀, 구글 시트 등 대부분의 표 프로그램에서 열고 편집할 수 있습니다.
2. 거래는 날짜, 금액 같은 열로 이루어진 표라서 CSV로 옮기기 쉽습니다.

CSV에는 자료형이 없으므로 `import`할 때 날짜, 타입, 금액, 카테고리를 다시 검증한 뒤 JSONL로 저장합니다. 내부 관리용 값인 `id`와 `source`는 내보내지 않으며, 가져온 거래에는 새 `id`를 붙입니다.

## 동작 정책

- **카테고리 초기화**: 카테고리 파일이 비어 있으면 `food, transport, rent, salary, etc`를 자동 생성합니다.
- **사용 중인 카테고리 삭제**: 막습니다. `--replace-with`로 대체 카테고리를 주면 내역을 옮긴 뒤 삭제합니다.
- **id**: 삭제한 거래의 id는 다시 쓰지 않습니다.
- **반복 내역**: 같은 달에 `generate`를 여러 번 실행해도 중복되지 않습니다. 단, 생성된 거래를 삭제한 뒤 다시 실행하면 새로 생성됩니다. 31일 반복인데 그 달에 31일이 없으면 말일로 만듭니다.
- **손상된 파일**: 몇 번째 줄이 문제인지 알리고 멈춥니다. 원본은 건드리지 않습니다.
- **원자적 저장이 보장하는 것**: 임시 파일에 모두 쓴 뒤 `os.replace`로 한 번에 교체하므로, 저장 도중 오류가 나도 쓰다 만 파일이 남지 않고 이전 내용이 유지됩니다.
- **동시성 한계**: 파일 잠금은 없습니다. 두 터미널에서 동시에 저장하면 파일이 깨지지는 않지만, 나중에 교체한 쪽만 남아 먼저 저장한 변경이 사라질 수 있습니다. 혼자 쓰는 가계부를 전제로 한 선택이며, 여러 명이 쓰려면 잠금 파일이나 데이터베이스가 필요합니다.

## import/export CSV 스키마와 검증 규칙

공통: UTF-8, 헤더 포함. Excel이 붙이는 BOM도 읽을 수 있습니다.

| column | required | 설명 | import 검증 규칙 | 올바른 예 | 거부되는 예 |
| --- | --- | --- | --- | --- | --- |
| date | Y | YYYY-MM-DD | 실제로 있는 날짜 | `2024-01-15` | `2024-02-30`, `2024-1-5` |
| type | Y | income / expense | 둘 중 하나 (대소문자 무관) | `expense` | `지출` |
| category | Y | 등록된 카테고리 | `category list`에 있는 이름 | `food` | 등록하지 않은 이름 |
| amount | Y | 양수 정수 | 1 이상 (천 단위 쉼표 허용) | `15000` | `0`, `-1`, `1.5` |
| memo | N | 문자열 | 앞뒤 공백 제거 | `점심` | 없음 |
| tags | N | 쉼표(,) 구분 문자열 | 공백과 중복 제거 | `"meal,work"` | 없음 |

```csv
date,type,category,amount,memo,tags
2024-01-15,expense,food,15000,점심,"meal,work"
```

export는 저장할 때 이미 검증된 거래를 같은 컬럼 순서로 씁니다. 따라서 내보낸 파일은 카테고리만 등록되어 있으면 그대로 다시 가져올 수 있습니다.

### 잘못된 행 처리: 부분 성공과 전체 취소

| 방식 | 명령 | 잘못된 행이 있을 때 |
| --- | --- | --- |
| 부분 성공 (기본) | `import --from bad.csv` | 올바른 행만 저장하고 건너뛴 이유를 출력. 종료 코드 0 |
| 전체 취소 | `import --from bad.csv --strict` | 한 건도 저장하지 않고 첫 문제를 출력. 종료 코드 1 |

```
$ python -m budget_app import --from bad.csv
[완료] imported=1, skipped=2
  - 3번째 줄: 날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).
  - 4번째 줄: 등록되지 않은 카테고리입니다: cafe

$ python -m budget_app import --from bad.csv --strict
[오류] 3번째 줄 때문에 전체를 취소했습니다: 날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).
[힌트] CSV를 고친 뒤 다시 실행하거나 --strict 없이 실행하세요.
```

헤더에 필수 컬럼이 없거나 UTF-8이 아니면 어느 방식이든 전체를 취소합니다. 중복 검사는 하지 않으므로 같은 파일을 두 번 가져오면 두 번 등록됩니다.

## 구조

| 모듈 | 책임 |
| --- | --- |
| `models.py` | 데이터 구조(dataclass)와 값 검증 |
| `repository.py` | 파일 입출력, 스트리밍 읽기, 원자적 쓰기 |
| `csv_io.py` | CSV 형식 변환 |
| `service.py` | 업무 규칙 (요약, 카테고리 삭제 정책, 반복 생성 등) |
| `formatter.py` | 표 정렬과 요약 문구 |
| `cli.py` | 명령 해석, 대화형 입력, 출력 |
| `decorators.py` | 예외 처리, 실행 로그, 시간 측정 |
| `errors.py` | 원인과 힌트를 담는 예외 |

보조 모듈의 경계: `formatter.py`는 문자열을 만들기만 하고 출력은 `cli.py`가 합니다. `csv_io.py`는 컬럼과 인코딩만 다루고, 행의 값이 올바른지는 `service.py`가 판단합니다. `decorators.py`는 가계부 기능을 전혀 모릅니다.

### 요청-처리-저장 흐름

```
사용자: python -m budget_app add
   |
   v
[cli.py]  명령 해석, input()으로 값 받기  <---- [decorators.py] 예외 처리, 로그
   |  Transaction (models.py가 값 검증)
   v
[service.py]  업무 규칙 확인: 등록된 카테고리인가?  ----> [csv_io.py] import/export일 때만
   |  통과한 거래만 전달
   v
[repository.py]  id 발급 -> 임시 파일에 쓰기 -> os.replace로 교체
   |
   v
data/transactions.jsonl

결과: repository -> service -> cli -> (목록/요약이면 formatter.py로 정렬) -> 화면
```

### 클래스 책임 경계: TransactionRepository와 BudgetService

나누는 기준은 **"무엇이 바뀔 때 이 클래스를 고치는가"** 입니다. 저장 방식이 바뀌면 `TransactionRepository`를, 가계부 규칙이 바뀌면 `BudgetService`를 고칩니다.

| 비교 | `TransactionRepository` (저장소) | `BudgetService` (서비스) |
| --- | --- | --- |
| 답하는 질문 | 거래를 파일에 **어떻게** 읽고 쓰는가? | 가계부로서 **무엇을** 허용하고 계산하는가? |
| 맡은 일 | 한 줄씩 읽기, 최신순 조회, id 발급, 임시 파일로 안전하게 교체 | 등록된 카테고리인지 확인, 월별 합계, 사용 중인 카테고리 삭제 막기, 반복 내역 중복 방지 |
| 다루는 범위 | 거래 파일 (id 번호는 `SequenceStore`에 맡김) | 거래, 카테고리, 예산, 반복 내역을 조합 |
| 모르는 것 | 카테고리 등록 여부, 예산, 화면 | JSONL 형식, 줄 위치, 임시 파일, 화면 |
| 바꾸는 이유 | 저장 형식을 JSONL에서 다른 것으로 바꿀 때 | 업무 규칙을 바꿀 때 |

예를 들어 거래를 추가하면 `BudgetService.add`가 카테고리가 등록되어 있는지 **판단**하고, 통과한 거래만 `TransactionRepository.append_many`에 넘깁니다. 저장소는 규칙을 다시 묻지 않고 id를 붙여 **저장**만 합니다. 카테고리 확인에는 다른 파일(`categories.jsonl`)이 필요하므로, 거래 파일만 맡은 저장소가 아니라 여러 저장소를 아는 서비스에 두었습니다.

두 클래스가 주고받는 `Transaction`은 거래 1건의 값과 형식(날짜, 양수 금액 등)만 책임집니다. 의존 방향은 `cli → service → repository → models` 한쪽이며, 모델은 다른 계층을 알지 못합니다.

### 설계 설명

**제너레이터 (스트리밍)**

`JsonlFile.iter_items`가 한 줄씩 `yield`하므로 파일이 커져도 전체를 메모리에 올리지 않습니다. 최신순 정렬에는 모든 거래의 순서가 필요하므로, `iter_latest`는 거래 본문 대신 (날짜, 번호, 줄 위치)만 모아 정렬하고 그 위치에서 한 건씩 다시 읽습니다.

- `list --limit N`: 위치 정보를 N개만 유지하므로 메모리가 파일 크기와 거의 무관합니다.
- `search`: 조건에 맞은 건수만큼 위치 정보를 모으므로 **메모리가 결과 건수에 비례해 늘어납니다.** 10만 건이 모두 일치하면 약 19MB였습니다. 이보다 훨씬 큰 데이터라면 외부 정렬이나 데이터베이스 색인이 필요합니다.

**데코레이터 (공통 관심사 분리)**

| 데코레이터 | 하는 일 | 실제 적용 위치 |
| --- | --- | --- |
| `@handle_errors` | 예외를 원인+힌트와 종료 코드로 변환 | `cli.py`의 `def run(args) -> int` |
| `@log_execution` | 시작/완료/실패를 `app.log`에 기록 | `cli.py`의 `def dispatch(args) -> None` |
| `@measure_time` | 실행 시간을 `app.log`에 기록 | `service.py`의 `summary`, `import_csv`, `export_csv` |

모든 명령이 `run → dispatch`를 거치므로, 명령 함수마다 같은 `try/except`나 로그 코드를 반복하지 않아도 됩니다.

**타입 힌트 (입출력 계약)**

- 함수: `parse_amount(text: str) -> int`는 "문자열을 받아 검증된 정수를 준다"는 계약입니다. 이후 코드는 금액이 문자열일 가능성을 걱정하지 않아도 됩니다.
- 데이터 구조: `Transaction` dataclass는 거래 1건이 어떤 값으로 이루어지는지 보여 줍니다.

```python
@dataclass(frozen=True)
class Transaction:
    id: str
    type: str
    date: str
    amount: int
    category: str
    memo: str = ""                # 기본값이 있으므로 선택 항목
    tags: tuple[str, ...] = ()    # 문자열 여러 개
    source: str = ""
```

- 복합 타입: `iter_latest(...) -> Iterator[Transaction]`은 "목록 전체가 아니라 거래를 하나씩 준다"는 뜻이고, `MonthlySummary`의 `budget: int | None`은 "예산이 없을 수 있으니 확인하고 쓰라"는 뜻입니다.

타입 힌트는 실행 중에 값을 검사하지 않습니다. 그래서 실제 값은 `__post_init__`에서 따로 검증합니다.

### 성능 측정: 거래 10만 건

`python tools/benchmark.py`로 측정했습니다(Python 3.13, Windows 11). 시간은 PC에 따라 달라집니다.

| 작업 | 시간 | 최대 메모리 |
| --- | --- | --- |
| 비교용: 전부 메모리에 올려 정렬한 뒤 20건 | 0.99초 | 61.06MB |
| `list --limit 20` (스트리밍) | 0.83초 | 0.02MB |
| `summary` (한 번 읽으며 누적) | 0.77초 | 0.01MB |
| `search` (10만 건 모두 일치) | 2.30초 | 18.57MB |
| JSONL 읽기 + 해석 + 값 검증 | 0.74초 | 0.01MB |
| CSV 읽기 (값 검증 없음) | 0.23초 | 0.07MB |

- **개선 효과**: 스트리밍으로 `list`의 메모리가 61MB에서 0.02MB로 줄었습니다. 시간은 0.99초에서 0.83초로 조금만 줄었습니다. 스트리밍의 이점은 속도보다 메모리입니다.
- **병목**: `list` 0.83초 중 0.74초가 JSONL 한 줄씩 해석하고 검증하는 시간입니다. 정렬은 병목이 아닙니다. `search`는 결과를 다시 읽으므로 이 비용이 한 번 더 듭니다.
- **저장 비용**: 추가, 수정, 삭제는 안전을 위해 파일 전체를 다시 쓰므로 거래가 많아질수록 느려집니다.
- CSV 읽기에는 값 검증이 빠져 있어 JSONL과 속도를 그대로 비교할 수는 없습니다.
