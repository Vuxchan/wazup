output "dns_records" {
  description = "To add at the domain's DNS provider"
  value = [
    { type = "A", name = var.domain, value = google_compute_global_address.wazup.address },
    {
      type  = google_certificate_manager_dns_authorization.wazup.dns_resource_record[0].type
      name  = google_certificate_manager_dns_authorization.wazup.dns_resource_record[0].name
      value = google_certificate_manager_dns_authorization.wazup.dns_resource_record[0].data
    },
  ]
}

output "image_registry" {
  value = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.wazup.name}/"
}

output "kubectl_login" {
  value = "gcloud container clusters get-credentials ${google_container_cluster.wazup.name} --zone ${var.zone} --project ${var.project_id} --dns-endpoint"
}
