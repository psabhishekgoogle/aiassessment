variable "project_id" {
  description = "Target Google Cloud project ID (supply via tfvars or TF_VAR_project_id)."
  type        = string
}

variable "region" {
  description = "Google Cloud region for Artifact Registry, GCS, and Cloud Run."
  type        = string
  default     = "us-central1"
}

variable "service_name" {
  description = "Cloud Run service name and resource naming prefix."
  type        = string
  default     = "trailcraft-agent"
}

variable "environment" {
  description = "Deployment environment label (staging or production)."
  type        = string
  default     = "staging"

  validation {
    condition     = contains(["staging", "production"], var.environment)
    error_message = "environment must be either 'staging' or 'production'."
  }
}

variable "image_uri" {
  description = "Fully qualified container image URI pushed to Artifact Registry."
  type        = string
}

variable "use_vertex_ai" {
  description = "Use Vertex AI Gemini endpoints via IAM instead of a Gemini API key secret."
  type        = bool
  default     = true
}

variable "primary_model" {
  description = "Primary Gemini model identifier."
  type        = string
  default     = "gemini-2.5-flash"
}

variable "min_instances" {
  description = "Minimum warm Cloud Run instances."
  type        = number
  default     = 0
}

variable "max_instances" {
  description = "Maximum autoscaled Cloud Run instances."
  type        = number
  default     = 4
}

variable "allow_unauthenticated" {
  description = "Whether to grant public invoker access. Keep false for authenticated deployments."
  type        = bool
  default     = false
}
