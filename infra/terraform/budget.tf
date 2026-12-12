# Only warns by email: Google does not stop anything when the budget is reached
resource "google_billing_budget" "wazup" {
  billing_account = var.billing_account
  display_name    = "wazup"

  budget_filter {
    projects = ["projects/${data.google_project.wazup.number}"]
    # Otherwise the free trial credit hides all spending
    credit_types_treatment = "EXCLUDE_ALL_CREDITS"
  }

  amount {
    specified_amount {
      currency_code = "VND"
      units         = var.monthly_budget_vnd
    }
  }

  dynamic "threshold_rules" {
    for_each = [0.5, 0.9, 1]
    content {
      threshold_percent = threshold_rules.value
    }
  }
}
