resource "aws_lb" "app" {
  name               = "project-aws-alb"
  internal           = false
  load_balancer_type = "application"
  security_groups    = [aws_security_group.alb_sg.id]
  subnets            = module.my-network-stack.public_subnets

  tags = {
    Name        = "project-aws-alb"
    Terraform   = "true"
    Environment = "dev"
  }
}

resource "aws_lb_target_group" "app_tg" {
  name        = "project-aws-app-tg"
  port        = 8080
  protocol    = "HTTP"
  vpc_id      = module.my-network-stack.vpc_id
  target_type = "instance"

  health_check {
    enabled             = true
    path                = "/"
    protocol            = "HTTP"
    port                = "traffic-port"
    healthy_threshold   = 2
    unhealthy_threshold = 3
    interval            = 15
    timeout             = 5
    matcher             = "200-399"
  }

  tags = {
    Name        = "project-aws-app-tg"
    Terraform   = "true"
    Environment = "dev"
  }
}

resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.app.arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.app_tg.arn
  }
}

resource "aws_lb_target_group_attachment" "primary_az_a" {
  target_group_arn = aws_lb_target_group.app_tg.arn
  target_id        = aws_instance.app_primary_a.id
  port             = 8080
}

resource "aws_lb_target_group_attachment" "failover_az_b" {
  target_group_arn = aws_lb_target_group.app_tg.arn
  target_id        = aws_instance.app_failover_b.id
  port             = 8080
}
