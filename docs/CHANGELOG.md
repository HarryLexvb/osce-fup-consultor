# Changelog

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [Unreleased]

Planned as 2.0.0. Contains incompatible changes.

### Security

- Removed malicious editor tasks and loader (see [SECURITY.md](../SECURITY.md)).
- Secret key is required; CSRF enforced on upload and cancel; access rule for all data views.
- Batches belong to their uploader; request limits; Content-Security-Policy.
- Oversized requests are refused early; damaged workbooks no longer cause errors 500;
  provider messages are not stored or logged.
- Gunicorn runs without dirty arbiters or control socket (CVE-2026-157163, no fixed release).
- Upload validation and limits; spreadsheet formula protection; no `innerHTML` with provider
  data; log masking; updated, hash-pinned dependencies.

### Changed

- Proxy, CSRF origin and HSTS settings; Compose has a separate `migrate` step and log rotation.
- Database migration `0002` adds the batch owner. Run `migrate`.
- Finished batches are deleted after 30 days by default.
- Batches are executed by `python manage.py run_batches`, not by threads in the web process.
- Provider requests are synchronous and retried on transient errors.
- Only `.xlsx` uploads are accepted. Partial CSV files are named `parteN.csv`.
- Django 5.2 LTS. Tooling is now uv, ruff and mypy.

### Fixed

- Cancelling a batch was overwritten by "completed".
- Failed contact requests looked like suppliers without contacts.
- Partial files could skip results.

### Removed

- Unused Selenium/Camoufox scrapers, probing scripts, installers, Makefile, sample
  spreadsheets and outdated documents.

## [1.0.0] - 2025-11-17

Initial release: Django 5.0 application with individual RUC lookup, Excel export, Docker
files and MIT license.
