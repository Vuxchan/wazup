variable "project_id" {
  type = string
}

variable "billing_account" {
  description = "ID of the billing account that pays for the project"
  type        = string
}

variable "region" {
  type    = string
  default = "asia-southeast1"
}

variable "zone" {
  type    = string
  default = "asia-southeast1-a"
}

variable "domain" {
  type    = string
  default = "wazup.online"
}

variable "gitlab_project_id" {
  description = "Number of the GitLab project whose main branch may push images"
  type        = string
  default     = "90181101"
}

variable "spot" {
  description = "Spot nodes cost less than half, but Google may take them back at any time"
  type        = bool
  default     = true
}

variable "nodes_running" {
  description = "false removes the nodes to save money; the disks and the cluster stay"
  type        = bool
  default     = true
}

variable "monthly_budget_vnd" {
  type    = number
  default = 2600000
}
