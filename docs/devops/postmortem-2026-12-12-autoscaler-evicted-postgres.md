# Postmortem: the autoscaler moved the database, 37 s of API errors

**Date:** 2026-12-12, 09:50:26–09:51:03 UTC
**Impact:** the API failed for 37 s: 138 requests, 500 then 503. The home page and open chat connections were not affected, and no data was lost (2,737 of 2,737 accepted messages stored).
**Status:** fixed the same day.

## Summary

The cluster autoscaler removed a node it found almost idle. PostgreSQL, which runs as a single pod, was on that node, so the autoscaler evicted it. Until the database disk was attached to another node and PostgreSQL had started there, the backends could not reach the database and the API failed. Nothing was broken and no person did anything: removing idle nodes is the autoscaler's job.

It happened during a failure drill (drill 4 in [drills.md](drills.md)). The drill's load generator recorded it; otherwise nobody would have known (see [Detection](#detection)).

## Timeline (UTC)

| Time | Event |
|---|---|
| 09:38:57 | PostgreSQL is started again after drill 6, on node `pjbj`. Most of the other pods are on other nodes after the morning's spot preemptions. |
| 09:48:18 | Drill 4 starts: a broken release, which does not touch the database. |
| 09:50:26 | The autoscaler marks `pjbj` for removal (CPU requests 7%, memory 5% of the node) and evicts its only movable pod, `postgres-0`. |
| 09:50:26 | PostgreSQL shuts down. The API starts answering **500**: the backend pods are still marked ready, but their queries fail. |
| 09:50:34 | Readiness fails on every backend pod. The load balancer has no pod to send requests to, so the API answers **503** in about 0.02 s. |
| 09:50:5x | `postgres-0` starts on node `67hq`, after waiting for the disk to detach from `pjbj` (`FailedAttachVolume: Volume is already exclusively attached`). |
| 09:51:00 | Readiness passes again. |
| 09:51:03 | The API answers normally. |
| 10:05 | Cause found from the Kubernetes events (`ScaleDown: deleting pod for node scale down`) and the autoscaler's decision in Cloud Logging. Fix applied. |

## Root cause

PostgreSQL runs as one pod with one disk, which can be attached to one node at a time (`ReadWriteOnce`). Any move of that pod is an outage: it shuts down, the disk detaches, attaches to the new node, and PostgreSQL starts again.

The cluster autoscaler may move a pod to empty a node it wants to remove, unless something forbids it. Nothing did:

- no PodDisruptionBudget for PostgreSQL;
- no `safe-to-evict: "false"` annotation;
- and a StatefulSet pod counts as movable.

The morning's spot preemptions had left the cluster with more nodes than it needed. Once the load dropped, the node holding PostgreSQL was the emptiest one.

## Why it was not worse

- `/healthz`, the liveness probe, does not use the database. The backends were not restarted in a loop while the database was away; they took traffic again as soon as it was back.
- The backend failed fast: once it was unready, requests got a 503 in about 0.02 s instead of hanging until a timeout.
- The home page is served by the frontend pods, which do not need the database. Open Socket.IO connections stayed up.

## Detection

No alert fired, and none should have for an outage of 37 s:

- `PostgresDown` and `WazupBackendDown` wait 2 and 1 minutes, so that a restart does not page anyone.
- `WazupHighErrorRate` needs 5 minutes over 5%.

The errors are visible in Grafana ("Errors (5xx) in %"), but only if someone looks. The outage was found because a drill was running with a load generator, which records every failed request.

## What we changed

| Action | Status |
|---|---|
| `cluster-autoscaler.kubernetes.io/safe-to-evict: "false"` on PostgreSQL and RabbitMQ, both single copies (`charts/wazup-data`). The autoscaler no longer removes a node that runs either of them. | Done. The annotation is on the running pods; the effect relies on the autoscaler's documented behaviour, it was not reproduced. |
| Spread the backend and frontend pods over nodes with a required rule, found during the same drills ([drills.md](drills.md)). | Done |
| Run PostgreSQL as two instances with automatic failover (CloudNativePG), or use Cloud SQL. Moves and node losses would then cost a few seconds instead of 40–70. | Not planned for this project: it doubles the database cost and the work for a demo. It is the first thing to change before real users. |
| Alert on short bursts of errors, for example more than 20 5xx answers in one minute. | Open |

## Trade-off of the fix

A node that runs PostgreSQL can no longer be removed by the autoscaler, so the cluster may keep one node it does not strictly need. The cluster never runs below 2 nodes anyway, so this costs nothing today.

The annotation does not protect against everything:

- a spot preemption still moves PostgreSQL (seen in drill 5: 72 s);
- so do GKE node upgrades.

Upgrades can at least be scheduled for a quiet hour.
