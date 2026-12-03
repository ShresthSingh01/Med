FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install CPU-only PyTorch first to keep the image compact and avoid CUDA downloads
RUN pip install --upgrade pip && \
    pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu

RUN pip install \
    fastapi==0.115.8 \
    uvicorn==0.34.0 \
    pydantic==2.10.6 \
    pydantic-settings==2.12.0 \
    sqlalchemy==2.0.45 \
    alembic==1.18.1 \
    psycopg[binary]==3.3.4 \
    scikit-learn==1.8.0 \
    numpy==2.4.4 \
    pandas==2.3.3 \
    transformers==4.57.3

COPY pyproject.toml ./
COPY backend ./backend
COPY ml ./ml
COPY scripts ./scripts

EXPOSE 8000

CMD ["sh", "-c", "alembic -c backend/alembic.ini upgrade head && uvicorn backend.app.main:app --host 0.0.0.0 --port 8000"]
