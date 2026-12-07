FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY servicos/luna_carreiras/pyproject.toml ./
COPY servicos/luna_carreiras/src ./src
COPY servicos/luna_carreiras/migracoes ./migracoes

RUN apt-get update \
    && apt-get install --no-install-recommends -y ca-certificates rclone \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir .

RUN useradd --create-home --uid 10001 luna \
    && chown -R luna:luna /app
USER luna

EXPOSE 8000
CMD ["uvicorn", "luna_carreiras.entrada.fastapi_app:app", "--host", "0.0.0.0", "--port", "8000"]
