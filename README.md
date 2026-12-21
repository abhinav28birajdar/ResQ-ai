# ResQ-ai

ResQ combines regional weather and hazard information, encrypted offline reporting, district response exercises, and water storage planning for Pune, Mumbai and Nagpur. Separate historical studies cover flood extent in Tanzania, damage in Germany and river flow with a Pune holdout. The browser app uses Next.js, FastAPI and a SQL worker. The Expo client targets Android and iOS.

**No emergency service receives an SOS from this installation.** Use only fictional records. Follow [official resources](docs/SAFETY.md) in a real emergency.

[Open the public drill](https://resq-ai-drill.onrender.com/) · [Check the running revision](https://resq-ai-drill.onrender.com/api/v1/deployment)

Choose a district, then **Try SOS drill** and **Submit sample**. Open the report to see a scripted acknowledgment. **District help** also accepts a fixed example. Use **Demo controls** to reset. Each browser has its own temporary data. The free instance sleeps when idle and may take a minute to wake. Check each provider’s timestamp and availability. Run locally for accounts, staff workspaces, private reports and saved studies.

[Accounts](docs/ACCOUNTS.md) · [Mobile and deployment](docs/RELEASE.md) · [Case study and measurements](docs/PORTFOLIO.md) · [Verification](docs/STATUS.md)

![ResQ regional home](docs/images/home.png)

[Water planning screenshot](docs/images/water.png) · [System and data flow](docs/ARCHITECTURE.md)

## Start on Windows

From the project root in PowerShell with Python 3.12, Node and npm on PATH, run

```powershell
python scripts/resq.py start
```

This checks pinned dependencies, installs them into the project on first use, applies migrations, builds the web application, launches the native processes and checks readiness. First setup needs internet access and may take several minutes. Public browsing requires no account, cloud key, GPU or Docker. Use the printed address, normally [the home page](http://127.0.0.1:3000/) and [API documentation](http://127.0.0.1:8181/docs). The launcher chooses an available port if the preferred one is occupied. Use the numeric loopback host throughout.

Use `python scripts/resq.py up` to reuse it after stopping. No services start at login. The launcher runs Next.js, FastAPI and a local worker. SQLite, encrypted evidence and logs live under the ignored `.local` directory. The same Python runner supports POSIX with Python 3.12 and compatible platform packages. Only the Windows build was exercised here.

|Command from the project root|Purpose|
|---|---|
|`python scripts/resq.py status`|Check web and API readiness and the worker supervisor|
|`python scripts/resq.py down`|Stop only this installation’s supervised processes and retain data|
|`python scripts/resq.py restart`|Restart the existing build|
|`python scripts/resq.py doctor`|Check tools and free disk space|
|`python scripts/resq.py setup`|Install dependencies and migrate without launching|
|`python scripts/resq.py migrate`|Reapply version checks and initialize missing exercise workspaces|
|`python scripts/resq.py seed-demo`|Optionally add labeled practice stock once per local partner|
|`python scripts/resq.py build`|With the preview stopped, compile and package the web frontend|
|`python scripts/resq.py test-mobile`|Install the locked Expo dependencies and run native component and type checks|
|`python scripts/resq.py test`|Run API, intelligence, packaging, TypeScript and ESLint checks|
|`python scripts/resq.py e2e`|Run Chrome journeys with temporary services and storage|
|`python scripts/resq.py verify`|Run test and e2e checks together|
|`python scripts/resq.py measure`|Measure public responses on the running loopback preview|
|`python scripts/resq.py package`|Create and verify a source ZIP from a Git working tree, excluding local data and compiled outputs|
|`python scripts/resq.py audit`|Verify ZIP contents, checksum and source metadata in a Git checkout|

## Try the exercise

1. Public contacts, guides and weather are available immediately. Open Water and try the catchment example. Change the tank size to see how it affects overflow.
2. Create a local account with **More → Account**. Use the [local mailbox and staff enrollment procedure](docs/ACCOUNTS.md). Use different browser profiles for a citizen, operator and responder.
3. Submit a fictional drill request. Review, assign, accept and resolve it with the approved staff profiles. Try **District help** for a separate private conversation.
4. Run `python scripts/resq.py mobile` for an Expo development client. See the [mobile instructions](docs/RELEASE.md) and [Firebase setup](firebase/README.md). Use the [three-minute demo](docs/PORTFOLIO.md) for the complete exercise.

See the [user and administrator guide](docs/USER-GUIDE.md) for offline practice, conflicts, consent and cleanup. The [deployment and recovery runbook](docs/OPERATIONS.md) covers manual processes, environment variables, backup and restoration, troubleshooting and local container deployment.

## Optional studies and full verification

The ordinary web app starts without weights, datasets or study output. The full browser verification expects all four published studies. On a fresh checkout, acquire and train the permitted inputs first. These tasks use CPU and separate Python environments. The tested Windows configuration used eight logical CPUs and about 14 GiB of RAM. Reserve several GiB for package caches, scientific wheels, datasets and builds.

```powershell
python scripts/resq.py data-small
python scripts/resq.py train-smoke
python scripts/resq.py data-full
python scripts/resq.py train
python scripts/resq.py validate
python scripts/resq.py evaluate
python scripts/resq.py damage
python scripts/resq.py outlook
python scripts/resq.py impacts
python scripts/resq.py voice
python scripts/resq.py verify
.mlvenv\Scripts\python.exe -m pytest ml/tests -v
.local\damage-env\Scripts\python.exe -m pytest ml/damage -v
```

The optional speech task fetches a pinned local speech model. The clean-copy test is `python scripts/clean_check.py`. The browser suite uses installed Chrome with a disposable profile. Its isolated ports start at 3436 and 8286. Keep the normal preview stopped during rebuilds. See [verification](docs/STATUS.md) for real outcomes including separate speech and PostGIS checks.

## Project guide

|Area|Files|
|---|---|
|Product and software requirements|[PRD](docs/PRD.md), [milestones and acceptance evidence](docs/STATUS.md)|
|System design|[Architecture and database](docs/ARCHITECTURE.md), [HTTP and events](docs/API.md), [design system](docs/DESIGN.md)|
|Software|[Web application](apps/web/app/), [API](services/api/), [worker](services/worker/), [shared schema](packages/api/schema.ts)|
|Public information|[Source notes](docs/SAFETY.md), [intelligence evaluations](docs/INTELLIGENCE.md)|
|Experiments|[Reproduction](research/README.md), [cards](research/CARDS.md), [paper](research/PAPER.md), [figure](research/comparison.svg), [presentation and demo](research/DEMO.md)|
|Additional studies|[Paired images](ml/damage/README.md), [high river flow](ml/outlook/README.md), [recorded human impact](research/IMPACTS.md)|
|Operations|[Runbook](docs/OPERATIONS.md), [release review](docs/RELEASE.md)|

For another folder, unpack `artifacts/resq-source.zip` into a new location and run `python scripts/resq.py start` inside its `ResQ AI` directory. The research and speech outputs are optional local downloads. The unsigned `artifacts/resq-web.zip` contains the compiled Next.js frontend, public assets, font notices and its package manifests. The API, worker, dependencies and local studies remain separate. Start the complete project from the source directory. Data, keys, study products and evidence are ignored by Git. Keep the original package and dataset licenses with any permitted distribution.
