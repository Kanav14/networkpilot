# Security policy

NetworkPilot is a single-user, local-first application that handles private contact data.

## Reporting
Please open a private security advisory on GitHub rather than a public issue. Include steps to reproduce and never include real personal data.

## Design notes
- Binds to localhost by default. Requests with an unexpected `Host` or a cross-site `Origin` on writes are rejected.
- Uploads are validated: size limits, no path traversal, zip-bomb checks, and archives are streamed, never extracted to disk.
- Metrics and logs use route templates and counts only, never names or message text.
- Backups carry a SHA-256 checksum and are verified before any restore. Restores and deletions need typed confirmation.
- No telemetry in the app, and the run scripts turn off Next.js's built-in telemetry. The only optional outbound calls are to public job boards (company names only), and they are off by default.
- The app has no authentication, so do not expose it to a network without a reverse proxy that adds it.
