# Exercise accounts

Use fictional names and distinct example.org addresses. Select Pune, Mumbai or Nagpur before registration. The chosen district controls staff access. Changing the public weather area does not transfer a staff membership.

1. Choose **More → Account → Create account**. Enter a name, email and a unique local password of at least 12 characters. Open the matching verification file in the private data directory under mail. Copy the code into the app's verification form. Codes expire after 15 minutes and work once. A password recovery request writes a reset code to the same directory. Never share these values.
2. Sign in. Residents can open a drill SOS, the district inbox or Water. For separate sessions use distinct browser profiles. Sign-out removes the local queue, so review pending changes first. Sign out on shared devices. Emergency contacts and public information remain accessible without signing in.
3. For staff, use a separate local account. Within five minutes of login choose two-step setup. Add the displayed key to an authenticator, confirm its current code and keep the secret private. A code is consumed once. Wait until the next interval before logging in again.
4. The authorized host custodian performs the one-time administrator bootstrap for a district using the verified numeric account ID shown on the account page. In PowerShell run `.venv\Scripts\python.exe -m services.api.accounts ACCOUNT_NUMBER` in the project root. On POSIX use .venv/bin/python. A second bootstrap for the same district is denied. The operation revokes active sessions.
5. Other enrolled accounts may request responder, operator, NGO or researcher access. A signed-in administrator reviews district applications within ten minutes of login, confirms membership independently and selects a partner organization if applicable. Approval revokes existing sessions. Sign in again using a fresh authenticator code. The isolated browser suite uses fixtures instead of exposing these powers to visitors.

For optional cloud sign-in, see [Firebase access and revocation](../firebase/README.md). Cloud sessions never confer a staff role.

Routine notifications require a configured native Firebase build, an allowed test installation and explicit opt-in. The app saves the session digest and expiry in secure storage. It checks this consent before showing a generic notification. Turning updates off clears local consent and requests removal of the token and server registration. If removal fails, reconnect and retry. Sign-out also clears local notification state. An OS permission alone does not subscribe you to updates. Local drills remain available without a Firebase account.

## Data controls

Passwords use Argon2id. Browser sessions last up to twelve hours for residents and an hour for staff. Server revocation takes effect on the next protected request. Mobile offline drafts remain local until a valid session can retry them. Browser and mobile cleanup is specific to that device. Neither browser storage nor the local development mailbox protects against a compromised operating system.

Household invitations are stored as keyed digests. Check-in statuses are encrypted at rest. Readers must be one of the two linked accounts. Pairing records contain account references and timing. Staff can moderate anonymous district listings without seeing private check-ins. Expired records are hidden immediately on the next server read and purged during worker upkeep. Either participant can remove a pair. Deleting an account also removes its pairs and listings.

Export or delete the local citizen account from Settings. Deletion removes the login, device registrations, saved areas, plans and private conversations and withdraws reports. Minimal workflow/audit references and prior backups may persist. Assignments are withdrawn and inventory commitments require human reconciliation. Inactive GPS expires after fifteen minutes. Consent for feedback is independent from report submission. Third-party account deletion and backup lifecycle require separate provider administration until verified end to end. This policy is a draft for owner review.
