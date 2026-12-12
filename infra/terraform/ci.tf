# Not in apis.tf: a change there makes Terraform replace the existing permissions
resource "google_project_service" "sts" {
  service            = "sts.googleapis.com"
  disable_on_destroy = false
}

# GitLab CI signs in with the token of each job instead of a stored key
resource "google_iam_workload_identity_pool" "gitlab" {
  workload_identity_pool_id = "gitlab"

  depends_on = [google_project_service.sts]
}

resource "google_iam_workload_identity_pool_provider" "gitlab" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.gitlab.workload_identity_pool_id
  workload_identity_pool_provider_id = "gitlab"

  oidc {
    issuer_uri = "https://gitlab.com"
  }

  attribute_mapping = {
    "google.subject"       = "assertion.sub"
    "attribute.project_id" = "assertion.project_id"
  }

  # Everyone on gitlab.com gets tokens from this issuer: accept only our main branch.
  # The number stays the same when the project is renamed.
  attribute_condition = "assertion.project_id == \"${var.gitlab_project_id}\" && assertion.ref_type == \"branch\" && assertion.ref == \"main\""
}

resource "google_artifact_registry_repository_iam_member" "gitlab" {
  repository = google_artifact_registry_repository.wazup.name
  role       = "roles/artifactregistry.writer"
  member     = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.gitlab.name}/attribute.project_id/${var.gitlab_project_id}"
}
