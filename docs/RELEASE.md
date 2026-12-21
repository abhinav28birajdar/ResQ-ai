# Release boundaries

The portable launcher runs the exercise on a local computer. See the [current verification ledger](STATUS.md). An Android or iOS JavaScript export contains application code only. No signing identity or store release is included.

## Render preview

The [public drill](https://resq-ai-drill.onrender.com/) passed HTTPS verification on 21 December 2026 at commit `7a9a3bc`. Confirm its [deployment metadata](https://resq-ai-drill.onrender.com/api/v1/deployment) before running a revision-specific exercise. To verify from a checkout at that revision run `.venv\Scripts\python.exe scripts/preview_check.py https://resq-ai-drill.onrender.com`. The test uses synthetic data only. The first deployment had failed at Node startup. Installing the runtime libraries and checking the exact Docker image under the memory limit resolved it.

The reviewed single-service configuration can also be applied in **New → Web Service → Public Git Repository**. Match the repository, master, Docker runtime, root context, ./infra/render.Dockerfile and /api/v1/ready. Select **Free** explicitly and verify a $0 monthly estimate. Disable Auto-Deploy. The image and its launcher set the isolated demo mode. Never connect an existing database or provide private credentials. The Render image CI job runs the production container with a 512 MB memory cap and checks the UI, revision, worker and database before manual deployment.

[Render dashboard](https://dashboard.render.com/) → New Blueprint → connect the reviewed master revision of this repository and inspect [render.yaml](../render.yaml). Confirm a dedicated workspace, a free web service, no payment and no unrelated resource changes. The Docker build uses Node and Python, launches a private FastAPI on loopback and exposes only Next on the assigned port. Automatic deployment is disabled. Apply only reviewed commits. Use an isolated service name if there is any conflict.

The preview builds a fresh database in temporary storage. A browser receives a Secure HttpOnly random cookie on the home page. The first write clones a migrated template. No remote database, private records, provider credentials, persistent disk, separate worker or Firebase project belongs in this public exercise. Up to 64 temporary sessions are active at once. An idle session is reclaimed after an hour without writes. A restart erases the instance. The worker runs in process and stops during sleep.

Check HTTPS, a clean browser, /api/v1/health, /api/v1/ready and /api/v1/deployment. Match the deployment revision to git rev-parse origin/master and verify a fresh worker heartbeat. Verify restricted operations, two independent sessions, demo reset, forecast timestamps, sources, language switching and Water. The sample acknowledgment is scripted. For a regression, select the prior reviewed successful deploy in the dashboard, then repeat these checks. No prior deploy means suspend a broken preview until repaired.

[Free service limits](https://render.com/docs/free), [workers](https://render.com/docs/background-workers), [Blueprint configuration](https://render.com/docs/blueprint-spec) and [PostgreSQL extensions](https://render.com/docs/postgresql-extensions) affect the deployment. A free sleeping instance is unsuitable for continuous monitoring. Production would require a separately reviewed budget for an always-on API and web service, workers, storage, database, egress and alert provider. No paid plan is authorized.

### Review-gated updates

After creating the dedicated free demo, protect the GitHub environment `resq-render-demo` with required reviewers and a master-only branch policy. Set environment variables `RESQ_RENDER_SERVICE` (the approved service ID) and `RESQ_RENDER_URL` (its HTTPS onrender.com origin without a trailing slash). Store the private [Render deploy hook](https://render.com/docs/deploy-hooks) as the environment secret `RESQ_RENDER_HOOK`. Never expose the URL in command arguments, screenshots or logs.

Dispatch **Deploy reviewed Render drill** only for the reviewed full master SHA. The job checks the repository, branch, revision and service URL, runs the reusable checks, requests a deploy pinned to that SHA and waits for the deployment and heartbeat. A fresh Chrome exercise checks session and role isolation. The workflow does not create infrastructure or manage costs. A guard test exercises validation only. An actual hosted test is still required.

### Always-on cost estimate

The [compute price table](https://render.com/pricing) and [database example](https://render.com/hosting/postgresql) were checked on 20 December 2026. Using the entry paid compute rate as a planning assumption for each process gives the following monthly estimate in USD.

| Component | Estimate |
|---|---:|
| Web | $7 |
| FastAPI | $7 |
| Independent scheduler and worker | $7 |
| PostgreSQL compute | $6 |
| 5 GB PostgreSQL storage | $1.50 |
| Subtotal | $28.50 |

This is a lower-bound planning example. It excludes object storage, outbound transfer, tax, monitoring, backup exports, notification providers and additional memory for inference. Confirm the actual worker and instance choices in the account before purchase. No paid resources have been ordered. Keep model training off these small instances.

### Private evidence storage

A local exercise defaults to authenticated encryption in the SQL media table. For an S3-compatible service create a dedicated private bucket without public access, replication or object versions. Require HTTPS except on development loopback. Install only a bucket-scoped identity with get, put and delete permissions for the evidence prefix. Inject RESQ_S3_ENDPOINT, RESQ_S3_BUCKET, RESQ_S3_REGION, RESQ_S3_ACCESS_KEY and RESQ_S3_SECRET_KEY from a secret manager in the API and worker. Both processes must use the same bucket, region and protected database key. Never put these credentials into a client. Restart both after rotating credentials. Staging and production require complete object store configuration. Public sample mode refuses this integration.

Each upload uses a random path and a fresh encryption key wrapped in the private database. Authorization and expiry are checked before reads. Legacy encrypted SQL attachments remain readable. Removing the media row destroys access in the active database and queues deletion of the encrypted object. Inspect the media_purge table for backlog. Workers process batches of five during maintenance. Configure bucket lifecycle expiry to cover uploads interrupted between the object write and SQL commit. Align that limit with evidence retention and confirm deletion in the store. Protect database backups and bucket snapshots separately and honor deletion records before reopening a restore. The SQLite snapshot command alone cannot restore external objects.

For a disposable contract test, point RESQ_TEST_RCLONE to a checksum-verified [rclone executable](https://rclone.org/downloads/) and run `python -m pytest tests/test_objects.py` in the server environment. It starts [serve s3](https://rclone.org/commands/rclone_serve_s3/) against a private temporary directory on loopback and checks anonymous denial, encrypted upload, deduplication, scoped access and deletion. It never requires a cloud bucket.

## Mobile development

Run `python scripts/resq.py test-mobile` to install the locked mobile dependencies and run TypeScript and React Native Testing Library checks. Run `npx expo install --check` inside apps/mobile for dependency alignment. The Expo 58 client uses Kotlin 2.4 to match the Android Firebase dependency. Set EXPO_PUBLIC_MAPS_ANDROID only for a package-restricted key. Without it Android uses the assignment list. Set EXPO_PUBLIC_FIREBASE=1 only with the matching injected mobile configuration. Notification taps resolve an opaque reference against the active session before navigation. Use an [Expo development client](https://docs.expo.dev/guides/using-firebase/). From the root, python scripts/resq.py mobile starts Metro on loopback. A debug emulator build uses RESQ_ANDROID_EMULATOR=1 and npx expo run:android with an installed SDK and accepted licenses. The emulator API is http://10.0.2.2:8181/api/v1. iOS needs a Mac, Xcode and npx expo run:ios. Use EXPO_PUBLIC_RESQ_API for an authorized HTTPS test service. Do not enable cleartext in a distribution build.

Use npx expo export --platform all --output-dir ../../artifacts/mobile to bundle. Verify hashes with Get-FileHash on each .hbc. These files do not install as APK, AAB or IPA. Native signing, APNs entitlement, Google Maps SDK keys, privacy disclosures and actual device tests are separate gates. No release signing credentials are distributed.

### Android emulator exercise

The x86_64 development client at `artifacts/ResQ-drill-x86_64-debug.apk` is signed with an Android debug key. Its SHA-256 is `3DB7AC987E265DB3AF609D56A588FBACBA225DD912C84D42C9FC99070100820D`. It needs Metro and permits local HTTP. Keep it off production phones. The first local build failed at startup because Firebase initialized without a configured app. The self-hosted build now excludes those native modules on both platforms. Switching to a configured cloud app requires a fresh native build.

The separate local `artifacts/ResQ-firebase-x86_64-debug.apk` contains the registered Android client configuration. SHA-256 is `5795A38F7795B9735B2564B2805FAA3F9CC7BDEACE3262DEA9B7358D50F409FA`. Gradle assembled the x86_64 debug build. Android SDK tools verified its v2 signature, package `org.resqai.drill` and disabled Firebase messaging auto-initialization. It uses the same package ID as the self-hosted drill. Keep it private and use a separate test environment with Metro. Live Firebase login and receipt on a test device remain unverified.

Use a dedicated, disposable Android API 35 x86_64 emulator named ResQ_API35 on port 5588. Install this client with `adb -s emulator-5588 install -r artifacts/ResQ-drill-x86_64-debug.apk`. Keep the same ADB server selected in both terminals. From apps/mobile in PowerShell, start the test packager with the following settings.

```powershell
$env:EXPO_PUBLIC_RESQ_API="http://10.0.2.2:8290/api/v1"
$env:RESQ_ANDROID_EMULATOR="1"
$env:EXPO_OFFLINE="1"
npx expo start --localhost --dev-client --port 8093 --max-workers 1
```

In a second terminal at the project root, run `adb -s emulator-5588 reverse tcp:8093 tcp:8093`. Open the development client at http://127.0.0.1:8093 on this emulator, dismiss the first-run development tips and run `.venv\Scripts\python.exe scripts/android_check.py`. The fixture starts a disposable backend, verifies test accounts and uses staff approval and TOTP. The API-only check uses `--api-only` and skips Android. Stop Metro after the exercise and reset the test client before reusing the emulator.

The Android 15 drill stopped the test API, queued a synthetic report, force-stopped the app and reopened it before the server restarted. The operator observed one report, acknowledged and assigned it through the API. After resident logout the enrolled responder signed in with a one-time code and accepted the same assignment. The test verified the new state in the app and on the server. This run used a development build without native Firebase modules.

| Offline after process restart | Resident after synchronization | Responder after acceptance |
|---|---|---|
| ![One pending report](images/android-offline.png) | ![Report assigned](images/android-resident.png) | ![Assignment accepted](images/android-responder.png) |

### Mobile exports

Version 1.0.0, Expo 58.1.4 and React Native 0.88.2. The following local outputs are unsigned Hermes bundles. The checksums are specific to this export. A separately installed native development client is required.

| Local artifact under artifacts/mobile-025/_expo/static/js | SHA-256 |
|---|---|
| android/index-e63908f71c7b1187cad92c0c260ccf48.hbc | B850652D94E5A0A692F84845604D8FE16DDDA061B0891A5DBF17D08DDD75A355 |
| ios/index-0579c335f51cfc9b52a9ebe59d35a4f1.hbc | F2FDBD44BA6D79EEB41E0E8022F52312199A67EB2A5E4A9745C07BAC50717EB3 |

The production dependency audit found no advisories for the tested web and mobile lockfiles after pinning gRPC and minimatch. Recheck with `npm audit --omit=dev --package-lock-only` in each application. Review the pins on SDK upgrades.

Draft store name **ResQ AI · Practice**. Short description **Explore local weather, plan rain storage and practice district reporting.** Mark all listings as exercises. Describe optional location, photo, notification and account collection. Obtain owner review and use actual device screenshots before submission.

Run `.venv\Scripts\python.exe scripts/preview_check.py` for the local Render-profile browser test. After deployment, pass the verified HTTPS origin as its only argument to also check the remote revision. Use `python scripts/clean_check.py --published` for a fresh clone and a setup, repeat seed, restart, readiness and shutdown exercise.

For public source support, consult [NDMA SACHET](https://sachet.ndma.gov.in/), [IMD](https://mausam.imd.gov.in/), [Central Water Commission](https://ffs.india-water.gov.in/), [MahaDBT](https://mahadbt.maharashtra.gov.in/Farmer/) and the [Open-Meteo terms](https://open-meteo.com/en/terms). Reviewed 20 December 2026. No authority to reissue official warnings or approve entitlements is claimed. The internal CAP importer accepts tightly scoped exercise records. Live events use separate read-only source adapters.
