#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
STAMP=$(date +"%Y%m%d_%H%M%S")
DEST="backups/vbi_backup_${STAMP}.tar.gz"

tar -czf "$DEST" \
  database \
  knowledge_library \
  datasets \
  outputs \
  nec/cases.json \
  core/config.py \
  requirements.txt \
  pyproject.toml \
  scripts \
  docs

# Verify archive integrity
tar -tzf "$DEST" >/dev/null
SIZE=$(du -h "$DEST" | cut -f1)
echo "Backup created and verified ($SIZE): $DEST"
