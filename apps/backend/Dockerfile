FROM python:3.14-slim
WORKDIR /app/apps/backend
COPY apps/backend/requirements.lock ./requirements.lock
RUN pip install --no-cache-dir -r requirements.lock
COPY apps/backend/ ./
CMD ["sh", "-c", "python -m alembic upgrade head && python -m uvicorn oracle_app.main:app --host 0.0.0.0 --port 8000"]
