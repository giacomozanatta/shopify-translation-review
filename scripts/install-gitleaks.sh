#!/usr/bin/env bash
# Installs the pinned gitleaks for Linux x64 into the given directory.
set -euo pipefail

target=${1:?usage: scripts/install-gitleaks.sh DIRECTORY}
source "$(dirname "$0")/gitleaks.env"

download=$(mktemp -d)
trap 'rm -rf "$download"' EXIT

archive="$download/gitleaks.tar.gz"
curl --fail --silent --show-error --location --retry 3 --output "$archive" \
    "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION}_linux_x64.tar.gz"
echo "$GITLEAKS_SHA256  $archive" | sha256sum --check --strict

tar -xzf "$archive" -C "$download" gitleaks
mkdir -p "$target"
install -m 755 "$download/gitleaks" "$target/gitleaks"
