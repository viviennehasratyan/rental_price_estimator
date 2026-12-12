locals {
  db-user = "postgres_admin"
  # For real/shared environments, consider passing a secret via TF_VAR_... or AWS Secrets Manager
  # rather than committing a plaintext password in .tf files.
  db-pass = "ChangeMe123!"
}