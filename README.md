# KASTELL

> Home network traffic intelligence: which services and companies your devices talk to,
> classified by an LLM and queryable as a knowledge graph.

🚧 **Work in progress.** The full README (architecture, results, ethics & consent, quickstart)
will be written once the pipeline is complete.

## Development

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
kastell --help
ruff check . && pytest
```

## License

MIT, see [LICENSE](LICENSE).
