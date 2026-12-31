# Contributing

Install [uv](https://docs.astral.sh/uv/), then:

```
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run pytest --cov --cov-report=term
uv export --locked --no-emit-project -o audit-requirements.txt
uv run pip-audit --strict --require-hashes --disable-pip -r audit-requirements.txt
```

`pip-audit` only reports advisories that name a package and a version range. Check new CVEs for
the web stack separately (see SECURITY.md).

After changing dependencies in `pyproject.toml`:

```
uv lock
uv export --locked --no-dev --no-emit-project -o requirements.txt
```

## Local run without the real provider

Point `OSCE_FUP_BASE` and `OSCE_PERFILPROV_BASE` at a fake server on `127.0.0.1` that answers
with the shapes in `fup_consult/tests/helpers.py`, then run `runserver` and `run_batches`.

After changing models: `uv run python manage.py makemigrations`, and check it with
`makemigrations --check`.

## Rules

- Tests never contact a real service. `test_settings.py` points at `.invalid` hosts and
  `pytest-httpx` fails on any request that is not mocked.
- Use invented data only, in tests, screenshots and reports.
- Do not add editor tasks, downloaded scripts or anything that runs code on start-up.
  `test_hygiene.py` enforces this; do not weaken it to make a change pass.
- Review changes to `manage.py`, `asgi.py`, `wsgi.py`, `.github/` and `.gitignore` with care,
  and look to the right of long lines.
- Never log RUCs, document numbers, phones, emails or provider responses.
