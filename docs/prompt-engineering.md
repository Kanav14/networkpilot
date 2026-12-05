# How prompts and model output are managed

The model is a small local Qwen via Ollama. The design assumes it will sometimes be wrong, so everything around it is defensive.

- **Labelled prompt sections:** data and task are separated, so the model can tell them apart.
- **Structured output:** every AI call has a Pydantic schema, is sent to Ollama as a JSON schema format, and is validated before use.
- **Failure handling:** one call at a time, one retry, and if a reply was cut off the retry doubles the token limit.
- **Context isolation:** contact analysis sees only that contact's text, never my resume. This fixed a real bug where my background leaked into a contact's summary.
- **Least context:** score refinement sees only my job targets, and its effect is capped at plus or minus 10 points.
- **Grounding:** each summary sentence must overlap with the source text, or it is rejected.
- **Rules before AI:** scoring, categories, follow-up timing and analytics are deterministic. AI only reads and suggests.
- **Templates over generation:** drafts come from human-written templates plus my proof points, because small local models sounded robotic. Optional polish is refused if it drops a name, number or technology.
- **Output guards:** banned cliches and an AI-voice filter.
- **Human in the loop:** nothing changes until I confirm, and nothing is ever sent automatically.
- **Testability:** a provider interface with a deterministic mock, so tests and CI cover every schema without a model.
- **Observability:** tokens per second, latency, retries and errors are exported as Prometheus metrics.

These relate to the prompt engineering, structured output and reliability themes of the Claude Certified Architect – Foundations exam. The app itself runs a local model, not the Claude API.

Not built yet: a golden-set evaluation harness for prompt changes.
