# Only the container: the value is added with gcloud, so it never enters the state
resource "google_secret_manager_secret" "wazup" {
  for_each = toset(["wazup-secrets", "monitoring"]) # the app's, and Grafana's and Alertmanager's

  secret_id = each.key

  replication {
    auto {}
  }

  depends_on = [google_project_service.apis]
}

# External Secrets reads it as its own Kubernetes service account, without any key
resource "google_secret_manager_secret_iam_member" "external_secrets" {
  for_each = google_secret_manager_secret.wazup

  secret_id = each.value.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "principal://iam.googleapis.com/projects/${data.google_project.wazup.number}/locations/global/workloadIdentityPools/${google_container_cluster.wazup.workload_identity_config[0].workload_pool}/subject/ns/external-secrets/sa/external-secrets"
}

moved {
  from = google_secret_manager_secret.wazup
  to   = google_secret_manager_secret.wazup["wazup-secrets"]
}

moved {
  from = google_secret_manager_secret_iam_member.external_secrets
  to   = google_secret_manager_secret_iam_member.external_secrets["wazup-secrets"]
}
