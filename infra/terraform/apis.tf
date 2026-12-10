resource "google_project_service" "apis" {
  for_each = toset([
    "artifactregistry",
    "billingbudgets",
    "certificatemanager",
    "cloudresourcemanager",
    "compute",
    "container",
    "iam",
    "secretmanager",
  ])

  service            = "${each.key}.googleapis.com"
  disable_on_destroy = false
}

data "google_project" "wazup" {
  depends_on = [google_project_service.apis]
}
