# Fake-LLM fixtures (synthetic only)

Layout: `<prompt_id>/v<prompt_version>/<input_hash>.json`, holding the output JSON for that
request (`LLMRequest.input_hash()`).

Only fixtures written by hand for tests belong here. Fixtures recorded from a real book contain
quotes from it, and book text never goes into the repo: put those in the directory named by
`BOOKAPP_FAKE_FIXTURES_DIR` (for example `backend/.data/fixtures/`, which git ignores).
