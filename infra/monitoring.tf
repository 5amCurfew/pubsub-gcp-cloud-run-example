//////////////////////////////////////////////////////////////////////
// Notification Channels
//////////////////////////////////////////////////////////////////////
locals {
  team_notification_channels = {
    Martech = {
      live = [
        google_monitoring_notification_channel.martech_p1_email.id,
        google_monitoring_notification_channel.martech_p1_teams.id
      ]
      dev = [
        google_monitoring_notification_channel.maretch_p1_teams_dev.id
      ]
    }
  }
}

resource google_monitoring_notification_channel martech_p1_email {
  display_name = "Martech"
  type         = "email"
  labels = {
    email_address = "martech_data@livescore.com"
  }
}

resource google_monitoring_notification_channel martech_p1_teams {
  display_name = "CF Alerts - Martech"
  type         = "email"
  labels = {
    email_address = "c8e203c2.AnzoGroup.onmicrosoft.com@uk.teams.ms"
  }
}

//////////////////////////////////////
// Cloud Run/Function Error Metric
//////////////////////////////////////
resource google_logging_metric cloud_function_error_log_metric {
  for_each    = var.cloud_functions
  name        = "${replace(each.value.function_name, "-", "_")}_error_log_metric"
  description = "Counts error-severity logs emitted by ${each.value.function_name}"
  filter      = <<EOF
                  resource.type="cloud_run_revision"
                  resource.labels.project_id="${each.value.project_id}"
                  resource.labels.service_name="${each.value.function_name}"
                  severity>=ERROR
                  EOF

  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
    unit        = "1"

    labels {
      key         = "service_name"
      value_type  = "STRING"
      description = "Cloud Run service emitting the EventProcessingError"
    }
  }

  label_extractors = {
    service_name = "EXTRACT(resource.labels.service_name)"
  }
}

//////////////////////////////////////
// Cloud Run/Function Error Alert Policy
//////////////////////////////////////
resource google_monitoring_alert_policy cloud_function_error_alert_policy {
  for_each              = var.cloud_functions
  display_name          = each.value.display_name
  enabled               = try(each.value.enabled, true)
  combiner              = "OR"

  notification_channels = lookup(local.team_notification_channels[each.value.team], var.notification_channel_env, [])

  conditions {
    display_name      = "${each.value.function_name} - Error Count Exceeds ${each.value.error_threshold}"
    condition_threshold {
      filter          = <<EOF
        resource.type="cloud_run_revision"
        resource.labels.project_id="${each.value.project_id}"
        metric.type="logging.googleapis.com/user/${replace(each.value.function_name, "-", "_")}_error_log_metric"
        metric.labels.service_name="${each.value.function_name}"
        EOF
      duration        = "60s"
      comparison      = "COMPARISON_GT"
      threshold_value = each.value.error_threshold
      aggregations {
        alignment_period     = "300s"
        per_series_aligner   = "ALIGN_SUM"
        cross_series_reducer = "REDUCE_SUM"
      }
    }
  }

  documentation {
    content = each.value.documentation
  }

  depends_on = [
    google_monitoring_notification_channel.martech_p1_email,
    google_monitoring_notification_channel.martech_p1_teams
  ]
}

//////////////////////////////////////
// Cloud Run/Function Zero Received Elements Policy
//////////////////////////////////////
resource google_monitoring_alert_policy cloud_function_zero_volume_alert_policy {
  for_each     = var.cloud_functions
  display_name = "${each.value.display_name} - No Messages Received for ${try(each.value.process_elements_threshold, 3600)} Seconds"
  enabled      = try(each.value.enabled, true)
  combiner     = "OR"

  notification_channels = lookup(local.team_notification_channels[each.value.team], var.notification_channel_env, [])


  conditions {
    display_name = format("%s - No Messages Received for %s Seconds", each.value.function_name, try(each.value.process_elements_threshold, 3600))
    condition_threshold {
      filter          = <<EOF
        resource.type="cloud_run_revision"
        resource.labels.project_id="${each.value.project_id}"
        resource.labels.service_name="${each.value.function_name}"
        metric.type="run.googleapis.com/request_count"
        EOF
      duration        = "60s"
      comparison      = "COMPARISON_LT"
      threshold_value = 1
      aggregations {
        group_by_fields      = ["resource.labels.service_name"]
        alignment_period     = format("%ss", try(each.value.process_elements_threshold, 3600))
        per_series_aligner   = "ALIGN_SUM"
        cross_series_reducer = "REDUCE_SUM"
      }
    }
  }

  documentation {
    content = each.value.documentation
  }

  depends_on = [
    google_monitoring_notification_channel.martech_p1_email,
    google_monitoring_notification_channel.martech_p1_teams
  ]
}