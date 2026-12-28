# 나만의 용돈 기입장

수입과 지출을 터미널에서 관리하는 콘솔 가계부입니다. Python 3.10 이상과 **표준 라이브러리만** 사용하므로 `pip install`이 필요 없습니다.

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
| `import` | CSV 일괄 등록 | `--from <csv>` (필수) |
| `export` | CSV 저장 | `--out <csv>` (필수), `--month` 또는 `--from`/`--to` 중 하나 이상 필수 |
| `recurring add` / `list` / `remove` / `generate` | 반복 내역 (보너스) | `--id` (remove), `--month` (generate) |
| `backup` | 백업 파일 생성 (보너스) | |

모든 명령에서 `--help`와 `--data-dir <폴더>`를 쓸 수 있습니다.

### 예시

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

```
python -m budget_app list --limit 3
python -m budget_app search --from 2024-01-01 --to 2024-01-31 --category food --q 점심
python -m budget_app update --id TX-000001 --amount 20000 --memo "저녁"
python -m budget_app delete --id TX-000001
python -m budget_app budget set --month 2024-01 --amount 500000
python -m budget_app summary --month 2024-01 --top 3
python -m budget_app category remove --name food --replace-with etc
python -m budget_app export --out export.csv --month 2024-01
python -m budget_app import --from import.csv
python -m budget_app recurring generate --month 2024-01
python -m budget_app backup
```

## 저장 파일

기본 위치는 실행한 폴더의 `./data`이고 `--data-dir`로 바꿀 수 있습니다. 형식은 **JSONL**(한 줄에 JSON 하나, UTF-8)이며, 파일이 없으면 자동으로 만듭니다.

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

대신 파일이 CSV보다 커지는 단점은 받아들였습니다. 개인 가계부 규모에서는 용량보다 정확성이 더 중요하다고 판단했습니다.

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
- **종료 코드**: 정상 `0`, 처리 오류 `1`, 명령 사용법 오류 `2`, 사용자 취소 `130`.
- **한계**: 여러 터미널에서 동시에 쓰는 상황은 지원하지 않습니다.

## import/export CSV 스키마

UTF-8, 헤더 포함.

| column | required | 설명 |
| --- | --- | --- |
| date | Y | YYYY-MM-DD |
| type | Y | income / expense |
| category | Y | 등록된 카테고리 |
| amount | Y | 양수 정수 |
| memo | N | 문자열 |
| tags | N | 쉼표(,) 구분 문자열 |

```csv
date,type,category,amount,memo,tags
2024-01-15,expense,food,15000,점심,"meal,work"
```

import는 잘못된 행을 건너뛰고 이유를 출력합니다. 중복 검사는 하지 않으므로 같은 파일을 두 번 가져오면 두 번 등록됩니다.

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

### 설계 설명

- **제너레이터**: `JsonlFile.iter_items`가 한 줄씩 `yield`하므로 파일이 커져도 전체를 메모리에 올리지 않습니다. 최신순 정렬에는 모든 거래의 순서가 필요하므로, `iter_latest`는 거래 본문 대신 (날짜, 번호, 줄 위치)만 모아 정렬하고 그 위치에서 한 건씩 다시 읽습니다. `--limit N`이면 이 위치 정보도 N개만 유지합니다.
- **데코레이터**: `@handle_errors`(예외 → 원인+힌트, 종료 코드), `@log_execution`(로그), `@measure_time`(시간). 기능 함수에 같은 `try/except`나 로그 코드를 반복하지 않아도 됩니다.
- **타입 힌트**: 예를 들어 `parse_amount(text: str) -> int`는 "문자열을 받아 검증된 정수를 준다"는 계약입니다. 이후 코드는 금액이 문자열일 가능성을 걱정하지 않아도 됩니다.
- **원자적 저장**: 같은 폴더의 임시 파일에 전부 쓴 뒤 `os.replace`로 교체합니다. 도중에 실패하면 임시 파일만 버려지고 원본은 남습니다.
