# Operations

How to run the PDAM Web GIS on a PDAM server or a VPS. Every command runs from the repo root on the server. `just --list` shows all recipes.

The stack is four Compose services: `db` (PostGIS), `api` (Django), `proxy` (Caddy: TLS and the web app) and `backup` (nightly dumps). It runs on one server with no HA, and planned downtime is acceptable.

## Install

1. Install Docker Engine with the Compose plugin, `just`, `git` and `uv` (for the test suites only).
2. Clone the repo and check out the release tag you are installing.
3. Run `just up` once. It copies `deploy/.env.example` to `deploy/.env`. Stop it with `just down`.
4. Edit `deploy/.env`:
   - Set `POSTGRES_PASSWORD` and `DJANGO_SECRET_KEY` to long random values, for example `openssl rand -base64 32`.
   - Set `SITE_ADDRESS` and `DJANGO_ALLOWED_HOSTS` to the name staff type in the browser. Choose the TLS mode (next section).
   - Set `BACKUP_DIR` if the dumps should go somewhere other than `deploy/backups/`.
   - The database is sized for the documented minimum server (4 vCPU, 8 GB RAM): `PG_SHARED_BUFFERS=2GB`, `PG_EFFECTIVE_CACHE_SIZE=6GB`, `PG_WORK_MEM=32MB`, `PG_MAINTENANCE_WORK_MEM=512MB` by default. On a bigger server, set them to about ¼, ¾, the same and 1/16 of its RAM. The db container gets 1 GB of `/dev/shm` for parallel queries (`deploy/compose.yaml`).
5. Run `just up`. It waits until every service is healthy.
6. Create the first Admin:
   ```sh
   docker compose --project-directory deploy -f deploy/compose.yaml exec \
       -e PDAM_USER_PASSWORD='<at least 10 characters>' api python manage.py ensure_user <username> admin
   ```
   Then create the other users in `/admin/`.

Do not run `just dev-seed` on a real install. It creates demo users with a known password.

## TLS modes

TLS is always on. `TLS` in `deploy/.env` is the one switch:

| `TLS=` | When | Requirements |
|---|---|---|
| `internal` | LAN installs with no public DNS name | None. Caddy runs its own CA. Install its root certificate on every staff PC (below). |
| an e-mail address | The server has a public DNS name | `SITE_ADDRESS` is that name, the DNS record points at the server, and ports 80 and 443 are reachable from the internet. Set `HTTP_PORT=80` and `HTTPS_PORT=443`. Let's Encrypt renews the certificate automatically. |

After changing `TLS` or `SITE_ADDRESS`, run `just up`.

### Installing the internal root CA on staff PCs

With `TLS=internal`, browsers warn until they trust Caddy's root certificate. Copy it out once:

```sh
docker compose --project-directory deploy -f deploy/compose.yaml \
    cp proxy:/data/caddy/pki/authorities/local/root.crt ./pdam-root-ca.crt
```

- **Windows** (Chrome, Edge): as administrator, `certutil -addstore -f ROOT pdam-root-ca.crt`, or push it through Group Policy (Trusted Root Certification Authorities). In Firefox, set `security.enterprise_roots.enabled` to `true` in `about:config`, or import the file under Settings → Certificates.
- **Linux**: copy it to `/usr/local/share/ca-certificates/pdam-root-ca.crt` and run `sudo update-ca-certificates`.
- **macOS**: open it in Keychain Access, add it to System, and set it to "Always Trust".

The root lives in the `caddy-data` volume and stays the same across restarts and upgrades. If that volume is deleted, Caddy makes a new root, and every PC needs the new file.

## Application logins

- Passwords need at least 10 characters. There is no forced rotation, no MFA and no e-mail reset. An Admin resets passwords in `/admin/`.
- After 5 failed sign-ins, that username is locked **from that PC's address** for 15 minutes. Tries during the lock do not extend it. To lift a lock early, an Admin deletes the entry under *Axes → Access attempts* in `/admin/`.
- A session ends after 8 hours without activity, or 12 hours after sign-in at the latest.

## DB access for QGIS and DBeaver

By default the db port is **not published**. Only the other services can reach PostgreSQL. There are two ways to open it.

### LAN bind (a PDAM server on the office LAN)

In `deploy/.env`, set:

```sh
DB_BIND=192.168.1.10        # this server's LAN address, never 0.0.0.0 on a server with a public interface
DB_LAN_CIDR=192.168.1.0/24  # the LAN range that may connect
# DB_PORT=5432
```

Then run `just up`. Setting `DB_BIND` is what makes the justfile add `compose.db-port.yaml`. The port is then published on that address only. `pg_hba.conf` is regenerated at every db start. It accepts TCP logins only from `DB_LAN_CIDR`, the stack's own Docker network and loopback, and only with `scram-sha-256`. To close the port again, remove `DB_BIND` and run `just up`.

### SSH tunnel (a VPS, or any server without a LAN)

Publish the port on the server's loopback only, and reach it through SSH:

```sh
# deploy/.env on the server, then `just up`:
DB_BIND=127.0.0.1

# On your PC: forward local port 15432 to it.
ssh -N -L 15432:127.0.0.1:5432 user@server
```

Then point QGIS at `localhost:15432`. Leave `DB_LAN_CIDR` unset. On a VPS, never set `DB_BIND` to a public address.

### DB logins

Each person who edits from QGIS/DBeaver gets their own DB login. Its name **equals their Django username**, so Edit History shows the same actor whichever client made the change. Edits made this way are labelled operation `direct`.

