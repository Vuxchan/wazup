resource "google_compute_global_address" "wazup" {
  name = "wazup"

  depends_on = [google_project_service.apis]

  lifecycle {
    prevent_destroy = true # the domain's DNS record points here
  }
}

# DNS authorization: the certificate is issued before any traffic reaches Google
resource "google_certificate_manager_dns_authorization" "wazup" {
  name   = "wazup"
  domain = var.domain

  depends_on = [google_project_service.apis]
}

resource "google_certificate_manager_certificate" "wazup" {
  name = "wazup"

  managed {
    domains            = [var.domain]
    dns_authorizations = [google_certificate_manager_dns_authorization.wazup.id]
  }
}

resource "google_certificate_manager_certificate_map" "wazup" {
  name = "wazup"

  depends_on = [google_project_service.apis]
}

resource "google_certificate_manager_certificate_map_entry" "wazup" {
  name         = "wazup"
  map          = google_certificate_manager_certificate_map.wazup.name
  hostname     = var.domain
  certificates = [google_certificate_manager_certificate.wazup.id]
}
