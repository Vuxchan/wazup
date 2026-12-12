# Failure drills

Six failures caused on purpose in production (GKE, spot nodes) on 2026-12-12, while a load generator chatted through `https://wazup.online`.

The load generator ran in its own pod in the cluster, but went through the public load balancer like a browser. It was two test users: one posted a message every 0.25 s, the other received them on a Socket.IO connection, and a third loop loaded the home page every 0.5 s. For every 5 s it recorded:

- the API answers;
- whether each message arrived live (under 3 s), late, or never;
- at the end, whether every accepted message was in the database.

Times are UTC. The test users were deleted afterwards.

| # | Failure | Users noticed | Found by | Back in |
|---|---|---|---|---|
| 1 | Backend pod killed | 3–4 failed requests per kill; one client reconnected after 7 s | — | 12–14 s |
| 2 | RabbitMQ down 5 min | Nothing failed; half the messages arrived late | `RabbitMQDown` → Discord, after 3 min | at once |
| 3 | Release with too little memory | Nothing | `PodOOMKilled` → Discord, after 2 min | 39 s rollback |
| 4 | Release that never gets ready | Nothing | Argo CD `Degraded`, after 12 min | 34 s rollback |
| 5 | Node drained (it ran PostgreSQL) | API down 72 s, home page fine | — (shorter than any alert) | 72 s |
| 6 | PostgreSQL down 4 min | API down, home page fine | `WazupBackendDown` after 2 min, `PostgresDown` after 3 min | 5 s after the database |

