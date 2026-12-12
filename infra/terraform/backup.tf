resource "google_storage_bucket" "backups" {
  name     = "${var.project_id}-backups"
  location = var.region

  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  lifecycle_rule {
    condition {
      age = 7
    }
    action {
      type = "Delete"
    }
  }
}

# The backup job may add files, but not read, replace or delete them
resource "google_storage_bucket_iam_member" "backup_job" {
  bucket = google_storage_bucket.backups.name
  role   = "roles/storage.objectCreator"
  member = "principal://iam.googleapis.com/projects/${data.google_project.wazup.number}/locations/global/workloadIdentityPools/${google_container_cluster.wazup.workload_identity_config[0].workload_pool}/subject/ns/wazup/sa/backup"
}
