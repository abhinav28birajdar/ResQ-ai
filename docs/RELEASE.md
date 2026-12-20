# Release boundaries

The portable launcher runs the exercise on a local computer. See the [current verification ledger](STATUS.md). An Android or iOS JavaScript export contains application code only. No signing identity or store release is included.

## Render preview

[Render dashboard](https://dashboard.render.com/) → New Blueprint → connect the reviewed master revision of this repository and inspect [render.yaml](../render.yaml). Confirm a dedicated workspace, a free web service, no payment and no unrelated resource changes. The Docker build uses Node and Python, launches a private FastAPI on loopback and exposes only Next on the assigned port. Automatic deployment is disabled. Apply only reviewed commits. Use an isolated service name if there is any conflict.

The preview builds a fresh database in temporary storage. A browser receives a Secure HttpOnly random cookie on the home page. The first write clones a migrated template. No remote database, private records, provider credentials, persistent disk, separate worker or Firebase project belongs in this public exercise. Up to 64 temporary sessions are active at once. An idle session is reclaimed after an hour without writes. A restart erases the instance. The worker runs in process and stops during sleep.

Check HTTPS, a clean browser, /api/v1/health, /api/v1/ready and /api/v1/deployment. Match the deployment revision to git rev-parse origin/master and verify a fresh worker heartbeat. Verify restricted operations, two independent sessions, demo reset, forecast timestamps, sources, language switching and Water. The sample acknowledgment is scripted. For a regression, select the prior reviewed successful deploy in the dashboard, then repeat these checks. No prior deploy means suspend a broken preview until repaired.

[Free service limits](https://render.com/docs/free), [workers](https://render.com/docs/background-workers), [Blueprint configuration](https://render.com/docs/blueprint-spec) and [PostgreSQL extensions](https://render.com/docs/postgresql-extensions) affect the deployment. A free sleeping instance is unsuitable for continuous monitoring. Production would require a separately reviewed budget for an always-on API and web service, workers, storage, database, egress and alert provider. No paid plan is authorized.

## Mobile development

Run npm ci inside apps/mobile, then npm run typecheck and npx expo install --check. Use an [Expo development client](https://docs.expo.dev/guides/using-firebase/). From the root, python scripts/resq.py mobile starts Metro on loopback. A debug emulator build uses RESQ_ANDROID_EMULATOR=1 and npx expo run:android with an installed SDK and accepted licenses. The emulator API is http://10.0.2.2:8181/api/v1. iOS needs a Mac, Xcode and npx expo run:ios. Use EXPO_PUBLIC_RESQ_API for an authorized HTTPS test service. Do not enable cleartext in a distribution build.

Use npx expo export --platform all --output-dir ../../artifacts/mobile to bundle. Verify hashes with Get-FileHash on each .hbc. These files do not install as APK, AAB or IPA. Native signing, APNs entitlement, Google Maps SDK keys, privacy disclosures and actual device tests are separate gates. No release signing credentials are distributed.

Draft store name **ResQ AI · Practice**. Short description **Explore local weather, plan rain storage and practice district reporting.** Mark all listings as exercises. Describe optional location, photo, notification and account collection. Obtain owner review and use actual device screenshots before submission.

Run `.venv\Scripts\python.exe scripts/preview_check.py` for the local Render-profile browser test. After deployment, pass the verified HTTPS origin as its only argument to also check the remote revision. Use `python scripts/clean_check.py --published` for a fresh clone and a setup, repeat seed, restart, readiness and shutdown exercise.

For public source support, consult [NDMA SACHET](https://sachet.ndma.gov.in/), [IMD](https://mausam.imd.gov.in/), [Central Water Commission](https://ffs.india-water.gov.in/), [MahaDBT](https://mahadbt.maharashtra.gov.in/Farmer/) and the [Open-Meteo terms](https://open-meteo.com/en/terms). Reviewed 20 December 2026. No authority to reissue official warnings or approve entitlements is claimed. The internal CAP importer accepts tightly scoped exercise records. Live events use separate read-only source adapters.
