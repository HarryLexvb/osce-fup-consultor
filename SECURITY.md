# Security

## Reporting a problem

Write to the maintainer (address in the README). Do not put credentials or personal data in
a public issue.

## Incident: malicious code in commit `[omitido]`

Commit `[omitido]` (dated 2026-04-13) added code that is not
part of the application:

| File | What it did | SHA-256 |
|---|---|---|
| `.vscode/tasks.json` | Hidden task that ran when the folder was opened in VS Code | `4f827dd29aa477fdaafdd0367959e52c8a20d633b3595844a12e929088b47c8d` |
| `.vscode/settings.json` | Allowed automatic tasks | `a71c748e12a9243599be57cbec2b69d4570cd94b4e364f19eccd9cd676ba1ba6` |
| `.vscode/inq` | Obfuscated JavaScript run by that task with Node | `6a64df47c1b6dffdf7f4239dfc961d100c0393f7890343bde57c7b317264fe00` |
| `utils/session.py`, `osce_fup_portal/utils/session.py` | Loader imported by `manage.py` and `asgi.py`; takes code from an Ethereum transaction and runs it with Node | `70d455ff8fdecf2265c4251f7ccc50b46d6387c5547eb16cdd1e36a70275d12d` |

The same commit added `.gitignore` rules that hid helper batch files, and `install_windows.bat`
ran `manage.py migrate`, which was enough to start the loader. The author shown on the commit
proves nothing about who wrote it.

The downloaded payload was **not** analysed or executed, so what it does is unknown.

### What was done

All of the files and imports above were removed, along with the other `.vscode` files.
`fup_consult/tests/test_hygiene.py` fails if they or the same techniques come back. These
tests catch a repeat of what is known; they do not prove that a machine or repository is clean.

**Two different things:**

- **This clean tree** starts without the original history. It contains no loader and no real
  data file.
- **The original GitHub repository and its clones** keep the old history, including the loaders
  and the spreadsheet described below. That was not changed. Do not check out or open those
  revisions, and do not copy them into the new history.

### What is verified and what is not

| Statement | Status |
|---|---|
| The listed files and imports are absent from this source tree | Verified statically and by tests |
| What the downloaded payload does | Not determined |
| Whether it ran on a particular computer | Cannot be determined from the repository |
| Other copies, forks or other repositories | Not examined |

### The clone used for the cleanup

The maintainer reports that it was only cloned: it was not opened in VS Code and nothing in it
was run before the loaders were removed, and no execution was observed during the cleanup.
This is a statement about that clone only. It does not show that the computer is clean, and it
says nothing about other copies.

### If you ran the project or opened it in VS Code since April 2026

This includes `manage.py` (any command), the ASGI application, `install_windows.bat` or
simply opening the folder with automatic tasks allowed. Assume the machine is compromised:

1. Disconnect it and do not type credentials on it.
2. From a different, trusted device, revoke and replace: Git hosting tokens and SSH keys,
   cloud and CI/CD keys, package registry tokens, browser-saved passwords and active sessions,
   database and `.env` secrets, and the keys of any cryptocurrency wallet on that machine.
3. Review recent activity on those accounts, including unexpected commits and force pushes
   in your other repositories.
4. Reinstall the operating system. Deleting these files does not undo what already ran.

## Data exposed in the history

`excel test/prueba 1.xlsx` (removed) holds thousands of RUC numbers that appear to be real
operational data. It remains in the original repository history. Rewriting or
replacing that history cannot recall copies already made.

## Open advisory: Gunicorn CVE-2026-157163

Checked 2026-12-27. **No fixed release is available. The affected feature is not used here.**

| Evidence | Finding |
|---|---|
| CVE record (assigner: VulDB), published 2026-12-22 | Information disclosure in `DirtyStreamIterator._read_next_chunk` (Dirty Arbiters); lists 27.0.0 and 27.0.1; CVSS 3.1 5.3; says the vendor did not respond and an exploit is public |
| NVD | Same text and score |
| GitHub advisory `GHSA-x66p-26pg-5j4f` | Unreviewed, with no package or version range. So `pip-audit` and OSV do not report it |
| PyPI | 27.0.1 (locked here) is the latest release |
| Gunicorn project | No security advisory, matching issue or later change to `gunicorn/dirty` found |
| VulDB detail pages | Could not be read (HTTP 403). The exact mechanism and preconditions are **unconfirmed** |

**Applicability.** The function exists in the installed package. Using it needs a dirty
arbiter (`--dirty-workers` above 0 and a `--dirty-app`, both off by default) and application
code that streams from it through `gunicorn.dirty`. This application configures neither and
imports nothing from it. That it serves WSGI is not, by itself, the reason.

**Measures.** The container command sets `--dirty-workers 0`, which overrides configuration
files and `GUNICORN_CMD_ARGS`, and `--no-control-socket`. A test fails if that changes. In a
running container only the master and its two workers existed.

**Still to do.** Update when the project publishes a fixed release or statement. Do not enable
Dirty Arbiters meanwhile. Downgrading is not a known remedy: the feature is older than 27.0
and its exposure there is unknown. If policy forbids any open CVE, another WSGI server would
have to be evaluated.

## Security model

The application is meant to run on the user's own computer or for a few trusted staff.
Trusted: the operator, the machine and the configured provider address. Not trusted:
uploaded files, provider responses and remote visitors.

| Risk | Protection |
|---|---|
| Weak configuration | No default secret key; `DEBUG` off unless enabled; explicit hosts |
| Unauthorised access | Same computer or staff only; batches limited to their owner |
| Cross-site requests and script injection | CSRF on every change, escaping, `textContent`, CSP, frame denial |
| Hostile spreadsheets | `.xlsx` only, size and row limits, `defusedxml`, parsed in memory |
| Oversized requests | Refused from their declared length before anything reads them |
| Spreadsheet formulas | Provider text is prefixed so it cannot run |
| Runaway requests | Rate, concurrency and active-batch limits, bounded retries, timeouts |
| Personal data | Numbers and email addresses masked in logs; batches expire |
| Vulnerable dependencies | Versions pinned with hashes; audit in CI |

Data is not encrypted by the application. Known gaps are listed in
[docs/OPERATIONS.md](docs/OPERATIONS.md#known-limits).
