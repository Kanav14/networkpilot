# Threat model (STRIDE, abbreviated)

| Threat | Example | Mitigation |
|---|---|---|
| Spoofing | A web page calls the localhost API | Host header allowlist, cross-site write rejection, CORS allowlist |
| Tampering | Malicious backup or ZIP | Checksum and integrity check before restore, path and size validation, never extracting to disk |
| Repudiation | Unclear what changed a contact | Activity timeline for status, follow-up and message events |
| Information disclosure | Personal data in logs or metrics | Logs hold counts and error types only, metrics use route templates, secrets scanning in CI |
| Denial of service | Huge upload or slow AI call | Size and ratio limits, one AI call at a time, request timeouts |
| Elevation | Container escape or write access | Non-root user, read-only root filesystem, dropped capabilities, no new privileges |

Residual risk: no authentication. Do not expose the service without an authenticating proxy.
