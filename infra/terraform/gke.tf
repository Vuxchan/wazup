# The API server has no IP endpoint, so there are no networks to authorize
#trivy:ignore:GCP-0061
resource "google_container_cluster" "wazup" {
  name     = "wazup"
  location = var.zone # zonal: the free tier covers the management fee of one such cluster

  network    = google_compute_network.wazup.id
  subnetwork = google_compute_subnetwork.gke.id

  # The nodes are in their own pool below
  initial_node_count = 0

  # The disks hold the database. Set to false and apply before destroying the cluster.
  deletion_protection = true

  release_channel {
    channel = "REGULAR"
  }

  ip_allocation_policy {
    cluster_secondary_range_name  = "pods"
    services_secondary_range_name = "services"
  }

  private_cluster_config {
    enable_private_nodes = true
  }

  # kubectl goes through a Google address that checks IAM. The API server has no
  # address of its own, so there is no list of allowed home addresses to maintain.
  control_plane_endpoints_config {
    dns_endpoint_config {
      allow_external_traffic = true
    }
    ip_endpoints_config {
      enabled = false
    }
  }

  datapath_provider = "ADVANCED_DATAPATH" # enforces NetworkPolicy

  workload_identity_config {
    workload_pool = "${var.project_id}.svc.id.goog"
  }

  gateway_api_config {
    channel = "CHANNEL_STANDARD"
  }

  # Only GKE's own components: the app is covered by the Prometheus and Elasticsearch
  # that run in the cluster
  logging_config {
    enable_components = ["SYSTEM_COMPONENTS"]
  }

  monitoring_config {
    enable_components = ["SYSTEM_COMPONENTS"]
    managed_prometheus {
      enabled = false
    }
  }
}

resource "google_service_account" "nodes" {
  account_id   = "gke-nodes"
  display_name = "GKE nodes"

  depends_on = [google_project_service.apis]
}

resource "google_project_iam_member" "nodes" {
  project = var.project_id
  role    = "roles/container.defaultNodeServiceAccount"
  member  = google_service_account.nodes.member
}

resource "google_container_node_pool" "main" {
  count = var.nodes_running ? 1 : 0

  name               = "main"
  cluster            = google_container_cluster.wazup.id
  initial_node_count = 2

  autoscaling {
    min_node_count = 2
    max_node_count = 4
  }

  node_config {
    machine_type    = "e2-standard-2"
    spot            = var.spot
    disk_type       = "pd-balanced"
    disk_size_gb    = 40
    service_account = google_service_account.nodes.email
    oauth_scopes    = ["https://www.googleapis.com/auth/cloud-platform"] # IAM decides, not scopes

    # Pods get their own identity instead of the node's
    workload_metadata_config {
      mode = "GKE_METADATA"
    }

    shielded_instance_config {
      enable_secure_boot = true
    }
  }

  lifecycle {
    ignore_changes = [initial_node_count]
  }

  # Without its role a node cannot report its health
  depends_on = [google_project_iam_member.nodes]
}
