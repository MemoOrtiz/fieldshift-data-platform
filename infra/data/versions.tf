terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.80"
    }
  }

  # Estado en bucket propio de DATA (creado a mano una vez: versionado, privado, cifrado).
  # Separado del estado del equipo de la API (nasa-farm-tfstate-*).
  # El nombre del bucket va en backend.hcl (no versionado; ver backend.example.hcl):
  #   terraform init -backend-config=backend.hcl
  backend "s3" {
    key          = "fieldshift-data/terraform.tfstate"
    region       = "us-west-2"
    encrypt      = true
    use_lockfile = true
  }
}

provider "aws" {
  region              = var.region
  allowed_account_ids = [var.account_id]

  default_tags {
    tags = {
      Project   = var.project
      Owner     = "data"
      ManagedBy = "terraform"
      Stack     = "fieldshift-data"
    }
  }
}
