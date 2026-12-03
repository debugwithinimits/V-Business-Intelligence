# Backup, Integrity & Recovery Guide

## 1. Crash-Safe Database Configuration
- SQLite (`database/vbi.db`) runs in `WAL` (Write-Ahead Logging) mode with `PRAGMA synchronous=NORMAL` to prevent database corruption during unexpected restarts.
- `scripts/launch.sh` runs `PRAGMA integrity_check` automatically before starting the server.

## 2. One-Click Commands
- **Start**: `./scripts/launch.sh`
- **Diagnose**: `./scripts/diagnose.sh`
- **Backup**: `./scripts/backup.sh` (creates a timestamped `.tar.gz` in `backups/`)
- **Shut Down**: `./scripts/stop.sh` (stops `uvicorn` and unloads Ollama models from unified memory)

## 3. Recovery Procedure
If `database/vbi.db` or `database/chroma/` is ever damaged:
1. Run `./scripts/stop.sh`.
2. Restore the latest archive from `backups/`:
   ```bash
   cd ~/V-Business-Intelligence
   tar -xzf backups/vbi_backup_YYYYMMDD_HHMMSS.tar.gz
   ```
3. Run `./scripts/diagnose.sh` to confirm `PRAGMA integrity_check=ok` and ChromaDB chunk count.
4. Start normally with `./scripts/launch.sh`.
