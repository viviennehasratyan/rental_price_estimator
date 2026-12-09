module "my-network-stack" {
  source = "terraform-aws-modules/vpc/aws"

  name = "project-aws-vpc"
  cidr = "172.20.0.0/16"

#   azs             = [data.aws_availability_zones.my-az.names[2]]
  azs             = ["eu-north-1a", "eu-north-1b"]
  private_subnets = ["172.20.0.0/24", "172.20.1.0/24"]
  public_subnets  = ["172.20.2.0/24", "172.20.3.0/24"]

  enable_nat_gateway = true
  
  tags = {
    Terraform = "true"
    Environment = "dev"
  }
}