# Only the container: the value is added with gcloud, so it never enters the state
resource "google_secret_manager_secret" "wazup" {
  secret_id = "wazup-secrets"

  replication {
    auto {}
  }

  depends_on = [google_project_service.apis]
}

# External Secrets reads it as its own Kubernetes service account, without any key
resource "google_secret_manager_secret_iam_member" "external_secrets" {
  secret_id = google_secret_manager_secret.wazup.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "principal://iam.googleapis.com/projects/${data.google_project.wazup.number}/locations/global/workloadIdentityPools/${google_container_cluster.wazup.workload_identity_config[0].workload_pool}/subject/ns/external-secrets/sa/external-secrets"
}
