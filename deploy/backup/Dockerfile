# The backup service (and the ops tool behind `just backup|restore|upgrade|db-user`):
# PostgreSQL 18.6 client tools, the same major as the db image, plus a stdlib-only Python tool.
FROM postgres:18.6-trixie@sha256:e3d24f6906d0760bf4da0dae872415391ededefad23fd471c47dc53b0ddf3c42

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONPATH=/opt/pdam \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    BACKUP_DIR=/backups
COPY pdam_ops /opt/pdam/pdam_ops
WORKDIR /backups
ENTRYPOINT []
CMD ["python3", "-m", "pdam_ops", "daemon"]
