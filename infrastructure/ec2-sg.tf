resource "aws_security_group" "ec2_sg" {
  name        = "project-aws-private-ec2-sg"
  description = "Allow app traffic only from ALB and outbound internet via NAT"
  vpc_id      = module.my-network-stack.vpc_id

  tags = {
    Name        = "project-aws-private-ec2-sg"
    Terraform   = "true"
    Environment = "dev"
  }
}

# EC2 ingress: app port from ALB security group
resource "aws_security_group_rule" "ec2_ingress_from_alb" {
  type                     = "ingress"
  security_group_id        = aws_security_group.ec2_sg.id
  from_port                = 8080
  to_port                  = 8080
  protocol                 = "tcp"
  source_security_group_id = aws_security_group.alb_sg.id
  description              = "Allow app traffic from ALB security group"
}

# EC2 egress: all outbound traffic (updates/dependencies via NAT)
resource "aws_security_group_rule" "ec2_egress_all" {
  type              = "egress"
  security_group_id = aws_security_group.ec2_sg.id
  from_port         = 0
  to_port           = 0
  protocol          = "-1"
  cidr_blocks       = ["0.0.0.0/0"]
  description       = "Allow all outbound traffic (updates, dependencies via NAT)"
}

resource "aws_security_group_rule" "ec2_ingress_icmp_self" {
  type                     = "ingress"
  security_group_id        = aws_security_group.ec2_sg.id
  from_port                = -1
  to_port                  = -1
  protocol                 = "icmp"
  source_security_group_id = aws_security_group.ec2_sg.id
  description              = "Allow ICMP ping between private EC2 nodes"
}