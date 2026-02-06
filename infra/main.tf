variable project {}
variable env {}
variable region { default = "europe-west1" }
variable zone { default = "europe-west1-a" }

variable cloud_functions {default = {}}
variable notification_channel_env {default = "dev"}

provider "google" {
  project = var.project
  region = var.region
  zone = var.zone
}

terraform {
  required_providers {
    google = {
      source = "hashicorp/google"
    }
    google-beta = {
      source = "hashicorp/google-beta"
    }
  }
  required_version = ">= 0.14.8"
  backend "gcs" {}
}

//////////////////////////////////////
// Pub/Sub Topics & Subscriptions
//////////////////////////////////////
resource google_pubsub_topic first_time_deposits_topic {
  name          = "first-time-deposits-topic"
  project       = var.project
}

resource "google_pubsub_subscription" "first_time_deposits_subscription" {
  name  = "first-time-deposits-subscription"
  project = var.project
  topic = google_pubsub_topic.first_time_deposits_topic.id
  push_config {
    push_endpoint = "https://sse-segment-${data.google_project.project.number}.europe-west1.run.app"
  }
  ack_deadline_seconds = 300
}

