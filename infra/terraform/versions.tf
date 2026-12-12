terraform {
  required_version = ">= 1.9"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.12"
    }
  }

  # The bucket is created by hand once, see docs/devops/runbook.md
  backend "gcs" {
    prefix = "wazup"
  }
}

provider "google" {
  project = var.project_id
  region  = var.region

  # The budget API rejects personal credentials that do not name a project
  billing_project       = var.project_id
  user_project_override = true
}
