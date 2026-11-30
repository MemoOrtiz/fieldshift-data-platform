variable "region" {
  description = "Región de la infraestructura de datos (pendiente de alinear con la API, que está en us-east-1)."
  type        = string
  default     = "us-west-2"
}

variable "account_id" {
  type        = string
  description = "AWS account ID (set it in terraform.tfvars, not committed)"
}

variable "project" {
  type    = string
  default = "fieldshift"
}

variable "athena_bytes_cutoff" {
  description = "Máximo de bytes escaneados por consulta en el workgroup (1 GB)."
  type        = number
  default     = 1073741824
}

variable "log_retention_days" {
  type    = number
  default = 7
}

variable "ingest_image_tag" {
  description = "Tag de la imagen de ingesta en ECR; Terraform fija el digest de ese tag."
  type        = string
  default     = "latest"
}

variable "appeears_poll_enabled" {
  description = "Programa appeears_poll cada 15 min; apagado: AppEEARS (SMAP y NDVI) quedó fuera del MVP (decisión C1, 15-nov-2026)."
  type        = bool
  default     = false
}
