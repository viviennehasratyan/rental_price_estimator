resource "aws_security_group" "alb_sg" {
  name        = "project-aws-alb-sg"
  description = "Allow HTTP traffic to the Application Load Balancer"
  vpc_id      = module.my-network-stack.vpc_id

  tags = {
    Name        = "project-aws-alb-sg"
    Terraform   = "true"
    Environment = "dev"
  }
}

# ALB ingress: HTTP from anywhere
resource "aws_security_group_rule" "alb_ingress_http" {
  type              = "ingress"
  security_group_id = aws_security_group.alb_sg.id
  from_port         = 80
  to_port           = 80
  protocol          = "tcp"
  cidr_blocks       = ["0.0.0.0/0"]
  description       = "Allow HTTP from anywhere"
}

# ALB egress: app port to EC2 security group
resource "aws_security_group_rule" "alb_egress_to_ec2" {
  type                     = "egress"
  security_group_id        = aws_security_group.alb_sg.id
  from_port                = 8080
  to_port                  = 8080
  protocol                 = "tcp"
  source_security_group_id = aws_security_group.ec2_sg.id
  description              = "Allow traffic to private EC2 instances"
}

