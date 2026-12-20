# The api image: Django + GeoDjango + Ninja under gunicorn, with dbmate to apply db/ migrations.
FROM python:3.13-slim-trixie AS base

RUN apt-get update \
    && apt-get install -y --no-install-recommends gdal-bin \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.17 /uv /usr/local/bin/uv

ARG DBMATE_VERSION=2.39.0
ARG TARGETARCH
ADD --chmod=755 https://github.com/amacneil/dbmate/releases/download/v${DBMATE_VERSION}/dbmate-linux-${TARGETARCH} /usr/local/bin/dbmate

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    DBMATE_MIGRATIONS_DIR=/app/db/migrations \
    DBMATE_NO_DUMP_SCHEMA=true \
    DJANGO_STATIC_ROOT=/app/staticfiles

WORKDIR /app/api
COPY api/pyproject.toml api/uv.lock ./

FROM base AS runtime
RUN uv sync --locked --no-dev
COPY db/migrations /app/db/migrations
COPY api/ ./
RUN DJANGO_SECRET_KEY=collectstatic-only python manage.py collectstatic --noinput
COPY deploy/api/start.sh /usr/local/bin/start
EXPOSE 8000
CMD ["start"]

# The dev target adds the test and lint tools; the source is mounted by compose.test.yaml.
FROM base AS dev
RUN uv sync --locked
COPY db/ /app/db/
COPY api/ ./
RUN DJANGO_SECRET_KEY=collectstatic-only python manage.py collectstatic --noinput
COPY deploy/api/start.sh /usr/local/bin/start
CMD ["start"]
