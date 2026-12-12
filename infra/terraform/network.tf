resource "google_compute_network" "wazup" {
  name                    = "wazup"
  auto_create_subnetworks = false

  depends_on = [google_project_service.apis]
}

resource "google_compute_subnetwork" "gke" {
  name                     = "gke"
  network                  = google_compute_network.wazup.id
  ip_cidr_range            = "10.10.0.0/20"
  private_ip_google_access = true # images and secrets are fetched without going through the NAT

  secondary_ip_range {
    range_name    = "pods"
    ip_cidr_range = "10.20.0.0/16"
  }

  secondary_ip_range {
    range_name    = "services"
    ip_cidr_range = "10.30.0.0/20"
  }
}

# The nodes have no public address. They reach the internet (Cloudinary, Docker Hub,
# Discord) through the NAT, and nothing on the internet can reach them.
resource "google_compute_router" "nat" {
  name    = "nat"
  network = google_compute_network.wazup.id
}

resource "google_compute_router_nat" "nat" {
  name                               = "nat"
  router                             = google_compute_router.nat.name
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}
