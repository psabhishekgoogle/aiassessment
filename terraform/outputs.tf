output "cloud_run_url" {
  description = "Deployed TrailCraft Cloud Run service URL."
  value       = google_cloud_run_v2_service.agent.uri
}

output "artifact_registry_repository" {
  description = "Docker repository path for pushing agent container images."
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.images.repository_id}"
}

output "runtime_service_account_email" {
  description = "Dedicated least-privilege runtime service account email."
  value       = google_service_account.runtime.email
}

output "artifacts_bucket_name" {
  description = "Private versioned GCS bucket storing generated itinerary artifacts."
  value       = google_storage_bucket.artifacts.name
}
