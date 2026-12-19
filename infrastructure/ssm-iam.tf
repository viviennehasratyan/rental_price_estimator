# SSM is a service of AWS (AWS Systems Manager), that enables ssh functionality on private nodes without using 
# actual ssh via port 22 and .pem files and also without using one jump/bastion node

resource "aws_iam_role" "ec2_ssm" {
  name = "project-aws-ec2-ssm-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          Service = "ec2.amazonaws.com"
        }
        Action = "sts:AssumeRole"
      }
    ]
  })

  tags = {
    Name        = "project-aws-ec2-ssm-role"
    Terraform   = "true"
    Environment = "dev"
  }
}

resource "aws_iam_role_policy_attachment" "ec2_ssm_core" {
  role       = aws_iam_role.ec2_ssm.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "ec2_ssm" {
  name = "project-aws-ec2-ssm-profile"
  role = aws_iam_role.ec2_ssm.name

  tags = {
    Name        = "project-aws-ec2-ssm-profile"
    Terraform   = "true"
    Environment = "dev"
  }
}

resource "aws_iam_role_policy" "ec2_read_db_secret" {
  name = "project-aws-read-db-secret"
  role = aws_iam_role.ec2_ssm.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "secretsmanager:GetSecretValue"
        Resource = aws_db_instance.rental_estimator_db.master_user_secret[0].secret_arn
      }
    ]
  })
}