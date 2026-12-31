# Operations

## Configuration

Values come from environment variables or `.env` in the project root; real environment
variables win. `.env.example` lists them all with their defaults. `DJANGO_SECRET_KEY` is the
only required one. Also available: `DJANGO_DB_PATH` and `DJANGO_MEDIA_ROOT`.

`DJANGO_DEBUG=False` is the default. With it, `runserver` does not serve static files, so the
`/admin/` pages appear unstyled; the application's own pages are not affected.

## Access

With `OSCE_ALLOW_LOOPBACK=True`, any request from `127.0.0.1` is accepted without login,
including other users and programs on the same computer. Everyone else must sign in as staff:

```
python manage.py createsuperuser
```

Batches belong to the signed-in user who uploaded them:

| Visitor | Sees |
|---|---|
| Superuser | Every batch |
| Staff | Their own batches |
| Not signed in, same computer | Batches uploaded without signing in |

The same rule applies to the admin. Everyone using the computer without signing in shares one
list. Deleting a user deletes their batches.

A reverse proxy on the same machine makes **every** visitor look local. Behind one, set
`OSCE_ALLOW_LOOPBACK=False`.

## Request limits

| Setting | Default | Applies to |
|---|---|---|
| `LOOKUP_RATE_PER_MINUTE` | 30 | Single lookups and single exports, per user or address |
| `UPLOAD_RATE_PER_MINUTE` | 10 | Batch uploads, per user or address |
| `LOGIN_RATE_PER_MINUTE` | 10 | Admin sign-in attempts, per address |
| `MAX_ACTIVE_BATCHES` | 5 | Pending or running batches per user |
| `OSCE_MAX_REQUESTS_PER_SECOND` | 5 | Outbound provider requests, per process |
| `BATCH_CONCURRENCY` | 4 | Parallel lookups in the worker |

Counters live in each process's memory: they reset on restart, and with two web processes a
client can get up to twice the allowance. Use a proxy limit for anything exposed. The provider
publishes no limits that we know of; lower these values if it starts refusing requests.

## Retention

The worker deletes finished batches, with their files, after `BATCH_RETENTION_DAYS` (30; `0`
keeps them). It checks at start and hourly, so nothing expires while it is not running. To
delete on demand:

```
python manage.py purge_batches            # older than BATCH_RETENTION_DAYS
python manage.py purge_batches --days 0   # every finished batch
```

## Browser policy

Every response carries a Content-Security-Policy. Inline scripts and styles need a per-request
nonce. Exceptions: the two pinned jsDelivr packages (also checked by integrity hash), `data:`
images used by Bootstrap, and `style="..."` attributes.

## Docker

```
cp .env.example .env      # set DJANGO_SECRET_KEY
docker compose up --build
docker compose run --rm web python manage.py createsuperuser
```

Runs the migrations, then the web process and the worker, published on
`http://127.0.0.1:8001`. A login is required. As configured it has no TLS and does not serve
admin static files.

Gunicorn runs with 2 processes of 4 threads and a 300 s timeout, long enough for a lookup
that uses every retry. `--dirty-workers 0 --no-control-socket` keep unused features off; do
not remove them (see SECURITY.md).

## Serving other machines

Follow [DEPLOYMENT.md](DEPLOYMENT.md).

## Stored data

| Where | Content |
|---|---|
| `db.sqlite3` | Batch jobs, their RUCs and full results |
| `media/batch_results/` | Final result files |
| `media/save/<job id>/` | Partial CSV files |

See [Retention](#retention). Single lookups store nothing. To erase everything, stop both processes, delete `db.sqlite3` and `media/`,
and run `migrate` again. Deleting a job in the admin also deletes its files. Downloads in
your browser's folder are copies you have to remove yourself. Protect the folder with disk
permissions and encryption; the files are not encrypted by the application.

## Upgrading

Run `python manage.py migrate`. Batches created before ownership existed have no owner.

## Known limits

- Request limits are per process (see above). There is no account lockout.
- Staff see only their own batches, but there are no finer roles.
- The pages need Internet access to load Bootstrap.
- Log masking is pattern based. It does not recognise names or addresses, and it also masks
  other long numbers.
- SQLite suits one worker and light web use.
- The Excel export of one supplier queries the provider a second time.
- Deletion removes files and rows; it does not securely erase the disk.
