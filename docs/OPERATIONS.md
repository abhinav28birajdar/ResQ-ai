# Operating the local exercise

Run the application on loopback using fictional data. Only the disposable test runner allows fixture selectors. Follow [local access setup](ACCOUNTS.md) for staff enrollment. Do not expose development services publicly.

## Configuration reference

Use separate environments and data directories. The launcher inherits shell variables. It does not source .env.example. [Startup validation](../services/api/settings.py) runs before opening SQL connections. Values beginning with NEXT_PUBLIC_ and EXPO_PUBLIC_ ship to clients. Do not put credentials in them.

| Setting | Behavior |
|---|---|
| RESQ_ENV, RESQ_DATA | development or test for local work. Staging and production need HTTPS, PostgreSQL, a separately installed secret.key and private object storage. Keep each environment's data directory and encryption key private. |
| RESQ_WEB_PORT, RESQ_API_PORT | Preferred loopback ports. The launcher sets RESQ_ORIGIN to the browser origin and RESQ_API to the internal API origin. No paths or credentials belong in either origin. |
| RESQ_HOSTED | Only the disposable preview runner sets this to 1. The drill rejects cloud identity, external database, private storage and routine push credentials. Its private port is RESQ_PRIVATE_PORT. The web port is PORT. |
| RESQ_DATABASE_URL | Protected PostgreSQL URL for SQLAlchemy with psycopg. Omit to use local SQLite. |
| RESQ_OFFLINE, RESQ_POLL_SECONDS | 1 disables live retrieval. The default polling period is 600 seconds with a 300 second floor. Feed URLs and coverage are reviewed in services/intelligence/feeds.py. The enabled regions are Pune, Mumbai and Nagpur. |
| RESQ_FIREBASE_PROJECT, GOOGLE_APPLICATION_CREDENTIALS | Dedicated project ID and optional protected server credential file reference. Prefer managed application default credentials. Never place the file under the repository. For local emulation only, use a demo- ID and paired FIREBASE_AUTH_EMULATOR_HOST and FIRESTORE_EMULATOR_HOST loopback addresses. |
| RESQ_APP_CHECK, RESQ_ROUTINE_TEST_HANDLE | Set App Check to required only after enrolling clients. A routine provider send requires the exact approved test installation handle and separate consent. Leave unset by default. Emergency delivery has no public transport. |
| NEXT_PUBLIC_FIREBASE_PROJECT, NEXT_PUBLIC_FIREBASE_APP_ID, NEXT_PUBLIC_FIREBASE_API_KEY, NEXT_PUBLIC_FIREBASE_SENDER | Matching web registration details for a single environment. Restrict client keys at the provider. NEXT_PUBLIC_APP_CHECK_SITE selects the attestation site. NEXT_PUBLIC_FIREBASE_VAPID holds only the public Web Push key. |
| RESQ_OIDC_ISSUER, RESQ_OIDC_CLIENT, RESQ_OIDC_JWKS | Configure together for the intended issuer, audience and HTTPS key endpoint. |
| EXPO_PUBLIC_RESQ_API, EXPO_PUBLIC_FIREBASE, EXPO_PUBLIC_MAPS_ANDROID | Full API prefix ending in /api/v1, native provider build switch and optional Android maps key. APNs credentials stay in provider settings. See [mobile builds](RELEASE.md). |
| RESQ_S3_ENDPOINT, RESQ_S3_REGION, RESQ_S3_BUCKET, RESQ_S3_ACCESS_KEY, RESQ_S3_SECRET_KEY | Dedicated private object store. Use HTTPS except in loopback exercises. Supply credentials through the service environment. The default local profile stores encrypted evidence in SQL. |
| RESQ_RESEARCH, RESQ_DAMAGE | Absolute paths to reviewed historical research and infrastructure outputs visible to Next. Never point at the training dataset or private files. |
| RESQ_VOICE_DIR, RESQ_VOICE_PYTHON | Local speech model directory and isolated interpreter. If unavailable, review the original submission manually. |

Hosted session limits and idle retention are defined in services/api/preview.py. The request size cap is in services/api/main.py. Changing policies, adding regions or enabling public warning transports requires review beyond setting an environment variable.

## Development environment

Run from the project root. Paths with spaces work. The examples below use PowerShell and project Python 3.12. For POSIX use `.venv/bin/python` in place of `.venv\Scripts\python.exe`. Use the main launcher for everyday use. To isolate an issue, run migration once and start each long-running command in a separate terminal.

