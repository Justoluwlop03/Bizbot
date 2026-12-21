# Backups and restore

## What is backed up

Every night at **02:30** the API saves a copy of the database to `BACKUP_DIR`. That is `/data/backups` inside Docker, or `backend/backups/` locally. The newest 14 copies are kept (`BACKUP_KEEP`).

- **Postgres:** `backup-YYYYMMDD-HHMMSS.dump`, made with `pg_dump -Fc`
- **SQLite:** `backup-YYYYMMDD-HHMMSS.db`, a copy of the database file

**Product photos are not inside these backups.** Photos stored locally live in `/data/media`. If you use S3 or Cloudinary, the photos are already stored safely there.

**Keep a copy off the server.** A backup on the same machine does not survive losing that machine. For example:

```bash
# from your computer, weekly
scp -r root@your-server:/var/lib/docker/volumes/bizbot_appdata/_data ./goldseller-backup
```

Or with Docker:

```bash
docker compose cp api:/data ./goldseller-backup
```

## Restore — Docker/Postgres

```bash
docker compose stop api admin
docker compose cp api:/data/backups ./backups        # or use your off-site copy
docker compose cp ./backups/backup-20261218-023000.dump db:/tmp/restore.dump
docker compose exec db pg_restore -U goldseller -d goldseller --clean --if-exists /tmp/restore.dump
docker compose start api admin
```

## Restore — SQLite (local)

```bash
# stop uvicorn first
cp backend/backups/backup-20261218-023000.db backend/goldseller.db
```

Start the API again afterwards. On startup it runs any newer database migrations automatically.
