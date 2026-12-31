# Deployment and handover

This is what a production team needs to evaluate the application and run it in their own
environment. **Nothing here has been deployed.** No production environment, reverse proxy,
TLS setup or real provider was available.

## Verification status

| Item | Status (2026-12-27) |
|---|---|
| Test suite, provider mocked | Run on Windows (Python 3.11, 3.12, 3.13) and Linux (3.12) |
| Manual installation from the README | Run on Windows and in a Linux container |
| Docker Compose: build, migrate, sign-in, lookup, batch | Run against a fake provider |
| Worker killed during a batch, then restarted | Run; the batch completed without repeated rows |
| Volume backup, deletion and restore | Run once with a small data set |
| Migration `0002` reversed and re-applied | Run |
| Reverse proxy, TLS, HSTS, static files behind a proxy | **Not tested** |
| Load, long batches, large volumes, disk full | **Not tested** |
| CI workflow on GitHub | **Never run** |
| OSCE/OECE endpoints | **Not contacted.** Behaviour with the real service is unverified |

## Before serving external users

- [ ] Written confirmation that this use of the provider endpoints is permitted. They are not
      a documented API, and nothing here shows that access is authorised or supported.
- [ ] A test with real responses, by someone allowed to make it.
- [ ] A reverse proxy with TLS, meeting the requirements below.
- [ ] A legal basis, retention period and access list for the personal data.
- [ ] Backups scheduled, encrypted and restore-tested in the target environment.
- [ ] Monitoring and an owner for alerts and dependency updates.
- [ ] A decision on the open Gunicorn advisory in [SECURITY.md](../SECURITY.md).

## Target platform

Linux with Docker Compose. Gunicorn does not run on Windows, and `runserver` is for local use
only. One host, one web service and **one** worker sharing one SQLite database on a local
disk. Do not scale the worker or put the database on a network share.

## Configuration

Put secrets in the platform's secret store, or in a `.env` readable only by the service
account. Never commit it. Minimum for a public host `fup.example.org`:

```
DJANGO_SECRET_KEY=<at least 32 random characters, unique per environment>
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=fup.example.org
DJANGO_CSRF_TRUSTED_ORIGINS=https://fup.example.org
DJANGO_HTTPS=True
DJANGO_TRUST_X_FORWARDED_PROTO=True
OSCE_ALLOW_LOOPBACK=False
```

All settings and their defaults are in `.env.example`. Changing the secret key signs everyone
out.

## First start

```
docker compose up -d --build
docker compose run --rm web python manage.py createsuperuser
docker compose ps -a      # migrate: exited 0; web and worker: running
```

`migrate` runs once before `web` and `worker` start. Compose publishes the web service on
`127.0.0.1:8001` only; the proxy connects there.

Create a staff account per person in `/admin/`. Staff see only their own batches. Superusers
see everything, so keep them few. Staff accounts need no model permissions to use the
application.

## Reverse proxy requirements

- Terminate TLS and redirect HTTP to HTTPS.
- Pass the original `Host` header.
- **Set** `X-Forwarded-Proto` on every request, replacing whatever the client sent. Enable
  `DJANGO_TRUST_X_FORWARDED_PROTO` only if this holds.
- Keep `OSCE_ALLOW_LOOPBACK=False`: behind a proxy every visitor may appear local.
- Limit the request body (for example 3 MB) and set a read timeout of 300 seconds.
- Serve `/static/` (needed by `/admin/`). Collect the files with
  `python manage.py collectstatic`, or copy `/app/staticfiles` out of the image.
- Rate limit `/admin/login/` per client. The application sees the proxy's address, so its own
  sign-in limit is shared by everyone and a stranger can use it up.
- **Redact RUC numbers from access logs.** They are part of the URL
  (`/resultados/<ruc>/`, `/descargar-excel/<ruc>/`), and the application cannot mask the
  proxy's logs.
- Do not remove or override the application's security headers.

### HSTS

With `DJANGO_HTTPS=True` the header lasts one hour. Raise `DJANGO_HSTS_SECONDS` once HTTPS is
stable. `check --deploy` reports W005 and W021 until subdomains and preload are enabled; both
affect the whole domain and are hard to undo.

## Storage and permissions

Everything persistent is in the `data` volume (`/app/data`): `db.sqlite3` and `media/`. The
containers run as the unprivileged user 1000. Restrict access to the Docker host and volume,
and use disk encryption: the application does not encrypt files. Nothing under `media/` is
served by URL.

## Backup and restore

Stop the writers so that database and files match. These commands use a POSIX shell; do not
pipe binary data through Windows PowerShell.

```bash
docker compose stop web worker
docker compose run --rm --no-deps -T web tar -C /app/data -cf - . > fup-data.tar
docker compose start web worker
```

Restore into an empty volume (**`down -v` deletes the current data**):

```bash
docker compose down -v
docker compose run --rm --no-deps -T web tar -C /app/data -xf - < fup-data.tar
docker compose up -d
```

Backups contain personal data. Encrypt them and expire them in line with the retention
policy; the application's retention does not reach them. Keep the secret key separately.

## Logs and monitoring

Logs go to standard output. Compose keeps five files of 10 MB per service; ship them to your
platform if you need longer. There is no access log from Gunicorn.

There is no health endpoint or metrics. Suggested checks:

| Check | How |
|---|---|
| Web is up | `GET /admin/login/` with an allowed `Host` returns 200 |
| Worker is up | Container running; no batch stays `pending` for long |
| Provider trouble | Rate of `Lookup failed` and `Contact data unavailable` |
| Application errors | `ERROR` lines, including `Batch ... failed` and `Could not delete batch files` |
| Capacity | Free space of the data volume |

## Update, rollback and recovery

**Update:** back up, fetch the reviewed code, then `docker compose up -d --build`. Migrations
run first.

**Rollback:** only to a commit of the new, clean history, **never** to the original
repository's (see SECURITY.md). If the release added a migration, reverse it before starting
the older code, for example `docker compose run --rm web python manage.py migrate
fup_consult 0001`. Reversing `0002` discards batch ownership. Otherwise restore the backup.

**Interrupted worker:** restart it. It requeues unfinished batches and skips the items already
done. Do not edit job states by hand. A lock file prevents a second worker.

## Decisions for the production team

| Topic | Question |
|---|---|
| Provider | Is this use authorised? What request rate and volume are acceptable? Who notices changes? |
| Scale | Expected RUCs per day and batch size? Is one worker on SQLite enough, or is a server database required? |
| Users | Who gets accounts and superuser rights? Is single sign-on, MFA or account lockout required? (none built in) |
| Data | Legal basis, retention period (default 30 days), deletion requests, audit trail? (no audit log built in) |
| Network | Domain, TLS, proxy, who may reach the site at all? |
| Continuity | Backup frequency, recovery time and point objectives, on-call owner? |
| Supply chain | Who reviews updates and advisories? Pin the base image by digest? Scan the image? (not done) |
