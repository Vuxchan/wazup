## build stage ##
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS builder

RUN python -m venv /venv
COPY requirements.txt .
RUN /venv/bin/pip install --no-cache-dir -r requirements.txt

## run stage ##
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# Security fixes released since the base image was built
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*

# Numeric id: Kubernetes cannot verify runAsNonRoot from a user name
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser

ENV PATH=/venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Owned by root: the app can read its code but not change it
COPY --from=builder /venv /venv
COPY src/ ./src/

USER 10001

EXPOSE 8000

# Exec form, so uvicorn is PID 1 and receives SIGTERM.
# Migrations run from this same image: alembic -c src/alembic.ini upgrade head
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "20"]
