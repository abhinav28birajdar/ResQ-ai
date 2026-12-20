# Security and responsible use

Use synthetic information in all exercises. ResQ is an unmonitored prototype with no authority to issue warnings or dispatch rescue teams. Immediate danger in India warrants direct contact with [official services](https://112.gov.in/). Check the [national warning portal](https://sachet.ndma.gov.in/).

Please report a security concern privately to the repository owner through GitHub private vulnerability reporting where available. Do not publish evidence, identities, keys, coordinates or exploitable details in issues. Include the affected revision, environment and a minimal reproduction using fictional records.

## Trust boundaries

- Development listens on loopback. Anyone with filesystem access to the local mailbox can verify a local account. Protect the entire data directory with OS permissions and disk encryption. This mailbox is for development. No email is sent.
- The test runner uses disposable storage and special fixture identities. Never expose a test environment. Real browser sessions use opaque HttpOnly cookies. Mobile credentials use SecureStore. HMAC digests index sessions, and local passwords use Argon2id. Login failures trigger a temporary lock. The server checks current membership on every request. Staff must use an authenticator and obtain district approval. Identity provider role claims cannot grant staff access.
- The public preview has disposable per-cookie data, no account creation, no staff login, no uploads, no free-text writes and no real outbound emergency notifications. Treat the exercise cookie as a bearer secret. Sessions expire after an hour of write inactivity or instance restart.
- Do not activate public operational use. Obtain authorization, an independent security and accessibility review, real monitoring, local legal and retention review, institutional agreements and continuity tests first. Audit cloud resource configuration separately. Set up rate limiting at ingress, credential rotation, recovery monitoring and encrypted off-host backups before any operational pilot.
- Self-hosted deployments require an isolated PostgreSQL instance, least-privilege runtime permissions, trusted HTTPS origins and a private key file. Restrict database access even with row policies enabled. Some tables rely on API checks. See [operations](docs/OPERATIONS.md).
