# Runbook

Commands run from the root of the repository. Needs `gcloud` (with the `gke-gcloud-auth-plugin` component), `terraform`, `kubectl` and `helm`.

## Create the infrastructure

Once per project, sign in and create the bucket that holds Terraform's state:

```bash
gcloud auth login && gcloud auth application-default login
PROJECT=my-project
gcloud storage buckets create gs://$PROJECT-tfstate --project $PROJECT --location asia-southeast1 \
  --uniform-bucket-level-access --public-access-prevention
gcloud storage buckets update gs://$PROJECT-tfstate --versioning
```

Then, always look at the plan before applying it:

```bash
cp infra/terraform/terraform.tfvars.example infra/terraform/terraform.tfvars   # fill it in
cd infra/terraform
terraform init -backend-config=bucket=$PROJECT-tfstate
terraform plan -out=wazup.tfplan
terraform apply wazup.tfplan
```

The first apply may fail because an API that was just enabled is not active everywhere yet. Plan and apply again after a minute.

Add the two records of `terraform output dns_records` at the domain's DNS provider. The certificate is issued once they are visible.

## Connect to the cluster

```bash
$(terraform -chdir=infra/terraform output -raw kubectl_login)
kubectl get nodes
```

## Install the app

Once per cluster. Put the secret values in Secret Manager as one JSON object. The passwords may only contain URL-safe characters:

```bash
python3 - <<'PY' | gcloud secrets versions add wazup-secrets --data-file=-
import json, secrets
values = dict(line.strip().split("=", 1) for line in open("backend/.env") if line.startswith("CLOUDINARY_"))
values = {key: value.strip("\"'") for key, value in values.items()}
for key in ("SECRET_KEY", "POSTGRES_PASSWORD", "RABBITMQ_PASSWORD"):
    values[key] = secrets.token_hex(24)
print(json.dumps(values))
PY
```

Install Argo CD, then give it the root application. It installs everything else from GitLab: External Secrets, the secret, PostgreSQL and RabbitMQ, then the app.

```bash
helm upgrade --install argocd argo-cd --repo https://argoproj.github.io/argo-helm --version 10.20.9 \
  --namespace argocd --create-namespace --values deploy/argocd/values.yaml --wait
kubectl apply -f deploy/argocd/root.yaml
kubectl -n argocd get applications --watch
```

A new load balancer needs about five minutes. Until then the site answers 404 now and then.

To start from an existing database, stop the first installation before `wazup` is created (leave `deploy/argocd/apps/wazup.yaml` out of the branch), restore the dump as described below, then add the file.

## Set up GitLab

Once. GitLab holds the main repository: its pipeline (`.gitlab-ci.yml`) builds the images and Argo CD reads its `main` branch. No Google key is stored there: Google accepts the jobs of this one project, on `main` only (`infra/terraform/ci.tf`).

1. *Settings > CI/CD > Job token permissions*: turn on **Allow Git push requests to the repository**. The last job needs it to commit the new version.
2. *Settings > Repository > Mirroring repositories*: push to `https://github.com/Vuxchan/wazup.git`, with a GitHub token that may only write the contents of that repository.

## Deploy and roll back

- Deploy: push to `main`. When `backend/` or `frontend/` changed, the pipeline tests, scans and builds both images, pushes them, and commits their tag to `deploy/values-prod.yaml`. Argo CD looks at the branch every two minutes and installs it.
- Changes in `charts/` or `deploy/` are installed directly, without a pipeline in between. Use a merge request, so that they are checked first.
- Roll back: `git revert` the `deploy ...` commit and push. Database migrations are not undone, so each one must also work with the previous release.
- Changes made by hand in the cluster are reverted.

When a scan fails because a new vulnerability was published, update the library or base image. If there is a reason to accept it, list it in a `.trivyignore.yaml` with that reason and an expiry date.

The web interface of Argo CD, at https://localhost:8443 (user `admin`):

```bash
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d; echo
kubectl -n argocd port-forward svc/argocd-server 8443:443
```

## Change a secret

Add a new version with all the keys. External Secrets copies it within an hour, and the pods read it when they start:

```bash
gcloud secrets versions add wazup-secrets --data-file=-      # paste the JSON, then Ctrl-D
kubectl -n wazup annotate externalsecret wazup-secrets force-sync=$(date +%s) --overwrite
kubectl -n wazup rollout restart deployment backend
```

`POSTGRES_PASSWORD` only sets the password of an empty database. On an existing one, also run `ALTER USER postgres PASSWORD '...'`.

## Back up and restore the database

Every night at 2:00 (Vietnam time) a dump is added to the backup bucket, where it is kept for 7 days. Make one now:

```bash
kubectl -n wazup create job backup-now --from=cronjob/backup
```

Restore the latest one into a separate database, look at it, then remove it:

```bash
BUCKET=gs://$PROJECT-backups
DUMP=$(gcloud storage ls $BUCKET | tail -1)
kubectl -n wazup exec postgres-0 -- createdb -U postgres restore_test
gcloud storage cat $DUMP | kubectl -n wazup exec -i postgres-0 -- \
  pg_restore -U postgres -d restore_test --no-owner --single-transaction --exit-on-error
kubectl -n wazup exec postgres-0 -- psql -U postgres -d restore_test -c 'select count(*) from message'
kubectl -n wazup exec postgres-0 -- dropdb -U postgres restore_test
```

## Upgrade External Secrets

Its image comes from our own registry, because GitHub serves it to the cluster at under 200 KB/s: one pull took 20 minutes and held up the other images on that node. Copy the new version before changing `targetRevision` in `deploy/argocd/apps/external-secrets.yaml`:

```bash
VERSION=v2.15.0
REGISTRY=$(terraform -chdir=infra/terraform output -raw image_registry)
gcloud auth configure-docker asia-southeast1-docker.pkg.dev
docker pull --platform linux/amd64 ghcr.io/external-secrets/external-secrets:$VERSION
docker tag ghcr.io/external-secrets/external-secrets:$VERSION ${REGISTRY}external-secrets:$VERSION
docker push --platform linux/amd64 ${REGISTRY}external-secrets:$VERSION
```

## Save money when nobody uses it

Removes the nodes, so the site is down. The disks, the cluster, the address, the load balancer and the secrets stay, and everything starts again by itself with the nodes.

```bash
terraform -chdir=infra/terraform apply -var nodes_running=false
terraform -chdir=infra/terraform apply                            # back again
```
