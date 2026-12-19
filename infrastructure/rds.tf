resource "aws_db_subnet_group" "rental_db" {
  name       = "project-aws-rds-private-subnets"
  subnet_ids = module.my-network-stack.private_subnets

  tags = {
    Name        = "project-aws-rds-private-subnets"
    Terraform   = "true"
    Environment = "dev"
  }
}


resource "aws_db_instance" "rental_estimator_db" {
  identifier = "rental-estimator-db"

  engine         = "postgres"
  engine_version = "17"
  instance_class = "db.t4g.micro"

  allocated_storage     = 20
  max_allocated_storage = 100
  storage_type          = "gp3"
  storage_encrypted     = true

  db_name  = var.db_name
  username = var.db_username
  manage_master_user_password = true 
  port     = 5432

  db_subnet_group_name   = aws_db_subnet_group.rental_db.name
  vpc_security_group_ids = [aws_security_group.rds_postgres.id]
  publicly_accessible    = false
  multi_az               = false

  backup_retention_period = 1
  skip_final_snapshot     = true
  deletion_protection     = false

  tags = {
    Name        = "rental-estimator-db"
    Terraform   = "true"
    Environment = "dev"
  }
}
