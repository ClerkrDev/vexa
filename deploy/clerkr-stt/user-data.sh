#!/bin/bash
# EC2 user data for Clerkr's EU transcription server. Runs once, on first boot.
# AMI: "Deep Learning Base OSS Nvidia Driver GPU AMI (Ubuntu 24.04)" (NVIDIA driver,
# Docker and the NVIDIA container toolkit come with it). README.md has the whole set-up.
#
# The token never appears in this file or in the log: it is read from SSM Parameter
# Store (SecureString /clerkr/stt/token) through the instance role, and written only
# to deploy/clerkr-stt/.env (mode 600). After this, Docker's restart policy brings
# the server back on every start (the weekday schedule stops and starts the instance).
set -euo pipefail
exec >>/var/log/clerkr-stt-setup.log 2>&1

STT_DOMAIN="stt.clerkr.ai"     # the DNS name that points at this server's Elastic IP
PARAM="/clerkr/stt/token"
BRANCH="clerkr"

echo "$(date -u +%FT%TZ) clerkr-stt setup start"
IMDS=$(curl -fsS -X PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 300')
REGION=$(curl -fsS -H "X-aws-ec2-metadata-token: $IMDS" http://169.254.169.254/latest/meta-data/placement/region)

nvidia-smi --query-gpu=name,memory.total --format=csv
command -v docker >/dev/null || { echo "docker missing: wrong AMI"; exit 1; }
docker info >/dev/null

STT_TOKEN=$(aws ssm get-parameter --region "$REGION" --name "$PARAM" --with-decryption \
  --query Parameter.Value --output text)
[ "${#STT_TOKEN}" -ge 32 ] || { echo "token in $PARAM is missing or shorter than 32 characters"; exit 1; }

git clone --depth 1 --branch "$BRANCH" https://github.com/ClerkrDev/vexa.git /opt/vexa
cd /opt/vexa/deploy/clerkr-stt
umask 077
printf 'STT_DOMAIN=%s\nSTT_TOKEN=%s\n' "$STT_DOMAIN" "$STT_TOKEN" > .env
unset STT_TOKEN

docker compose up -d --build
echo "$(date -u +%FT%TZ) clerkr-stt setup done; models load in a few minutes"
