# US Stock Peer Valuation Dashboard

Gradio 기반 미국 주식 상대 가치평가, DCF 절대 가치평가, 애널리스트 낙관 편향 분석 및 시계열 주가 비교 대시보드.

## 핵심 기능

1. Relative Valuation (Multiples):
   - `yfinance` 스크리너(`yf.screen`) 기반 미국 상장 시총 `$10B` 이상 상위 750개 종목 검색 및 최대 6개 Watchlist 선택
   - 실시간 시가총액 기준 `US Market Cap Ranking` 산출 (S&P 500 미편입 대형주 포함)
   - `Ticker`, `Name`, `Sector`, `Price_last`, `Shares_outstanding`, `Market Cap`, `Rank` 스냅샷 테이블
   - `P/E (Fwd)`, `P/E`(TTM), `P/S Ratio`, `P/B Ratio`, `P/FCF Ratio` 멀티플 비교 테이블
   - 섹터별 그룹화 및 시가총액 크기 반영 Plotly Treemap 수익률 히트맵

2. Absolute Valuation (DCF & Gordon Implied ROE):
   - Watchlist 종목 선택 시 자동 재무 기본값 로드
   - WACC, 영구성장률(g), 5개년 FCF 프로젝션, 순차입금(Net Debt), 발행주식수 대화형 조절
   - 5개년 FCF 현가화 스케줄 및 주주가치 도출 Value Bridge 테이블
   - 현재 시장가 대비 DCF 내재가치 괴리율 및 과대/과소평가 배수 판정
   - Gordon Growth Model 교차 검증: 현재 P/B, 요구수익률(r), 영구성장률(g) 기반 Gordon Implied ROE(`g + P/B * (r - g)`) 산출 및 실제 기업 ROE 비교
   - 자본잠식 기업 방어 처리: 부채 초과로 자본총계 및 P/B가 음수인 경우 Implied ROE를 `N/A`로 처리

3. Analyst Optimism Bias:
   - 애널리스트 목표주가(Target Price) 시계열 산점도 및 실제 주가 시계열 라인 (평가 기간 미도래 최신 목표주가도 차트에 모두 표시)
   - `SPY` 10년 종가 기반 ZigZag 알고리즘 사후(ex-post) `Bull`/`Bear` 국면 음영 시각화 (임계값 기본 `8%`, 슬라이더 `5% ~ 20%` 조절 가능)
   - 비교 시점(`Same Day`, `1 Week`, `1 Month`, `3 Months`, `6 Months`) 실제 주가 대비 목표주가 괴리 기반 낙관/비관 판정
   - 주식 액면분할(Stock Split) 소급 보정 반영
   - `Bull`/`Bear` 국면별 조건부 확률 분할표(`Contingency Table`) 및 연도별 분해 테이블(`Yearly Optimism Bias Breakdown`)

4. Price Chart:
   - 조회 기간(`1 Month` ~ `10 Years`) 기준 시작점 1.0 정규화 수익률 시계열 차트
   - 기간 내 최고 수익 종목(`Best Stock`) 및 최저 수익 종목(`Worst Stock`) 산출
   - 개별 종목 vs 해당 종목을 제외한 피어 평균(`Peer Average`) 비교 서브플롯 그리드
   - 일자별 주가 Raw Data 테이블

5. Glossary:
   - 애널리스트 투자의견(5단계 등급) 및 밸류에이션 멀티플 개념 정의
   - `SPY` ZigZag 국면 라벨링, 조건부 확률 분할표, 연도별 분해 방법론
   - 2단계 DCF 내재가치 평가 산식 및 Gordon Implied ROE 유도 공식
   - 단일 `yfinance` 데이터 소스 및 Turso/SQLite 아키텍처 개발 로그

## 파일 구조 (File Structure)

```text
lab-pfo-stock/
├── app.py                             # Main Gradio application entrypoint (Monochrome theme)
├── requirements.txt                   # Production dependencies
├── Dockerfile                         # Cloud Run container definition
├── README.md                          # Project documentation
├── .env                               # Local environment variables (gitignored)
├── data/
│   ├── pipeline.py                    # yfinance ingestion + Turso/SQLite storage layer
│   └── stocks.db                      # Local SQLite fallback database (development only)
├── pages/
│   ├── 1_relative_valuation.py        # Tab 1: Relative valuation and treemap logic
│   ├── 2_absolute_valuation.py        # Tab 2: DCF valuation engine and schedules
│   ├── 3_analyst_optimism_bias.py     # Tab 3: Analyst target scatter, ZigZag regimes, yearly breakdown
│   ├── 4_price_chart.py               # Tab 4: Normalized price trends and peer average subplots
│   └── glossary.md                    # Tab 5: Methodology, definitions, and dev log
└── temp/                              # Reference documents and prototype resources
```

## 데이터 소스 및 저장소

- 단일 데이터 원천: `yfinance`
  - 시가총액 상위 750개 순위(`yf.EquityQuery` + `yf.screen`)
  - 실시간 가격, 시총, 재무/멀티플(`trailingPE`, `forwardPE`, `P/S`, `P/B`, `FCF`, `ROE`)
  - `SPY` 10년 종가(ZigZag `Bull`/`Bear` 국면 라벨링)
  - 7~10년 애널리스트 투자의견(`upgrades_downgrades`) 및 액면분할(`splits`)
- 영속 저장소: SQLite 통일 구조
  - 운영 환경: Turso 원격 libSQL/SQLite (`TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN` 설정 시 HTTP `/v2/pipeline` API로 연결)
  - 로컬 개발 fallback: `data/stocks.db` (`sqlite3`)
  - TTL 기반 캐시 관리(`meta_state` 테이블): 시총 순위·`SPY` 히스토리 24시간, 종목 펀더멘털 4시간

## 로컬 실행 방법

1. 가상환경 생성 및 활성화:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. 의존성 설치:
   ```bash
   pip install -r requirements.txt
   ```

3. 환경변수 설정 (Turso 사용 시 `.env` 작성, 미설정 시 로컬 `data/stocks.db` 자동 사용):
   ```env
   TURSO_DATABASE_URL=libsql://<db-name>.turso.io
   TURSO_AUTH_TOKEN=<token>
   ```

4. 앱 실행:
   ```bash
   python app.py
   ```
   브라우저에서 `http://localhost:7860` 접속.

## 배포 환경

Google Cloud Run(완전관리형 서버리스 컨테이너)의 Free Tier 리소스에서 구동되고 있다.

- 인프라 사양:
  - 리전: `us-central1`
  - 자원 할당: `1 vCPU`, `1GiB Memory`
  - 자동 확장 제어: `--min-instances 0`, `--max-instances 1`
- 배포 명령:
  ```bash
  gcloud run deploy lab-pfo-stock \
    --source . \
    --region us-central1 \
    --allow-unauthenticated \
    --memory 1Gi \
    --cpu 1 \
    --min-instances 0 \
    --max-instances 1 \
    --set-env-vars "TURSO_DATABASE_URL=$TURSO_DATABASE_URL,TURSO_AUTH_TOKEN=$TURSO_AUTH_TOKEN"
  ```
