variable "cidr-ip" {
  type = string
  default = "172.20.0.0/16"
}

variable "public-subnet-ip-1" {
  type = string
  default = "172.20.2.0/24"
}

variable "public-subnet-ip-2" {
  type = string
  default = "172.20.3.0/24"
}

variable "private-subnet-ip-1" {
  type = string
  default = "172.20.0.0/24"
}

variable "private-subnet-ip-2" {
  type = string
  default = "172.20.1.0/24"
}

variable "az-1" {
  type = string
  default = "eu-north-1a"
}

variable "az-2" {
  type = string
  default = "eu-north-1b"
}

variable "db_name" {
  type        = string
  description = "Initial database name"
  default     = "rental_estimator"
}

# variable "db_username" {
#   type        = string
#   description = "Master database username"
#   default     = "postgres_admin"
# }

# variable "db_password" {
#   type        = string
#   description = "Master database password (pass via TF_VAR_db_password)"
#   sensitive   = true
# }