```sh
just db-user add budi editor   # or viewer; prints a random password once: hand it over, it is not stored
just db-user drop budi         # ends budi's open DB sessions and removes the login
```

`add` refuses a name that has no Django user, so create the user in `/admin/` first. `drop` only removes logins that `add` made. An editor login can write the network tables only through the same triggers and rules as the web app. A viewer login can only read.

When someone leaves, remove both: `just db-user drop <username>`, and deactivate the user in `/admin/`.

## Backups

The `backup` service runs `pg_dump -Fc` every night at `BACKUP_TIME` (server time, `TZ`) into `BACKUP_DIR` on the host. Each backup is two files:

- `pdam-YYYY-MM-DD-HHMMSS.dump`: the database.
- `pdam-YYYY-MM-DD-HHMMSS.roles.sql`: the cluster roles. It holds the DB logins' password hashes, so keep it as safe as the dump.

**Retention:** the newest dump of each of the last 7 days, the last 4 ISO weeks and the last 12 months is kept, and every other `pdam-*` dump is deleted after each run. Files with other names are never touched, so name a dump you want to keep differently (`before-migration.dump`). The same run deletes `export_log` rows older than 2 years.

`just backup` takes one now. The service is *unhealthy* in `docker compose ps` when the newest dump is more than 26 hours old. If it starts with no dump from the last day, it takes one at once.

### The off-server copy is your job

Backups on the same disk do not survive a disk failure, theft or ransomware. Copy `BACKUP_DIR` to another machine at least weekly, ideally nightly after `BACKUP_TIME`. For example, run this from the other machine:

```sh
rsync -a --delete server:/path/to/repo/deploy/backups/ /srv/pdam-backups/
```

Keep at least one copy offline or on storage the server cannot delete.

## Restore

`just restore <file> [database]` restores a dump, and its `.roles.sql` if one sits next to it, into an **empty** database. It refuses a database that already has tables. The restore is all or nothing.

### Rebuilding the live database (disaster recovery)

```sh
just down
docker volume rm pdam_db-data                         # the old data is gone after this
docker compose --project-directory deploy -f deploy/compose.yaml up -d --wait db
just restore /srv/pdam-backups/pdam-2026-12-20-010000.dump
just up
```

Roles that are missing on the new cluster (`network_editor`, `network_viewer`, the loader and the DB logins) are recreated from the `.roles.sql` file. The superuser keeps the password from `deploy/.env`.

### Quarterly restore drill

Once a quarter, prove that a backup restores, without touching the live database:

```sh
just restore deploy/backups/<latest>.dump restore_drill
docker compose --project-directory deploy -f deploy/compose.yaml exec db \
    psql -U pdam -d restore_drill -c "SELECT count(*) FROM network.zones"
docker compose --project-directory deploy -f deploy/compose.yaml exec db \
    psql -U pdam -c "DROP DATABASE restore_drill WITH (FORCE)"
```

Compare the counts with the live database, and with the Validation Report once it exists. Write down the date and the result. `just test` runs the same check automatically (`deploy/tests/stack/test_backup_restore.py`).

## Loading the network data

The network and its Customers enter through one command, from a GeoPackage that meets the Staging Contract (`db/STAGING_CONTRACT.md`). A PDAM's own data is mapped to the contract first, in QGIS Desktop or with `ogr2ogr`.

```sh
just fetch-data                    # the synthetic Karawaci dataset, to generator/out/karawaci.gpkg
just load-data                     # or: just load-data path/to/file.gpkg
just load-data --replace <file>    # replace everything that is loaded now
```

- `just load-data` refuses if the network already has data (`NETWORK_NOT_EMPTY`).
- `--replace` asks you to type `replace`, takes a backup (`just backup`), then replaces every Zone, Node, Pipe and Customer **and the whole Edit History** in one transaction. To undo it, restore that backup (see *Rebuilding the live database*).
- The Load is one transaction: the first rule violation aborts it, prints its rule code and the staging row (`staging.<table> fid <n> (<code>)`), and nothing changes. The rows stay in schema `staging` for inspection. Fix the file and run it again.
- After it commits, it prints the feature count per table (and the Validation Report findings per check, once that exists). Karawaci takes well under the 5-minute target.

## Upgrade

```sh
git fetch --tags && git checkout <new release tag>
just upgrade
```

`just upgrade` takes a backup first, then rebuilds the images on fresh base images and restarts the stack. On start, the `api` applies the database migrations (dbmate, then Django). If the upgrade goes wrong, check out the previous tag and restore the backup it just took (see *Rebuilding the live database*).

## Logs and health

- Every service logs to Docker stdout, rotated by Docker (`json-file`, 5 × 10 MB per service). Read them with `docker compose --project-directory deploy -f deploy/compose.yaml logs <service>`.
- `/healthz` reports the API and the DB. `docker compose ps` shows each service's health. There is no monitoring stack.

## Personal data (UU PDP 27/2022)

Customer records hold personal data: names, addresses and meter details. **Every role, Viewer included, can export them** (GeoPackage/XLSX). That is why every export is written to `export_log`: who, when, which layers or table, scope, filters and row counts. Only Admins can read it, in `/admin/`; the DB logins (`just db-user`, QGIS/DBeaver) cannot. Rows are kept 2 years and then purged automatically. Treat dumps and their off-server copies as personal data too: restrict access to them, and delete copies that are no longer needed.