Things that broke in ways we did not plan are listed under [What we changed](#what-we-changed). The worst one has a [postmortem](postmortem-2026-12-12-autoscaler-evicted-postgres.md).

## 1. A backend pod dies

**How:** `kubectl delete pod --force --grace-period=0` on one of the two backend pods, then the other one 40 s later. This is a crash: no preStop, no graceful shutdown.

**Expected:** the Deployment starts a replacement; the load balancer stops sending to the dead pod; clients connected to it reconnect to the other one.

**Seen:**

- Each kill: 3–4 requests failed with 503 within 4.5 s, until the load balancer's health check marked the pod down. That is 6 of 343 requests (1.7%) in total.
- The replacement pod was ready 12 s (first kill) and 14 s (second kill) later.
- The home page answered all 209 requests.
- The receiving client was on the second pod. Its socket closed and reconnected by itself after 7 s.
- 17 messages sent during those 7 s were not pushed to it live. All 337 accepted messages were in the database, and the web app reloads the open conversation after every reconnect (`useSocketStore.ts`), so a real user sees them.

## 2. RabbitMQ dies

**How:** auto-sync of Argo CD paused (it would undo the change within seconds), `kubectl scale deploy rabbitmq --replicas=0` for 5 minutes, then back to 1.

**Expected:** RabbitMQ only carries messages between backend pods. A message whose sender and receiver use the same pod still arrives; the others wait in the backend's outbox until the broker is back. The backend stays ready, because its readiness does not depend on RabbitMQ (on purpose: worse, not down).

**Seen:**

- 1,125 messages and **no failed request**.
- About half arrived live (receiver on the same pod), the other half arrived when RabbitMQ came back: the slowest after 347 s.
- None was lost; 1,125/1,125 were in the database.
- `RabbitMQDown` fired 3 min after the broker stopped (2 min `for`, plus the scrape and group wait), reached Discord, and was resolved after it came back.

## 3. A release with a too-low memory limit

**How:** the backend's memory limit set to 64 MiB (it uses about 77 MiB) as a parameter of the Argo CD application, then a sync, the same path as a release from git. Rollback: remove the parameter and sync, the same as `git revert`.

**Expected:** the new pod is killed by the kernel and never becomes ready. `maxUnavailable: 0` keeps both old pods serving. An alert fires.

**Seen:**

- The new pod was `OOMKilled` 38 s after the sync, then went into `CrashLoopBackOff`; it had 5 restarts after 4 minutes.
- Both old pods kept serving: 1,122/1,122 messages, no errors.
- `PodOOMKilled` reached Discord 2 minutes after the sync.
- The rollback took 39 s.
- **Kibana had no log line from the killed container:** the kernel killed it while Python was still importing modules, before it wrote anything. For this kind of failure the evidence is in Kubernetes (`reason: OOMKilled`, exit code 137) and in Prometheus, not in the logs.

## 4. A release that never gets ready

**How:** an image whose readiness query reads a table that does not exist (`SELECT 1 FROM drill_missing_table`), deployed and rolled back through Argo CD as in drill 3.

**Expected:** the migration (a pre-upgrade hook) still passes. The new pod starts but stays unready, and liveness does not restart it, because `/healthz` does not use the database. The rollout stops with the old pods serving. Argo CD marks the application `Degraded`.

**Seen:**

- The new pod stayed `0/1 Running` with 0 restarts. Its log repeated `Readiness check failed: (psycopg.errors.UndefinedTable)`, easy to find in Kibana.
- The old pods served throughout; the release itself caused no failed request.
- Argo CD showed `Progressing`, then `Degraded` at 12 min 20 s. The Deployment gives up after `progressDeadlineSeconds` (600 s), and Argo CD rechecks health every 3 minutes.
- The rollback took 34 s to `Healthy`.
- **No alert fired**: the chart's `KubeDeploymentRolloutStuck` waits 15 minutes.
- 138 requests did fail during this drill, from 09:50:23 to 09:51:00. The cause was unrelated: the cluster autoscaler moved PostgreSQL away from a node it wanted to remove. See the [postmortem](postmortem-2026-12-12-autoscaler-evicted-postgres.md).

## 5. A node is lost

**How:** `kubectl drain` on the node that ran PostgreSQL, RabbitMQ and one pod each of the backend and the frontend.

**Expected:** the PodDisruptionBudgets keep one backend and one frontend running. PostgreSQL is a single pod with a disk attached to one node, so it is down until the disk is attached to another node.

**Seen:**

- Drain refused to evict the last backend and frontend until their replacements were ready (`Cannot evict pod as it would violate the pod's disruption budget`, retried for almost 3 minutes). The home page answered all 325 requests.
- PostgreSQL was down 72 s in total:

  | Phase | Took |
  |---|---|
  | Shutting down | 20 s |
  | Disk detached and attached to the new node, then start | 39 s |
  | Backends reconnecting | 14 s |

- During the outage the API answered 500 for the first 15 s: the pods were still marked ready while their queries failed. After that it answered 503: no pod was ready, and the load balancer had nowhere to send requests.
- All 378 accepted messages were in the database.
- The receiving socket was down 50 s: its backend was evicted, and a new connection needs the database to check the token.

## 6. The database dies

**How:** auto-sync paused, `kubectl scale statefulset postgres --replicas=0` for 4 min 16 s, then back to 1.

**Expected:** `/readyz` fails, so the backends leave the load balancer. `/healthz` still passes, so they are not restarted, which would not bring the database back. Alerts fire.

**Seen:**

- The backends were unready 8 s after the database stopped, and had **0 restarts**.
- The API answered 500 for 15 s, then 503 in 0.01–0.03 s: it failed fast, without hanging connections.
- It answered again 5 s after PostgreSQL was ready.
- The home page answered all 581 requests, and the open sockets stayed connected.
- `WazupBackendDown` fired after 2 min, `PostgresDown` after 3 min; both were resolved after the database came back.
- The first run of this drill found two problems in the alerts. Both are fixed below; the numbers above are from the second run.

## What we changed

| Found | Where | Fix |
|---|---|---|
| Both backend pods, both frontend pods and RabbitMQ were on one node, so a spot preemption at 09:30 took the whole site down for 1.5 min. The spread rule was only a preference (`ScheduleAnyway`). | Unplanned, between drills | `whenUnsatisfiable: DoNotSchedule` plus `nodeTaintsPolicy: Honor`. A second pod waits for another node instead of sharing one, and nodes being drained or shut down do not count. |
| The cluster autoscaler evicted PostgreSQL to remove an idle node: a 37 s outage. | Unplanned, during drill 4 | `cluster-autoscaler.kubernetes.io/safe-to-evict: "false"` on PostgreSQL and RabbitMQ (one copy each). [Postmortem](postmortem-2026-12-12-autoscaler-evicted-postgres.md). |
| `PostgresDown` fired, then started over when kube-state-metrics moved to another node: its pod name is a label of the metric, so the alert became a new one. | Drill 6, first run | The alert takes the `max()` of the metric, so it no longer depends on which pod reports it. The same fix went into `PodOOMKilled` and `BackupMissing`. |
| `WazupBackendDown` (`absent(up == 1)`) stayed silent with the database down: the pods still answered Prometheus, just not users. | Drill 6, first run | It now fires when the backend Deployment has no available pod. |
| `BackupMissing` was firing. It was right: the last backup was 27 hours old, because the nodes had been off at night. | Drill 2 | A backup was run by hand (runbook: "Back up and restore the database"). |
| The API answers 500 instead of 503 for about 15 s when the database disappears, until readiness catches up. | Drills 5 and 6 | **Open.** Return 503 with `Retry-After` on database connection errors. |
| A release that never gets ready alerts nobody for 15 minutes; Argo CD shows it after 10–13. | Drill 4 | **Open.** Lower `progressDeadlineSeconds`, or send Argo CD's `Degraded` to Discord. |
| A PostgreSQL move costs 40–70 s of API downtime. | Drill 5 | **Accepted** for this project. The real fix is a second database instance (CloudNativePG or Cloud SQL). |

The spot nodes were preempted 12 times that day, 9 of them in 45 minutes (07:38–08:21). Each time the site came back by itself within about 1.5 minutes.

## How to run them again

The load generator and the screenshots were throwaway scripts. Every step above uses plain `kubectl`. For drills 2, 3, 4 and 6, first stop Argo CD from undoing the change:

```bash
kubectl -n argocd patch app root --type merge -p '{"spec":{"syncPolicy":{"automated":null}}}'
kubectl -n argocd patch app wazup-data --type merge -p '{"spec":{"syncPolicy":{"automated":null}}}'   # or wazup
# ... the drill ...
kubectl apply -f deploy/argocd/root.yaml   # turns auto-sync back on everywhere
```
