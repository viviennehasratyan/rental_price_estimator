output "alb_dns_name" {
  description = "DNS name of the Application Load Balancer"
  value       = aws_lb.app.dns_name
}

output "ec2-primary" {
  description = "Primary EC2 id output"
  value = aws_instance.app_primary_a.id
}

output "ec2-failover" {
  description = "Failover EC2 id output"
  value = aws_instance.app_failover_b.id
}

output "rds_endpoint" {
  value       = aws_db_instance.rental_estimator_db.address
  description = "Private RDS hostname"
}

output "rds_port" {
  value       = aws_db_instance.rental_estimator_db.port
  description = "RDS port"
}

output "rds-az" {
  value = aws_db_instance.rental_estimator_db.availability_zone
}

output "db_secret_arn" {
  value = aws_db_instance.rental_estimator_db.master_user_secret[0].secret_arn
}