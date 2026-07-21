FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt pyproject.toml alembic.ini ./
RUN pip install --upgrade pip && pip install -r requirements.txt
COPY backend ./backend
COPY data_pipeline ./data_pipeline
COPY ontology ./ontology
COPY alembic ./alembic
COPY scripts ./scripts
COPY data ./data
EXPOSE 8000