```powershell
.venv\Scripts\python.exe -m services.api.migrate
.venv\Scripts\python.exe -m uvicorn services.api.main:app --host 127.0.0.1 --port 8181 --no-access-log --no-proxy-headers
.venv\Scripts\python.exe -m services.worker
npm --prefix apps/web run start -- --hostname 127.0.0.1 --port 3000
```

The last command requires a successful web build. Stop these foreground commands with Ctrl+C in their own terminals. The regular launcher uses `python scripts/resq.py down`. It allows up to 165 seconds for a worker to finish its current bounded inference before terminating any remaining child. `python -m services.api.seed` using the project interpreter adds a small, explicitly labeled exercise inventory only once per relief team. Migration creates the empty role workspaces. It never seeds citizen reports or public alerts.

| Setting | Default and use |
|---|---|
| RESQ_ENV | development. The API accepts only development and test. Test disables the local HTTP quota. |
| RESQ_DATA | .local relative to the root process. Set a dedicated absolute directory for each installation. The API and worker must agree. |
| RESQ_DATABASE_URL | Unset selects SQLite with WAL, foreign keys and serialized writes. For isolated PostGIS use a SQLAlchemy postgresql+psycopg URL with a dedicated login. Never print a live URL. |
| RESQ_ORIGIN | Exact browser origin for direct API or proxy requests when configured. Default API policy accepts localhost and 127.0.0.1, and the web proxy checks origin on writes. |
| RESQ_API | Next server target, normally http://127.0.0.1:8181. |
| RESQ_API_PORT | Native API port, initially 8181. The runtime connection endpoint advertises the loopback socket only for native services. Compose uses polling. |
| RESQ_RESEARCH, RESQ_DAMAGE | Next server directories for permitted public research products and damage layers. Do not store private data there. |
| RESQ_VOICE_DIR, RESQ_VOICE_PYTHON | Optional local speech model and its separate Python executable. Without these, retain the audio and add a manual transcript correction. |
| RESQ_WEB_PORT | Native or Compose host port, defaults to 3000. |
| RESQ_OFFLINE | Set to 1 to keep public provider fetches offline. Cached records remain marked as stale. This applies to the API. Map tiles are independent browser requests. |

## Monitoring and recovery

Check `GET /api/v1/health` and `GET /api/v1/ready` on the web URL. Health covers the HTTP process. Readiness checks the migration and reference data. For transport diagnostics check the API address directly. `/docs` and `/openapi.json` are on the API process. Each API response carries an X-Request-ID. Structured requests log method, route template, status and latency, excluding report contents and query strings. No third-party crash collector is enabled. Record the request ID, approximate time and sanitized error class for a defect.

- If the local app cannot save, confirm both services use the same data location and inspect free disk space. Retry queued items with the original key. After a 409, review the current decision and reconcile before another mutation.
- The Jobs view shows the most recent 200 regional jobs. A stopped worker leaves observations pending. Restart the worker to reclaim interrupted work after its three-minute lease. Individual inference processes time out after 150 seconds. Three failed attempts end automatic retries. A disabled source or unavailable model requires intervention. Restore that dependency, enable the source if appropriate, then use Retry and enter a reason.
- When a public feed is stale or unavailable, consult its official source directly. The administrator's source switches apply to local report analysis across this exercise. They do not control public feeds. To correct a drill bulletin use the operator's correction flow and supply updated translations. No provider sends external alerts.
- An offline data worker does not block the text reporting path. A blocked microphone, missing voice model or missing GPS still permits text with a manually described location. Use separate notes for corrected transcripts. Original evidence expires after seven days. Record timestamps in UTC.

## Data stewardship and retention

The `secret.key` file is generated for local data on first migration. Losing it makes protected fields and backups unavailable. Put the project data directory on an encrypted volume with single-user permissions and safeguard a separate copy of this key. On Windows the inherited NTFS ACL controls access. Text reports, manual locations, feedback, review notes, analysis, workspace display fields, mutation responses and evidence bytes use application encryption. Exact numeric coordinates, operational state, stock counts, source status, timestamps, alert text and audit metadata remain queryable. Limit notes to non-sensitive drill information. Keep diagnostic logs and the development key out of version control and build images.

The worker deletes expired media content and derived media analyses every ten minutes. Read permission ends at expiry even if cleanup is delayed. Feedback, receipts for retry deduplication and inbox entries age out after 30 days. Closed reports inactive for 30 days are scrubbed, as are citizen reports on workspace deletion. Content and coordinates are removed while opaque workflow IDs, evidence of prior changes, financial or stock movements and moderation decisions may remain. Active reports remain available for review. Consent withdrawal updates existing feedback permissions. No automated research export reads reports or feedback. Deletion does not reach previous backups or other browser profiles. Apply the same retention policy to backups and avoid bringing erased information back during recovery.

