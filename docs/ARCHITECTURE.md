# Local system design

```mermaid
flowchart LR
  U[Responsive browser] --> W[Next.js]
  U <--> I[Encrypted IndexedDB]
  U <-->|Workspace change signals| A
  U --> O[Attributed map tiles]
  W --> A[FastAPI v1]
  W --> R[Published research files]
  A --> D[(SQL database)]
  A --> P[Public weather and disaster feeds]
  D <--> J[Worker]
  D --> M[Encrypted exercise media]
  J --> G[Local intelligence]
  T[Offline training] --> R
```

```mermaid
erDiagram
  ORGANIZATION ||--o{ USER : approves
  USER ||--o{ CONSENT : records
  USER ||--o{ MUTATION : retries
  USER ||--o{ REPORT : submits
  REPORT ||--|| INCIDENT : tracks
  INCIDENT ||--o{ ASSIGNMENT : dispatches
  REPORT ||--o{ EVIDENCE : contains
  EVIDENCE ||--o| MEDIA : preserves
  REPORT ||--o{ REVIEW : records
  REPORT ||--o{ REQUEST : needs
  REQUEST ||--o{ RESERVATION : receives
  STOCK ||--o{ RESERVATION : commits
  USER ||--o{ AUDIT : acts
  ALERT ||--o{ NOTIFICATION : triggers
  MODEL ||--o{ PREDICTION : produces
```

The relationship diagram is conceptual. The migration and OpenAPI documents give physical details. Local development favors a single SQL file and SQL-backed jobs to fit the available memory. Historical flood observations come from a separate pipeline with no access to citizen inputs.

## Accounts and delivery

```mermaid
flowchart TD
  Phone[Expo development client] --> Vault[SecureStore key and encrypted journal]
  Phone --> API[Versioned API]
  Web[Browser] --> Proxy[Same-origin Next proxy]
  Proxy --> API
  API --> Local[Argon2id and staff TOTP]
  API -.optional token exchange.-> IdP[Firebase Auth or OIDC]
  API --> DB[(Application database)]
  API -->|Private encrypted objects| Store[S3-compatible evidence bucket]
  Worker -->|Authorized reads and deletion retries| Store
  Weather[Rate-limited public adapters] --> Cache[Shared public feed cache]
  Cache --> API
  API --> Queue[Drill delivery and routine outbox]
  Queue --> Worker[Durable SQL worker]
  Worker --> Inbox[Private in-app inbox]
  Worker -.approved routine test device only.-> FCM[FCM]
  Drill[Signed exercise gateway] --> Receiver[Isolated loopback receiver]
```

```mermaid
erDiagram
  USER ||--o| ACCOUNT : verifies
  USER ||--o{ DEVICE : owns
  DEVICE ||--o{ INSTALLATION : registers
  USER ||--o{ SUBSCRIPTION : follows
  USER ||--o| ROUTINE_PREFERENCES : schedules
  INSTALLATION ||--o{ DELIVERY : targets
  REGIONAL_BULLETIN o|--o{ DELIVERY : revises
  USER ||--o{ WATER_PLAN : saves
  USER ||--o{ DISTRICT_THREAD : submits
  DISTRICT_THREAD ||--|{ DISTRICT_POST : contains
```

An optional federation exchange verifies issuer, signature, audience, expiry and verified email. SQL still gates staff decisions. A local development mailbox holds short-lived challenges and is only appropriate on a trusted computer. The disposable preview has its own temporary database per browser cookie and allows one server-defined exercise per city. The customer-facing API refuses free-text writes in preview mode.

The API refreshes both supported forecast grids on startup and every ten minutes by default. Shared caches have provider-specific limits. A weather forecast is a model estimate. An old or undated hazard feed is shown as stale even if the fetch succeeded. Local exercise polygons use geographic longitude and latitude. A reported accuracy radius near a boundary produces a nearby label. Voluntary foreground fixes expire after fifteen minutes. An alert can match multiple subscriptions but each installation gets one record per revision and phase. The worker rechecks eligibility at delivery. A provider acknowledgment and device observation are distinct. The independent drill receiver cannot contact public networks.
