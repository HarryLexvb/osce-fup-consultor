# Architecture

One Django project (`osce_fup_portal`) with one app (`fup_consult`), organised by
responsibility. It is a layered Django application, not a framework-independent design: the
batch service uses the ORM directly.

| Module | Responsibility |
|---|---|
| `views.py`, `urls.py`, `forms.py` | HTTP, input validation, responses |
| `access.py` | Same-computer or staff-only rule, batch ownership |
| `ratelimit.py`, `csp.py`, `request_size.py` | Request limits, Content-Security-Policy, body size |
| `services/osce_client.py` | The only code that makes outbound requests: timeouts, retries, response checks |
| `services/fup_service.py` | Turns the response into the dataclasses in `models.py` |
| `services/uploads.py` | Validates a workbook and extracts RUCs |
| `services/batch_service.py` | Job states and execution |
| `management/commands/run_batches.py` | The worker process |
| `exporters/` | Single XLSX, batch XLSX/CSV, cell sanitising |
| `redaction.py` | Log filter |

## Batch lifecycle

```
pending ──claim──> processing ──> completed
   ^                   │      └─> failed      (error in the job itself)
   └── worker stopped ─┘
pending or processing ──cancel──> cancelled
```

- The web request validates the file and stores the job and its items. It starts no thread.
- The worker holds an operating system lock on `media/worker.lock`, so only one runs.
- On start it requeues jobs a previous worker left in `processing`.
- Lookups run in a thread pool of `BATCH_CONCURRENCY`; all database writes happen in the
  main thread. Cancellation and Ctrl+C are checked between rounds of that size.
- A failed lookup marks its item and the job continues. Failed items are not retried later;
  upload them again.
- Every 1,000 results a CSV part is written to `media/save/<job id>/`. Part *k* is built from
  the database (results in processing order), so an interrupted job skips nothing.
- Finished jobs expire; a `post_delete` signal removes their files.

## Provider requests

`GET {OSCE_FUP_BASE}/ficha/{ruc}/resumen`, then `GET {OSCE_PERFILPROV_BASE}/ficha/{ruc}` for
contacts. Timeouts, connection errors, 429 and 5xx are retried with exponential backoff
(1, 2, 4 s...). A response counts only if it is a JSON object whose `resultadoT01.codigo` is
`00`.

Request starts are spaced by `OSCE_MAX_REQUESTS_PER_SECOND` in each process.

A single lookup is synchronous: while the provider is slow, the web request waits.
