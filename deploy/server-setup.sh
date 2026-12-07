#!/usr/bin/env bash
# One-time setup for a fresh Ubuntu server (e.g. a free Google Cloud e2-micro).
# Installs Docker Engine + the compose plugin and adds 2 GB of swap, because
# 1 GB of RAM is not enough to build the images. Safe to run again.
#
#   bash deploy/server-setup.sh     # then log out and back in
set -euo pipefail

# --- Swap --------------------------------------------------------------------
if ! swapon --show | grep -q /swapfile; then
  echo "Creating a 2 GB swapfile..."
  sudo fallocate -l 2G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
fi

# --- Docker (official apt repository) ----------------------------------------
if ! command -v docker >/dev/null 2>&1; then
  echo "Installing Docker..."
  sudo apt-get update
  sudo apt-get install -y ca-certificates curl
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  sudo chmod a+r /etc/apt/keyrings/docker.asc
  . /etc/os-release
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" |
    sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
sudo systemctl enable --now docker

# Run docker without sudo (takes effect after logging out and back in).
if ! id -nG "$USER" | grep -qw docker; then
  sudo usermod -aG docker "$USER"
  echo "Added $USER to the docker group: log out and back in before using docker."
fi

docker --version || true
echo "Done. Next: create .env, then"
echo "  docker compose -f compose.yaml -f compose.prod.yaml up -d --build"
