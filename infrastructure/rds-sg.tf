resource "aws_security_group" "rds_postgres" {
  name        = "project-aws-rds-postgres-sg"
  description = "Allow PostgreSQL 5432 from private EC2 instances"
  vpc_id      = module.my-network-stack.vpc_id

  # Replace aws_security_group.ec2_app.id with your actual EC2 security group resource
  ingress {
    description     = "PostgreSQL from EC2 app instances"
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [aws_security_group.ec2_sg.id]
  }

  egress {
    description = "Allow outbound traffic"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name        = "project-aws-rds-postgres-sg"
    Terraform   = "true"
    Environment = "dev"
  }
}