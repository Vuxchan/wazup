<div align="center">

# 💬 Wazup

**Real-time chat: FastAPI, Socket.IO and React, running on Google Kubernetes Engine.**

[![Live](https://img.shields.io/badge/live-wazup.online-22c55e?style=flat-square)](https://wazup.online)
![GKE](https://img.shields.io/badge/GKE-spot%20nodes-4285F4?style=flat-square&logo=googlecloud&logoColor=white)
![Terraform](https://img.shields.io/badge/Terraform-7B42BC?style=flat-square&logo=terraform&logoColor=white)
![GitLab CI](https://img.shields.io/badge/GitLab%20CI-FC6D26?style=flat-square&logo=gitlab&logoColor=white)
![Argo CD](https://img.shields.io/badge/Argo%20CD-EF7B4D?style=flat-square&logo=argo&logoColor=white)
![Helm](https://img.shields.io/badge/Helm-0F1689?style=flat-square&logo=helm&logoColor=white)
![Prometheus](https://img.shields.io/badge/Prometheus-E6522C?style=flat-square&logo=prometheus&logoColor=white)
![Elastic](https://img.shields.io/badge/ELK-005571?style=flat-square&logo=elastic&logoColor=white)

[Architecture](#architecture) · [Highlights](#highlights) · [Run it locally](#run-it-locally) · [From commit to production](#from-commit-to-production) · [Reliability](#reliability) · [Docs](#documentation)

</div>

---

Users sign up, add friends and chat one-to-one or in groups. Messages, images and online status arrive live.

Behind that is a small production platform:
- infrastructure as code;
- a pipeline that tests and scans every commit;
- GitOps deployments;
- secrets that never touch git;
- metrics, alerts and centralised logs;
- six failure drills run against the live system, with the results written down.

## Architecture

<p align="center">
  <img src="docs/devops/wazup-architecture.png" alt="Wazup production architecture" width="100%">
</p>

<sub>Source: <a href="docs/devops/wazup.drawio"><code>docs/devops/wazup.drawio</code></a>; open it in <a href="https://app.diagrams.net">diagrams.net</a>.</sub>

| Layer | What runs |
|---|---|
| **Edge** | Google's global load balancer through the Gateway API: HTTPS with a Google-managed certificate, HTTP redirected, WebSockets kept open for an hour |
| **App** (`wazup` namespace) | `frontend` (nginx + React, 2 pods) · `backend` (FastAPI + Socket.IO, 2–4 pods, autoscaled) · migration Job before every upgrade · daily cleanup CronJob |
| **Data** | PostgreSQL 17 on a persistent disk · RabbitMQ 4 carrying messages between backend pods · nightly `pg_dump` to a write-only Cloud Storage bucket |
| **Platform** | Argo CD (app of apps) · External Secrets reading Secret Manager · kube-prometheus-stack · Elasticsearch, Kibana and Fluent Bit (ECK) |
| **Cloud** | Private GKE cluster in one zone, spot `e2-standard-2` nodes (2–4), Cloud NAT, Artifact Registry with immutable tags, Workload Identity Federation for CI. All of it Terraform |

## Highlights

- 🔑 **No stored cloud keys anywhere.**
  - CI pushes images with a short-lived OIDC token, exchanged through Workload Identity Federation, and only from `main`.
  - Pods reach Google APIs with their Kubernetes identity.
  - Secrets live in Secret Manager; git only holds references to them.
- 🔁 **GitOps end to end.**
  - CI never talks to the cluster: it commits the new image tag, and Argo CD rolls it out.
  - A rollback is a `git revert`.
  - A manual change to the cluster is undone within seconds.
- 🛡 **Security gates that actually fail the pipeline:** gitleaks (secrets), semgrep (SAST), Trivy (dependencies, images, misconfiguration) and `helm lint --strict`. CI images are pinned by digest.
- 📨 **Scales past one backend.** RabbitMQ fans messages out between backend pods, with an outbox for when the broker is away. 5 minutes without RabbitMQ lost **0 of 1,125** messages.
- 🚦 **Zero-downtime rollouts, measured:**
  - `maxUnavailable: 0`, PodDisruptionBudgets and pods spread over nodes;
  - a preStop delay sized to the load balancer: **0 errors in 1,845 requests** during a rollout;
  - readiness tied to the database, liveness not, so a database outage never turns into a restart loop.
- 📈 **Observable:**
  - RED metrics per route plus Socket.IO gauges;
  - 7 alerts to Discord;
  - a Grafana dashboard kept in git;
  - every log line searchable in Kibana by `request_id`, even after the pod is gone.
- 🧯 **Tested by breaking it.** Six failure drills in production found four real gaps, all fixed, and one [postmortem](docs/devops/postmortem-2026-12-12-autoscaler-evicted-postgres.md).

## Tech stack

| | |
|---|---|
| **Backend** | Python 3.12 · FastAPI 0.167 · python-socketio 5.16 · SQLModel · Alembic · psycopg 3 · aio-pika · PyJWT · prometheus-client |
| **Frontend** | React 19 · TypeScript 5.9 · Vite 7 · Tailwind CSS 4 · Zustand · socket.io-client |
| **Data** | PostgreSQL 17 · RabbitMQ 4 · Cloudinary (images) |
| **Infrastructure** | Google Cloud (GKE, Cloud Load Balancing, Certificate Manager, Artifact Registry, Secret Manager, Cloud Storage) · Terraform |
| **Delivery** | GitLab CI · Argo CD · Helm · Docker (multi-stage, non-root, read-only file system) |
| **Operations** | Prometheus · Alertmanager → Discord · Grafana · Elasticsearch · Kibana · Fluent Bit · External Secrets |

## Repository layout

```text
wazup/
├── backend/              FastAPI app, Socket.IO server, Alembic migrations, tests
├── frontend/             React app (Vite)
├── charts/
│   ├── wazup/            Helm chart: backend, frontend, Gateway routes, migration, cleanup
│   └── wazup-data/       Helm chart: PostgreSQL, RabbitMQ, backups, network policies
├── deploy/
│   ├── argocd/           Argo CD install values, root app and one Application per component
│   ├── secrets/          ExternalSecrets (references only, no values)
│   ├── monitoring/       ServiceMonitors, alert rules, Grafana dashboard
│   ├── logging/          Elasticsearch, Kibana, index setup
│   ├── values-prod.yaml  Production values; CI updates the image tag here
│   └── compose/, kind/   Local setups
├── infra/terraform/      Network, GKE, registry, IAM, Workload Identity, buckets, budget
├── docs/devops/          Runbook, drills, postmortem, design rationale, diagram
├── docker-compose.yml
└── .gitlab-ci.yml
```

## Run it locally

### Option 1: Docker Compose (recommended)

Needs Docker with Compose. Starts PostgreSQL and RabbitMQ, runs the migrations, then **two** backend instances behind a proxy, so cross-instance messaging is exercised locally too.

```bash
cp backend/.env.example backend/.env   # add Cloudinary values to upload images
docker compose up --build
```

| | |
|---|---|
| App | http://localhost:8080 |
| RabbitMQ UI | http://localhost:15672 (`wazup` / `local-only`) |

The stack always uses its own database, whatever `POSTGRES_*` says in `backend/.env`. `docker compose down` keeps the data; `docker compose down -v` deletes it.

### Option 2: Local Kubernetes (kind)

Needs Docker, [kind](https://kind.sigs.k8s.io), kubectl and Helm 4, and port 8080 free. It installs the same two Helm charts as production.

```bash
./deploy/kind/up.sh                  # run again after a code change
kind delete cluster --name wazup     # removes everything, data included
```

Then open http://localhost:8080.

### Option 3: Run the parts by hand

<details>
<summary><b>Backend</b> (Python 3.12, a PostgreSQL and a RabbitMQ)</summary>

```bash
cd backend
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                  # fill in your values

cd src
alembic upgrade head                                  # uses POSTGRES_* from .env
fastapi dev main.py
```

</details>

<details>
<summary><b>Frontend</b> (Node.js 24)</summary>

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

</details>

### Tests

The backend tests need an empty PostgreSQL (never the one in `.env`) and a RabbitMQ:

```bash
docker run -d --name wazup-test-db -e POSTGRES_PASSWORD=test -e POSTGRES_DB=wazup_test -p 127.0.0.1:5433:5432 postgres:17-alpine
docker run -d --name wazup-test-mq -p 127.0.0.1:5673:5672 rabbitmq:4-alpine
cd backend && pip install -r requirements-dev.txt && pytest
```

## From commit to production

```text
git push ─► GitLab CI ─────────────────────────────────────────────► Argo CD ─► GKE
            test     backend tests on real PostgreSQL and RabbitMQ   watches git, syncs in waves:
                     gitleaks · semgrep · Trivy · helm lint          secrets → data → app → monitoring
            build    image build → Trivy scan → push (main only,
                     keyless through Workload Identity Federation)
            deploy   commit the new tag to deploy/values-prod.yaml [skip ci]
```

Merge requests run tests and scans only, with no registry access. Before the new pods start, a pre-upgrade hook runs the database migration. The rollout replaces pods one at a time; a version that never becomes ready stays out of traffic while the old pods keep serving.

**Rolling back:** `git revert` the deploy commit. Argo CD checks git every 3 minutes and returns to the previous image.

## Reliability

Six failures were caused on purpose in production while a load generator chatted through the public site ([full report](docs/devops/drills.md)):

| Failure | What users saw | How we knew |
|---|---|---|
| Backend pod crashes | 3–4 failed requests, socket reconnects in 7 s | — |
| RabbitMQ down 5 min | Nothing failed; half the messages arrived late, none lost | `RabbitMQDown` → Discord in 3 min |
| Release with too little memory | Nothing; old pods kept serving | `PodOOMKilled` → Discord in 2 min |
| Release that never gets ready | Nothing; rollout held back | Argo CD `Degraded`; rolled back in 34 s |
| Node with the database drained | API down 72 s, site up | — |
| Database down 4 min | API answered 503 fast, site up, no restarts | `WazupBackendDown`, `PostgresDown` |

The drills found four problems, all fixed:
- pods could pile up on one node;
- the cluster autoscaler evicted the database ([postmortem](docs/devops/postmortem-2026-12-12-autoscaler-evicted-postgres.md));
- one alert reset itself when its exporter moved;
- another alert could not see unready pods.

**Known limits:**
- PostgreSQL is a single instance, so losing its node costs about a minute of API downtime.
- The API returns 500 rather than 503 for the first ~15 s of a database outage.
- A stuck rollout raises no alert before 15 minutes.

## Operational endpoints

Internal only; the load balancer routes `/api` and `/socket.io` to the backend, and everything else to the frontend.

| Path | Purpose |
|---|---|
| `/healthz` | Liveness: the process answers (ignores the database on purpose) |
| `/readyz` | Readiness: the database is reachable, 503 otherwise |
| `/metrics` | Prometheus metrics: requests, errors and latency per route; Socket.IO clients and events |

Every API response carries an `X-Request-ID` header; search for it in Kibana as `app.request_id`.

## Documentation

| Document | What it covers |
|---|---|
| [Runbook](docs/devops/runbook.md) | Build the infrastructure, install, deploy and roll back, rotate secrets, back up and restore, open Grafana and Kibana, switch the nodes off to save money |
| [Failure drills](docs/devops/drills.md) | Six production failure drills, with timelines, measurements and fixes |
| [Postmortem](docs/devops/postmortem-2026-12-12-autoscaler-evicted-postgres.md) | The autoscaler evicted the database: 37 s of API errors, root cause, fix |
