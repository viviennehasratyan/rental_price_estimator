terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.75.0"
    }
  }
  backend "s3" {
    bucket = "projects5-state-bucket"
    key    = "terraform.tfstate"
    region = "eu-north-1"
  }
}

provider "aws" {
  region     = "eu-north-1"
}