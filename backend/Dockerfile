FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p uploads/avatars uploads/logos uploads/products uploads/expenses uploads/backups

EXPOSE 8000

CMD ["sh", "-c", "i=0; until alembic upgrade head; do i=$((i+1)); if [ \"$i\" -ge 10 ]; then exit 1; fi; echo 'Waiting for MySQL...'; sleep 3; done && python -m app.core.seed && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
