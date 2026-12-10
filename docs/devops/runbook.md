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

## Save money when nobody uses it

Removes the nodes, so the site is down. The disks, the cluster, the address and the secrets stay.

```bash
terraform -chdir=infra/terraform apply -var nodes_running=false
terraform -chdir=infra/terraform apply                            # back again
```
