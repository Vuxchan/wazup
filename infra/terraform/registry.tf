resource "google_artifact_registry_repository" "wazup" {
  repository_id = "wazup"
  format        = "DOCKER"

  # A tag always means the same image, so a rollback really brings the old one back.
  # Google never cleans up tagged images in such a repository: delete old ones by hand.
  docker_config {
    immutable_tags = true
  }

  depends_on = [google_project_service.apis]
}

resource "google_artifact_registry_repository_iam_member" "nodes" {
  repository = google_artifact_registry_repository.wazup.name
  role       = "roles/artifactregistry.reader"
  member     = google_service_account.nodes.member
}
