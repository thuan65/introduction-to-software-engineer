FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.17 /uv /uvx /bin/

WORKDIR /app

# Install production dependencies
COPY src/pyproject.toml src/uv.lock ./
COPY README.md ./

RUN uv sync --locked --no-dev --no-install-project

# Copy Django application
COPY src/config ./config
COPY src/smartlib ./smartlib
COPY src/templates ./templates
COPY src/manage.py ./

ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

EXPOSE 8000

CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000"]