module "my-network-stack" {
  source = "terraform-aws-modules/vpc/aws"
  version = "6.9.0"

  name = "project-aws-vpc"
  cidr = var.cidr-ip

#   azs             = [data.aws_availability_zones.my-az.names[2]]
  azs             = [var.az-1, var.az-2]
  private_subnets = [var.private-subnet-ip-1, var.private-subnet-ip-2]
  public_subnets  = [var.public-subnet-ip-1, var.public-subnet-ip-2]

  enable_nat_gateway = true
  
  tags = {
    Terraform = "true"
    Environment = "dev"
  }
}