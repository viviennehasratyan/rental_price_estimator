terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.75.0"
    }
  }
  backend "s3" {
    bucket = "projects5-state-bucket"
    key    = "rental-price-estimator/env"
    region = "eu-north-1"
    use_lockfile = true
    encrypt = true
  }
}

provider "aws" {
  region     = "eu-north-1"
}