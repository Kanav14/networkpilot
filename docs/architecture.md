# Architecture decisions

**1. SQLite in WAL mode.** One user, one machine. WAL gives concurrent readers, a long `busy_timeout` handles the importer and UI sharing the file, and backups use SQLite's online backup API. It also means one replica when deployed.

**2. Rules first, AI second.** Scoring, categories, follow-up timing and analytics are deterministic and explainable. A small local model only summarizes text you give it, and its output is validated against a schema and checked against the source text.

**3. Templates over generated prose for messages.** Small local models copy prompt labels and sound robotic. Messages are built from human-written templates plus the user's own proof points. Optional AI polish is refused if it drops any name or number.

**4. Never send, never scrape.** The user copies a draft and sends it. This keeps the account safe and the tool within platform terms.

**5. Metrics by route template.** Prometheus labels use the matched route (`/api/contacts/{contact_id}`), never the raw path, so identifiers and personal data cannot leak into time series.

**6. One provider interface for AI.** Ollama in real use, a deterministic mock in demo and CI, so the whole product runs without a GPU.
