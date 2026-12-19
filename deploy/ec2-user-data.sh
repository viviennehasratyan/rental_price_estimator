#!/bin/bash
# Suggested EC2 user data (Amazon Linux 2023) for both app instances.
# Installs Docker + Compose, adds swap (t3.micro has 1 GB RAM, the image
# builds need more), and clones the repository. Secrets are NOT set here:
# create /opt/rentscope/.env by hand (see deploy/AWS_DEPLOYMENT.md).
set -euxo pipefail

REPO_URL="https://github.com/viviennehasratyan/rental_price_estimator.git"
BRANCH="${RENTSCOPE_BRANCH:-dev}"

dnf install -y docker git
systemctl enable --now docker
usermod -aG docker ec2-user

mkdir -p /usr/local/lib/docker/cli-plugins
curl -fsSL "https://github.com/docker/compose/releases/latest/download/docker-compose-linux-x86_64" \
  -o /usr/local/lib/docker/cli-plugins/docker-compose
chmod +x /usr/local/lib/docker/cli-plugins/docker-compose
# buildx is needed by "compose build" on newer Compose versions
curl -fsSL "https://github.com/docker/buildx/releases/download/v0.19.3/buildx-v0.19.3.linux-amd64" \
  -o /usr/local/lib/docker/cli-plugins/docker-buildx
chmod +x /usr/local/lib/docker/cli-plugins/docker-buildx

if [ ! -f /swapfile ]; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  echo "/swapfile swap swap defaults 0 0" >> /etc/fstab
fi

if [ ! -d /opt/rentscope/.git ]; then
  git clone --branch "$BRANCH" "$REPO_URL" /opt/rentscope
fi
chown -R ec2-user:ec2-user /opt/rentscope
