# ResQ-ai

A responsive local web application for disaster awareness and supervised response exercises in Pune and Mumbai. It combines real public weather and hazard observations, offline reporting, response coordination, relief inventory and four historical research studies. English, Hindi and Marathi are available in the main citizen flows.

**No emergency service receives an SOS from this installation.** It is a shared exercise on a trusted computer. Anyone who can reach it can change workspaces. Keep it on loopback, use fictional details and permitted exercise files, and consult [official emergency resources](docs/SAFETY.md) for real events.

## Start on Windows

From the project root in PowerShell with Python 3.12, Node and npm on PATH, run

```powershell
python scripts/resq.py start
```

This checks pinned dependencies, installs them into the project on first use, applies migrations, builds the web application, launches the native processes and checks readiness. First setup needs internet access and may take several minutes. No cloud key, GPU, Docker or user registration is required. Use the printed address, normally [the home page](http://127.0.0.1:3000/) and [API documentation](http://127.0.0.1:8181/docs). The launcher chooses an available port if the preferred one is occupied. Use the numeric loopback host throughout.

This workspace already has a production web build. Use `python scripts/resq.py up` to reuse it after stopping. No services start at login. The launcher runs Next.js, FastAPI and a local worker. SQLite, encrypted evidence and logs live under the ignored `.local` directory. The same Python runner supports POSIX with Python 3.12 and compatible platform packages. Only the Windows build was exercised here.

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
|`python scripts/resq.py test`|Run API, intelligence, packaging, TypeScript and ESLint checks|
|`python scripts/resq.py e2e`|Run Chrome journeys with temporary services and storage|
|`python scripts/resq.py verify`|Run test and e2e checks together|
|`python scripts/resq.py measure`|Measure public responses on the running loopback preview|
|`python scripts/resq.py package`|Create and verify a source ZIP from a Git working tree, excluding local data and compiled outputs|
|`python scripts/resq.py audit`|Verify ZIP contents, checksum and source metadata in a Git checkout|

## Try the exercise

1. Select the same city in each browser tab. Use the globe to change language. Choose **Send SOS**, submit a short practice report and open **My reports**. Saved locally means that receipt is still pending.
2. In another tab choose **More → Command centre**. Open the report, review evidence, acknowledge with a reason and priority, then assign a field team. In **More → Field response**, select that team, accept and resolve it. Review the history on the citizen tab.
3. Use **Supplies** and **Relief partners** to review a request, pledge or reserve exercise stock and record a delivery. **Administration** covers the roster, moderation, jobs and audit records. **Flood research** displays published experiments.
4. Open the bell in the desired workspace and opt into private browser notifications. Keep that tab open. The app shows updates for weather, public disaster events and local SOS activity. Permission denial leaves the inbox available. No report data is sent to public feeds.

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
|Operations|[Runbook](docs/OPERATIONS.md), [release review](docs/RELEASE.md), [local evidence](artifacts/)|

For another folder, unpack `artifacts/resq-source.zip` into a new location and run `python scripts/resq.py start` inside its `ResQ AI` directory. The research and speech outputs are optional local downloads. The unsigned `artifacts/resq-web.zip` contains the compiled Next.js frontend, public assets, font notices and its package manifests. The API, worker, dependencies and local studies remain separate. Start the complete project from the source directory. Data, keys, study products and evidence are ignored by Git. Keep the original package and dataset licenses with any permitted distribution.
