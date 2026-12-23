data "aws_ami" "amazon_linux" {
  most_recent = true
  owners      = ["137112412989"] # Amazon

  filter {
    name   = "name"
    values = ["al2023-ami-2023.*-x86_64"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }

  filter {
    name   = "architecture"
    values = ["x86_64"]
  }
}

resource "aws_iam_role_policy" "ec2_ssm_stage_bucket" {
  name = "project-aws-ec2-ssm-stage-bucket"
  role = aws_iam_role.ec2_ssm.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:DeleteObject",
          "s3:ListBucket",
        ]
        Resource = [
          aws_s3_bucket.ansible_ssm_stage.arn,
          "${aws_s3_bucket.ansible_ssm_stage.arn}/*",
        ]
      }
    ]
  })
}

resource "aws_instance" "app_primary_a" {
  ami                    = data.aws_ami.amazon_linux.id
  instance_type          = "t3.micro"
  subnet_id              = module.my-network-stack.private_subnets[0]
  vpc_security_group_ids = [aws_security_group.ec2_sg.id]
  iam_instance_profile   = aws_iam_instance_profile.ec2_ssm.name

  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }

  tags = {
    Name        = "project-aws-ec2-primary-a"
    AZ          = "eu-north-1a"
    Role        = "primary"
    Terraform   = "true"
    Environment = "dev"
  }
}

resource "aws_instance" "app_failover_b" {
  ami                    = data.aws_ami.amazon_linux.id
  instance_type          = "t3.micro"
  subnet_id              = module.my-network-stack.private_subnets[1]
  vpc_security_group_ids = [aws_security_group.ec2_sg.id]
  iam_instance_profile   = aws_iam_instance_profile.ec2_ssm.name

  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }

  tags = {
    Name        = "project-aws-ec2-failover-b"
    AZ          = "eu-north-1b"
    Role        = "failover"
    Terraform   = "true"
    Environment = "dev"
  }
}