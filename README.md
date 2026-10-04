# US Stock Peer Valuation Dashboard

Gradio 기반 미국 주식 상대 가치평가, DCF 절대 가치평가, 애널리스트 낙관 편향 분석 및 시계열 주가 비교 대시보드.

## 핵심 기능

1. Relative Valuation (Multiples):
   - S&P 500 내 검색 및 최대 6개 종목 Watchlist 선택
   - State Street Global Advisors(SSGA) 공식 SPY ETF holdings 데이터셋을 연동한 시가총액 가중치 기반 실시간 S&P 500 순위(Rank) 산출
   - Ticker, Name, Sector, Price_last, Shares_outstanding, Market Cap, Rank 스냅샷 테이블
   - P/E, P/S, P/B, P/FCF 멀티플 비교 테이블
   - 섹터별 그룹화 및 시가총액 크기 반영 Plotly Treemap 수익률 히트맵

2. Absolute Valuation (DCF & Gordon Implied ROE):
   - Watchlist 종목 선택 시 자동 재무 기본값 로드
   - WACC, 영구성장률(g), 5개년 FCF 프로젝션, 순차입금(Net Debt), 발행주식수 대화형 조절
   - 5개년 FCF 현가화 스케줄 및 주주가치 도출 Value Bridge 테이블
   - 현재 시장가 대비 DCF 내재가치 괴리율 및 과대/과소평가 배수 판정
   - Gordon Growth Model 교차 검증: 현재 P/B, 요구수익률(r), 영구성장률(g) 기반 Gordon Implied ROE(g + P/B * (r - g)) 산출 및 실제 기업 ROE와의 비교
   - 자본잠식 기업 방어 처리: 부채 초과로 자본총계 및 P/B가 음수인 경우 Gordon DDM 전제(B_0 > 0) 위배를 감지하여 Implied ROE를 N/A로 안전하게 방어 처리

3. Analyst Optimism Bias:
   - 애널리스트 목표주가(Target Price) 시계열 산점도 및 실제 주가 시계열 라인
   - NBER 경기침체기(USREC) 음영 시각화
   - 목표주가와 비교 시점(Same Day, 1 Week, 1 Month, 3 Months, 6 Months) 실제 주가 간 괴리율 기반 낙관/비관 판정
   - 주식 액면분할(Stock Split) 보정: 공표 시점 이후 발생한 누적 분할 배율을 소급 반영하여 수정주가(Adjusted Price) 기준 괴리율 왜곡 방지
   - 비침체기 및 침체기 상태별 조건부 확률 분할표 산출

4. Price Chart:
   - 조회 기간(1 Month ~ 10 Years) 기준 시작점 1.0 정규화 수익률 시계열 차트
   - 기간 내 최고 수익 종목(Best Stock) 및 최저 수익 종목(Worst Stock) 산출
   - 개별 종목 vs 해당 종목을 제외한 피어 평균(Peer Average) 비교 서브플롯 그리드
   - 일자별 주가 Raw Data 테이블

5. Glossary:
   - 애널리스트 투자의견(5단계 등급) 및 밸류에이션 멀티플(P/S, FWD P/E, P/FCF, P/B) 개념 정의
   - FRED USREC 경기침체 지표 연동 및 목표주가 낙관 편향 조건부 확률 산출 방법론
   - 2단계 DCF 내재가치 평가 산식 및 배당할인모형 기반 Gordon Implied ROE 유도 공식
   - DuckDB/Parquet 기반 아키텍처 및 데이터 공급자 선정 개발 로그

## 파일 구조 (File Structure)

```text
lab-pfo-stock/
├── app.py                             # Main Gradio application entrypoint
├── requirements.txt                   # Production dependencies
├── README.md                          # Project documentation and HF Space config
├── .env.example                       # Environment variables template (Optional)
├── data/                              # Data pipelines, cache, and database
│   ├── pipeline.py                    # Metadata initialization, yfinance fetch, DuckDB/Parquet storage
│   ├── snapshot_latest.parquet        # Cached latest valuation snapshot table
│   ├── sp500_tickers.parquet          # Cached S&P 500 metadata and ranking
│   ├── stock_cache.parquet            # Incremental fundamentals and price cache
│   ├── stocks.duckdb                  # DuckDB local analytical database
│   └── usrec.csv                      # Federal Reserve NBER recession indicator cache
├── pages/                             # Feature modules aligned with dashboard tabs
│   ├── 1_relative_valuation.py        # Tab 1: Relative valuation and treemap logic
│   ├── 2_absolute_valuation.py        # Tab 2: DCF valuation engine and schedules
│   ├── 3_analyst_optimism_bias.py     # Tab 3: Analyst target scatter and optimism matrix
│   ├── 4_price_chart.py               # Tab 4: Normalized price trends and peer average subplots
│   └── glossary.md                    # Tab 5: Methodology, definitions, and dev log
└── temp/                              # Reference documents and prototype resources
```

## 데이터 소스 및 파이프라인 최적화

- 데이터 캐싱: DuckDB (data/stocks.duckdb) 및 Zstandard 압축 Parquet 캐시
- 증분 업데이트 (Incremental Cache): 컨테이너 환경의 콜드 스타트 및 리로드 지연을 최소화하기 위해, 이미 수집된 유효 종목(TTL 4시간)은 네트워크 호출 없이 DuckDB 캐시에서 즉시 반환하고 신규/누락 종목만 증분 수집
- 공식 데이터 소스:
  - State Street Global Advisors(SSGA): 공식 SPY ETF 일별 포트폴리오를 통한 S&P 500 시가총액 가중치 랭킹
  - Wikipedia GICS: S&P 500 섹터 및 영문 사명 매핑
  - Yahoo Finance (yfinance): 실시간 가격, 펀더멘털 멀티플 및 7~10년 장기 애널리스트 투자의견
  - Federal Reserve Bank of St. Louis (FRED): NBER 공식 경기침체 지표 (USREC)


## 로컬 실행 방법

1. 가상환경 활성화:
   source .venv/bin/activate

2. 의존성 설치:
   pip install -r requirements.txt

3. 앱 실행:
   python app.py

## 배포 환경

Google Cloud Run(완전관리형 서버리스 컨테이너)의 Free Tier 리소스에서 구동되고 있다.

- **인프라 사양**:
  - 리전: `us-central1` (Cloud Run Always Free 월 200만 요청, vCPU 180,000초 무료 적용)
  - 자원 할당: 1 vCPU, 1GiB Memory
  - 자동 확장 제어: `--min-instances 0` (유휴 시 인스턴스 0개로 축소하여 비용 0원 유지), `--max-instances 1`
- **배포 방식**:
  - `Dockerfile`에 Python 3.11 및 DuckDB/Parquet 정적 캐시를 번들링하여 Cloud Build 기반 원클릭 빌드 및 배포
  ```bash
  gcloud run deploy lab-pfo-stock \
    --source . \
    --region us-central1 \
    --allow-unauthenticated \
    --memory 1Gi \
    --cpu 1 \
    --min-instances 0 \
    --max-instances 1
  ```