## Backup and restore

The default SQLite command creates a consistent online snapshot, validates integrity and foreign keys, then encrypts it using AES-GCM with a per-backup HKDF-derived key. Keep the original data key separately. Both commands refuse to overwrite their destination. Never use a shared folder for either file. The example uses fresh paths under the project's ignored local directory. Choose new names on subsequent runs.

```powershell
.venv\Scripts\python.exe -m services.api.backup create .local/drill-01.rq
.venv\Scripts\python.exe -m services.api.backup restore .local/drill-01.rq .local/restored-01
```

Restore reads the original key from RESQ_DATA and authenticates the archive before opening its contents as SQLite. The new directory receives a copy of that key. Stop the original stack before switching RESQ_DATA to the restored directory. Verify /ready, inspect a known exercise report, check evidence, and reconcile newer deletions and approvals. To roll back an upgrade, select the earlier code and its matching restored data directory. Never run two worker versions on a shared database. For PostGIS, use PostgreSQL-native version-matched dump and restore on a private database, including all exercise rows via its backup role, and independently encrypt the export and preserve the field key. No PostgreSQL backup automation is included.

## Containers and release checks

For hosts with Docker Engine and Compose v2, first run `docker compose config --quiet`, then `docker compose build` and `docker compose up -d --wait`. Open http://127.0.0.1:3000. Check `docker compose ps -a` and `docker compose logs --tail 50 api worker`. Stop with `docker compose down` to keep the dedicated volume. Never add a volume deletion flag to this command. The database and key are in the project-specific drill-data volume. Containers do not reuse the native .local database. The web container reads only published research files mounted read-only. The migration and worker have no network. Voice weights are optional and excluded from the image.

The [Compose dependency rules](https://docs.docker.com/compose/how-tos/startup-order/) gate API startup on the completed migration and web and worker startup on readiness. CI builds both containers, checks the service and launches a disposable [PostGIS 18-3.7 image](https://github.com/postgis/docker-postgis) for row isolation and geometry tests. It uses an unprivileged, one-run role. Run the equivalent test only against a fresh database named resq_ci with the PostGIS extension installed and RESQ_TEST_POSTGIS pointing to an ordinary schema-creating database login. That test never resets an existing migration.

The release workflow has read-only repository access. After manual confirmation on master it runs checks, then packages the images and checksums for a seven-day CI artifact. Configure [required reviewers on the local-exercise-review environment](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments) before use. Feature availability depends on repository and plan. The typed confirmation remains required. A successful check run does not publish these images or deploy a service. See [the evidence ledger](STATUS.md) for observed runs. Documentation links reviewed 2026-12-19 UTC.

Before upgrading, back up data and keys separately, verify migrations twice and repeat acceptance tests. Use the [isolated demo configuration](RELEASE.md) for a public exercise.

## Optional Windows PostGIS verification

This route runs an isolated database test with no system service, administrator account or Docker daemon. It leaves the portable test binaries under the ignored .local directory. It never touches the application database. The test harness checks the archives before extraction, selects a free loopback port, generates random database credentials, initializes a private database cluster, runs the test as a non-superuser and stops only its own cluster in a finally block. Allow several minutes on a slow disk for synchronized database creation and shutdown. The extension uses the [OSGeo Windows distribution](https://download.osgeo.org/postgis/windows/pg18/), [embedded PostgreSQL wheel](https://pypi.org/project/embedded-postgres/18.6.2/) and [MSYS2 nghttp2 runtime](https://packages.msys2.org/packages/mingw-w64-x86_64-nghttp2). Keep the licenses supplied with the local kit. No kit binaries are included in the web release.

The three setup commands apply only to a fresh kit. If the archives and wheel are already installed, run just the final line. A signed-off deployment would need its own supported server packages and maintenance procedures.

```powershell
.venv\Scripts\python.exe -m pip install --no-deps --only-binary=:all: --target .local/pg-kit embedded-postgres==18.6.2
Invoke-WebRequest -Uri https://download.osgeo.org/postgis/windows/pg18/postgis-bundle-pg18-3.7.0x64.zip -OutFile .local/pg18-extension.zip
Invoke-WebRequest -Uri https://repo.msys2.org/mingw/mingw64/mingw-w64-x86_64-nghttp2-1.71.0-1-any.pkg.tar.zst -OutFile .local/pg18-nghttp2.tar.zst
.venv\Scripts\python.exe infra/postgis_check.py
```
