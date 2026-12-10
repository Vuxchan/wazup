# Project Chat App

A fullstack chat application built with FastAPI (backend) and React + Vite (frontend).

---

# 1. Prerequisites

Make sure the following tools are installed:

* Python 3.10+
* Node.js 18+
* npm
* PostgreSQL 
* Git

---

# 2. Clone repository

```bash
git clone https://github.com/Vuxchan/project-chatapp.git
cd project-chatapp
```

---

# Run everything with Docker

Needs Docker with Compose only. Starts PostgreSQL and RabbitMQ, runs the migrations, then two backend instances, the frontend and a proxy:

```bash
cp backend/.env.example backend/.env   # set the Cloudinary values to upload images
docker compose up --build
```

Open http://localhost:8080. RabbitMQ's management UI is at http://localhost:15672 (`wazup` / `local-only`). The stack always uses its own database, whatever `POSTGRES_*` says in `backend/.env`.

`docker compose down` stops it and keeps the data, `docker compose down -v` also deletes the data.

# Run it on a local Kubernetes cluster

Needs Docker, [kind](https://kind.sigs.k8s.io), kubectl and Helm 4, and port 8080 free (`docker compose down` first). Uses the Cloudinary values of `backend/.env`:

```bash
./deploy/kind/up.sh                  # again after a code change to deploy it
kind delete cluster --name wazup     # removes everything, data included
```

Then open http://localhost:8080. Two Helm releases are installed in the namespace `wazup`:

- `charts/wazup-data`: PostgreSQL and RabbitMQ
- `charts/wazup`: backend, frontend, routes, the migration that runs before each upgrade, and the daily cleanup of images that were uploaded but never sent

To run the parts by hand instead, follow sections 3 and 4.

---

# 3. Backend setup (FastAPI)

Move to backend directory:

```bash
cd backend
```

Create virtual environment:

```bash
python -m venv venv
```

Activate virtual environment:

Linux / macOS

```bash
source venv/bin/activate
```

Windows

```bash
venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create `.env` from the template, then fill in your values:

```bash
cp .env.example .env
```

Run database migrations (uses the `POSTGRES_*` values in `.env`):

```bash
cd src
alembic upgrade head
```

Run backend server (still in `backend/src`):

```bash
fastapi dev main.py
```

Run the tests (from `backend/`). They need an empty PostgreSQL, never the one in `.env`, and RabbitMQ:

```bash
docker run -d --name wazup-test-db -e POSTGRES_PASSWORD=test -e POSTGRES_DB=wazup_test -p 127.0.0.1:5433:5432 postgres:17-alpine
docker run -d --name wazup-test-mq -p 127.0.0.1:5673:5672 rabbitmq:4-alpine
pip install -r requirements-dev.txt
pytest
```

Operational endpoints (internal, not exposed to the internet):

| Path | Purpose |
|---|---|
| `/healthz` | Liveness: the process answers |
| `/readyz` | Readiness: the database is reachable, 503 otherwise |
| `/metrics` | Prometheus metrics |

---

# 4. Frontend setup (React + Vite)

Open a new terminal and move to frontend directory:

```bash
cd frontend
```

Install dependencies:

```bash
npm install
```

Create `.env.local` from the template:

```bash
cp .env.example .env.local
```

Run development server:

```bash
npm run dev
```

---

# 5. Technologies used

Backend:

* FastAPI
* SQLAlchemy
* Alembic
* JWT Authentication

Frontend:

* React
* Vite
* TailwindCSS
