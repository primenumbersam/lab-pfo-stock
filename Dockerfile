FROM python:3.11-slim

# 시스템 필수 유틸리티 설치 및 캐시 정리
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 파이썬 출력 버퍼링 비활성화
ENV PYTHONUNBUFFERED=1

# 의존성 설치
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 애플리케이션 코드 및 데이터(DuckDB/Parquet) 전체 복사
COPY . .

# Cloud Run 기본 포트 환경변수
ENV PORT=8080
EXPOSE 8080

CMD ["python", "app.py"]
