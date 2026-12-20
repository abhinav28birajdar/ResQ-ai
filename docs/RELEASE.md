# Release boundaries

The portable launcher runs the exercise on a local computer. See the [current verification ledger](STATUS.md). An Android or iOS JavaScript export contains application code only. No signing identity or store release is included.

## Render preview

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

The installed-device exercise uses an isolated Android 35 virtual device called ResQ_API35 on emulator port 5588 and a separate local API on port 8290. Launch only this device, with no real account, then install the development APK using `adb -s emulator-5588 install <debug-apk>`. In apps/mobile set EXPO_PUBLIC_RESQ_API to `http://10.0.2.2:8290/api/v1` and run `npx expo start --dev-client --localhost --port 8093`. Run `.venv\Scripts\python.exe scripts/android_check.py` from the project root with SDK platform-tools on PATH. The driver checks the emulator name, creates temporary synthetic users, sends a report through the citizen UI, assigns it via the isolated API and checks acceptance through the responder UI. The optional `--api-only` flag skips the device and tests the fixture only. Clear just the exercise app on the dedicated virtual device before repeating. Never run this against a personal phone.

### Verified JavaScript exports

Version 1.0.0, Expo 58.1.4 and React Native 0.88.2. The following local outputs are unsigned Hermes bundles. The checksums are specific to this export. A separately installed native development client is required.

| Local artifact under artifacts/mobile-009/_expo/static/js | SHA-256 |
|---|---|
| android/index-0e4d135db0bb1739ffe5642d2d93765b.hbc | A920B4DC8852182C593C2BB6624E2B0D2DBF333F166098B186E9B6AA8B27811F |
| ios/index-ffee95309ca07cdccdfaebd83bf70fe6.hbc | D1D3F20DEA74D65AB7551F94AC2CA1203D0BF7F971CC8C1905EFB2B5F8EF5E1D |

The production dependency audit found no advisories for the tested web and mobile lockfiles after pinning gRPC and minimatch. Recheck with `npm audit --omit=dev --package-lock-only` in each application. Review the pins on SDK upgrades.

Draft store name **ResQ AI · Practice**. Short description **Explore local weather, plan rain storage and practice district reporting.** Mark all listings as exercises. Describe optional location, photo, notification and account collection. Obtain owner review and use actual device screenshots before submission.

Run `.venv\Scripts\python.exe scripts/preview_check.py` for the local Render-profile browser test. After deployment, pass the verified HTTPS origin as its only argument to also check the remote revision. Use `python scripts/clean_check.py --published` for a fresh clone and a setup, repeat seed, restart, readiness and shutdown exercise.

For public source support, consult [NDMA SACHET](https://sachet.ndma.gov.in/), [IMD](https://mausam.imd.gov.in/), [Central Water Commission](https://ffs.india-water.gov.in/), [MahaDBT](https://mahadbt.maharashtra.gov.in/Farmer/) and the [Open-Meteo terms](https://open-meteo.com/en/terms). Reviewed 20 December 2026. No authority to reissue official warnings or approve entitlements is claimed. The internal CAP importer accepts tightly scoped exercise records. Live events use separate read-only source adapters.
