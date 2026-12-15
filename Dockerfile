FROM python:3.14-slim-trixie

COPY --from=ghcr.io/astral-sh/uv:0.12.13 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY datafan/ datafan/
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1

CMD ["uvicorn", "datafan.api:app", "--host", "0.0.0.0", "--port", "8000"]
