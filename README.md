# Oracle DB to LLM Knowledge Injection

Oracle 데이터베이스 스키마를 추출하여 로컬 LLM(GPT-OSS-20B via Ollama)에 지식으로 주입하는 파이프라인입니다.

## 구성

| 파일 | 설명 |
|------|------|
| `oracle_to_gpt_trainer.py` | Oracle 스키마 전체(테이블/컬럼/PK/FK/인덱스) 추출 후 LLM에 학습 |
| `enhanced_oracle_trainer.py` | 스키마 + 비즈니스 코멘트 CSV 병합 후 강화 학습 |
| `rentcar_api_trainer.py` | REST API 문서를 구조화된 지식으로 변환하여 LLM에 학습 |
| `final_enhanced_assistant.py` | 학습된 지식 기반 대화형 AI 어시스턴트 (`/TABLE`, `/SQL` 명령어 지원) |

## 파이프라인 흐름

```
Oracle DB
    ↓  (oracledb 드라이버)
스키마 추출 (테이블, 컬럼, PK, FK, 인덱스)
    ↓
코멘트 CSV 병합 (선택사항)
    ↓
Ollama (gpt-oss:20b)에 지식 주입
    ↓
대화형 AI 어시스턴트
```

## 기술 스택

- **LLM 런타임**: Ollama (gpt-oss:20b)
- **DB 드라이버**: python-oracledb
- **데이터 처리**: pandas
- **인터페이스**: CLI

## 설치

```bash
pip install python-oracledb pandas ollama python-dotenv
```

Ollama가 설치되어 있어야 하며, `gpt-oss:20b` 모델이 로컬에 다운로드되어 있어야 합니다.

```bash
ollama pull gpt-oss:20b
```

## 환경 변수 설정

```bash
cp .env.example .env
```

```env
DB_HOST=your-oracle-host
DB_PORT=1521
DB_SERVICE_NAME=ORCL
DB_USERNAME=your-db-username
DB_PASSWORD=your-db-password

# enhanced_oracle_trainer, final_enhanced_assistant 사용 시
COMMENTS_CSV_DIR=./data
```

## 실행

### 1단계: 기본 스키마 학습

```bash
python oracle_to_gpt_trainer.py
```

Oracle 스키마 전체를 추출하고 LLM에 섹션별로 주입합니다. 결과는 JSON/TXT 파일로 저장됩니다.

### 2단계: 코멘트 병합 강화 학습

```bash
python enhanced_oracle_trainer.py
```

`COMMENTS_CSV_DIR`에 `Comments_<섹션명>.csv` 형태의 파일을 배치한 후 실행합니다.  
CSV 포맷: `TABLE_NAME, TABLE_COMMENT, COLUMN_NAME, COLUMN_COMMENT`

### 3단계: API 문서 학습

```bash
python rentcar_api_trainer.py
```

REST API 엔드포인트, 파라미터, 보안, 워크플로우 등을 LLM에 주입합니다.

### 4단계: 대화형 어시스턴트 실행

```bash
python final_enhanced_assistant.py
```

**지원 명령어:**

| 명령어 | 설명 |
|--------|------|
| `/TABLE <테이블명>` | 실시간 Oracle 스키마 + 코멘트 조회 |
| `/SQL <SELECT 쿼리>` | SELECT 전용 안전 쿼리 실행 |
| 자연어 | LLM과 DB 전문 지식 기반 대화 |

## 코멘트 CSV 형식

`enhanced_oracle_trainer`와 `final_enhanced_assistant`는 테이블/컬럼 비즈니스 설명이 담긴 CSV를 활용합니다.

```
TABLE_NAME,TABLE_COMMENT,COLUMN_NAME,COLUMN_COMMENT
ORDERS,주문 테이블,ORDER_ID,주문 고유 식별자
ORDERS,주문 테이블,STATUS,주문 상태 코드
```

## 보안 참고

- Oracle 접속 정보는 반드시 환경변수로 관리하세요 (`.env` 파일, 절대 커밋 금지).
- `final_enhanced_assistant`의 `/SQL` 명령어는 `SELECT`만 허용합니다.
- 스키마 추출 결과 파일(JSON/TXT)에 비즈니스 데이터가 포함될 수 있으므로 외부 공개에 주의하세요.
