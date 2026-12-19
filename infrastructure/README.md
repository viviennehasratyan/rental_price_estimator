# Connecting to Private EC2 Instances (AWS SSM Session Manager)

aws ssm start-session --target <your-instance-id> --region eu-north-1

Our application instances (`project-aws-ec2-primary-a` and `project-aws-ec2-failover-b`) run inside **private subnets** with no public IP addresses or open SSH port (`22`). Teammates connect using **AWS Systems Manager (SSM) Session Manager** and the AWS CLI.

## Prerequisites

1. **AWS CLI** installed and configured with credentials that have permission to start SSM sessions in `eu-north-1` (For the required IAM permissions connect with DevOps Engineer).
2. **AWS Session Manager Plugin** installed on your local machine (required on client machines; not needed on the EC2 instances).
3. **EC2 Instance ID** (`i-...`, not a private IP address, 
(ID is outputed when the terraform apply is ran in terminal and you can get it from terminal, otherwise use AWS web-ui to get the ID of Instances)).

## 1. Install the Session Manager Plugin

### macOS'
Using Homebrew:

```bash
brew install --cask session-manager-plugin
#verify
session-manager-plugin
```

### Windows 

Download and run the official AWS Session Manager Plugin installer from the AWS Session Manager Plugin Installation Guide, then open a new terminal or PowerShell window.


