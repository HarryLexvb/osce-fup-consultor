<div align="center">
  <h1>OSCE FUP Consultor</h1>
  <p>A Django-based web application for querying Peruvian government supplier records and exporting structured results.</p>
  <p>
    <img src="https://img.shields.io/badge/Python-3.11--3.13-3776AB?logo=python" alt="Python">
    <img src="https://img.shields.io/badge/Django-5.2_LTS-092E20?logo=django" alt="Django">
    <img src="https://img.shields.io/badge/Bootstrap-5.3-7952B3?logo=bootstrap" alt="Bootstrap">
    <img src="https://img.shields.io/badge/SQLite-database-003B57" alt="SQLite">
    <img src="https://img.shields.io/badge/Docker-supported-2496ED?logo=docker" alt="Docker">
    <img src="https://img.shields.io/badge/pytest-tests-0A9EDC" alt="pytest">
    <a href="LICENSE">
      <img src="https://img.shields.io/badge/License-MIT-green" alt="MIT License">
    </a>
  </p>
  <p>
    <a href="#features">Features</a> ·
    <a href="#screenshots">Screenshots</a> ·
    <a href="#quick-start">Quick start</a> ·
    <a href="#usage">Usage</a> ·
    <a href="#architecture">Architecture</a> ·
    <a href="#development">Development</a> ·
    <a href="#documentation">Documentation</a>
  </p>
</div>

OSCE FUP Consultor is a lightweight web application designed to query public records of Peruvian government suppliers using their RUC (tax identification number), display structured information, and export results to Excel.

The application supports individual lookups and spreadsheet-based batch processing. Its user interface is available in Spanish.

This is an independent project and is not affiliated with or endorsed by OSCE/OECE or SUNAT.

> [!WARNING]
> This application has **not been tested against the live OSCE/OECE or SUNAT services**. Verification has been performed exclusively with mocked responses and a local fake provider. Confirm that automated access is permitted before using the application against a live service.

> [!IMPORTANT]
> If you cloned or ran this repository before the documented security cleanup, read [SECURITY.md](SECURITY.md) before opening or executing the previous revision. An earlier revision contained code that ran on your machine.

## Features

| Feature | Description |
| --- | --- |
| Individual lookup | Retrieve a supplier's public record using an 11-digit RUC. |
| Supplier information | Display general information, partners, shareholders, legal representatives, and administrative bodies. |
| Contact information | Display available phone numbers and email addresses when the secondary request succeeds. |
| Excel export | Export an individual supplier record into a structured XLSX workbook. |
| Batch processing | Process an uploaded spreadsheet containing RUC values. |
| Progress tracking | Monitor the progress of background processing. |
| Cancellation | Request cancellation of an active batch. |
| Consolidated results | Download batch results in XLSX or CSV format. |
| Access control | Keep batches private to the staff user who uploaded them. |
| Data retention | Automatically delete expired batches according to the retention configuration. |
| Request limits | Apply configured request limits within each process. |

The application does not directly integrate with SUNAT. Fields such as taxpayer status and condition are received from the OSCE/OECE response under the `datosSunat` key.

## Screenshots

The following screenshots were captured locally using a fake provider.

**All displayed information is synthetic. No real supplier records were queried.**

### Individual lookup

<table>
  <tr>
    <th width="50%">Search form</th>
    <th width="50%">Supplier record</th>
  </tr>
  <tr>
    <td width="50%" align="center" valign="top">
      <img src="https://github.com/user-attachments/assets/dbd043be-5e58-4e27-b904-ee977d5bcd9a" width="100%" alt="Supplier search form">
    </td>
    <td width="50%" align="center" valign="top">
      <img src="https://github.com/user-attachments/assets/788e6de8-f37c-47d2-a73f-a25a35b2c825" width="100%" alt="Supplier record with synthetic data">
    </td>
  </tr>
</table>

### Batch processing

<table>
  <tr>
    <th width="50%">Batch results</th>
    <th width="50%">Batch history</th>
  </tr>
  <tr>
    <td width="50%" align="center" valign="top">
      <img src="https://github.com/user-attachments/assets/78b2a2b3-c69e-45ef-ad0c-2e456e2503e1" width="100%" alt="Completed batch with synthetic data">
    </td>
    <td width="50%" align="center" valign="top">
      <img src="https://github.com/user-attachments/assets/46ea5cff-c91f-4da8-bde8-8a5c42a9a892" width="100%" alt="Batch processing history">
    </td>
  </tr>
</table>

## Quick start

### Requirements

- Python 3.11, 3.12, or 3.13.
- Git.
- Outbound HTTPS access to the provider for authorized live use.
- Internet access from the browser to load Bootstrap resources.
- Docker and Docker Compose, if using the containerized setup.

The exact Python dependency versions are recorded in `uv.lock`.

### 1. Create the environment and install dependencies

<details open>
  <summary><strong>Windows — PowerShell</strong></summary>

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.txt
Copy-Item .env.example .env
```

Generate a Django secret key:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(50))"
```

Copy the generated value into the `DJANGO_SECRET_KEY` variable in `.env`.

</details>

<details>
  <summary><strong>Linux</strong></summary>

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements.txt
cp .env.example .env
```

Generate a Django secret key:

```bash
.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Copy the generated value into the `DJANGO_SECRET_KEY` variable in `.env`.

</details>

### 2. Initialize the database

Windows:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
```

Linux:

```bash
.venv/bin/python manage.py migrate
```

### 3. Start the application

Windows:

```powershell
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Linux:

```bash
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

Open the application in your browser:

[http://127.0.0.1:8000/](http://127.0.0.1:8000/)

### 4. Start the batch worker

Batch processing requires a separate worker process.

Open a second terminal from the project directory and execute the appropriate command.

Windows:

```powershell
.\.venv\Scripts\python.exe manage.py run_batches
```

Linux:

```bash
.venv/bin/python manage.py run_batches
```

Without an active worker, uploaded batches remain queued.

> [!NOTE]
> Django's `runserver` command is intended for local development. See [Operations](docs/OPERATIONS.md) and [Deployment](docs/DEPLOYMENT.md) before exposing the application to other machines.

## Usage

### Individual lookup

1. Open the application in your browser.
2. Enter an 11-digit RUC.
3. Click **Consultar**.
4. Review the available supplier information.
5. Click **Descargar Excel** to export the record.

The Excel download performs a new request to the provider and generates a workbook containing one sheet per information section.

Individual lookup results are not persisted by the application.

### Batch processing

Open **Carga Masiva** and upload an `.xlsx` workbook.

The workbook must follow these requirements:

| Property | Requirement |
| --- | --- |
| File format | `.xlsx` |
| RUC column | First column |
| Header | First row |
| Default maximum file size | 2 MB |
| Default maximum rows | 50,000 |

Invalid and duplicate values are skipped and counted.

The batch interface displays processing progress and allows the user to request cancellation through **Cancelar procesamiento**.

Cancellation takes effect after the lookups already in progress.

### Batch results

| Successful supplier records | Output format |
| --- | --- |
| Up to 10,000 | XLSX with a summary and four tables |
| More than 10,000 | CSV containing the corresponding information sections |

A value of **No disponible** in the phone or email columns indicates that the secondary request failed. It does not confirm that the supplier has no contact information.

Previous batches can be accessed through:

[http://127.0.0.1:8000/batch/](http://127.0.0.1:8000/batch/)

Batch access is restricted to the staff user who uploaded the file.

## Docker

The application also supports a containerized setup.

```bash
docker compose up --build
```

Docker Compose starts the web application and the batch worker.

The application is available at:

[http://127.0.0.1:8001/](http://127.0.0.1:8001/)

A staff account is required. See the [Docker configuration guide](docs/OPERATIONS.md#docker) for setup and operational instructions.

## Architecture

The application follows a conventional Django architecture with a dedicated service layer, a separate background worker, and local persistence for batch processing.

### Technology stack

| Component | Technology |
| --- | --- |
| Programming language | Python 3.11–3.13 |
| Web framework | Django 5.2 LTS |
| Frontend | Bootstrap 5.3 |
| Icons | Bootstrap Icons |
| HTTP client | httpx |
| Excel processing | openpyxl |
| Database | SQLite |
| Background processing | Django management command |
| Testing | pytest |
| Dependency management | uv |
| Containers | Docker Compose |

Bootstrap and Bootstrap Icons are loaded from jsDelivr using integrity hashes.

Exact Python dependency versions are maintained in `uv.lock`.

### System architecture

```mermaid
flowchart TD
    A["Web browser"] --> B["Django views"]

    subgraph Single["Individual lookup"]
        B --> C["FUPService"]
        C --> D["OSCEClient"]
        D --> E["OSCE/OECE provider"]
        E --> D
        C --> F["Supplier information and Excel export"]
    end

    subgraph Batch["Batch processing"]
        B --> G["Workbook validation"]
        G --> H[("SQLite database")]
        I["Background worker: run_batches"] --> J["BatchProcessor"]
        J --> H
        J --> C
        J --> K["Exporters"]
        K --> L["Result files in media/"]
    end

    F --> A
    L --> B
```

### Data flow

#### Individual lookup

1. The browser submits a RUC.
2. Django processes the request through the service layer.
3. The HTTP client queries the provider.
4. The response is processed and displayed.
5. Results may be exported to Excel.

Individual lookups are not stored in the database.

#### Batch processing

1. A staff user uploads a spreadsheet.
2. The workbook is validated in memory.
3. The batch and its input records are saved to SQLite.
4. The background worker processes the queued batch.
5. Results are stored and consolidated into an output file under `media/`.
6. The batch owner downloads the generated file.
7. Finished batches expire after 30 days by default.

See [Architecture documentation](docs/ARCHITECTURE.md) for additional implementation details.

## Limitations

- The application uses two JSON endpoints consumed by the public OSCE/OECE portal.
- These endpoints are not part of a documented, versioned API.
- The provider may change or discontinue its endpoints without notice.
- Offline tests cannot detect changes to the live service.
- Contract history is not retrieved.
- The `Experiencia` worksheet in an individual Excel export is empty.
- Batch processing requires an active background worker.
- Request limits are enforced per process, not globally across multiple processes.
- The application is designed for one operator or a small trusted team using a single machine, SQLite, and one worker.

## Development

Development dependencies are managed using `uv`.

### Install dependencies

```bash
uv sync --locked
```

### Run tests

```bash
uv run pytest
```

The test suite operates offline.

Provider requests are mocked, and neither OSCE/OECE nor SUNAT is contacted during testing.

For linting, type checking, dependency checks, and contribution guidelines, see [CONTRIBUTING.md](docs/CONTRIBUTING.md).

## Project status

The application is ready for production-readiness review, but it has not been deployed or validated against live services.

| Area | Documented status |
| --- | --- |
| Application verification | Mocked responses and local fake provider |
| Automated testing | Offline |
| Live OSCE/OECE validation | Not performed |
| Live SUNAT validation | Not performed |
| Production deployment | Not performed |
| Production-readiness review | Pending |

See [Deployment](docs/DEPLOYMENT.md) for the verification scope, deployment requirements, and outstanding decisions.

A third-party Gunicorn security advisory is documented in [SECURITY.md](SECURITY.md#open-advisory-gunicorn-cve-2026-157163).

Consult that document for its current resolution status.

## Security and data privacy

The application processes supplier records that may contain personal information, including:

- Names.
- Identity document numbers.
- Phone numbers.
- Email addresses.

Batch results are stored in the local database and the `media/` directory until they expire or are manually deleted.

When operating the application:

- Use collected information only for an authorized and lawful purpose.
- Respect the provider's terms of use and applicable Peruvian data protection requirements.
- Restrict access to the database and generated files.
- Do not commit exported records to version control.
- Do not expose credentials or personal information in public repositories.
- Do not share exported data without appropriate authorization.

For information about stored data, retention, and operational requirements, see [Operations](docs/OPERATIONS.md#stored-data).

For information about the previous security incident and known security advisories, see [SECURITY.md](SECURITY.md).

## Documentation

| Document | Description |
| --- | --- |
| [Architecture](docs/ARCHITECTURE.md) | Application design, components, and data flow. |
| [Operations](docs/OPERATIONS.md) | Configuration, usage, Docker, and data management. |
| [Deployment](docs/DEPLOYMENT.md) | Production requirements and verification status. |
| [Contributing](docs/CONTRIBUTING.md) | Development workflow and quality checks. |
| [Changelog](docs/CHANGELOG.md) | Project changes and version history. |
| [Security](SECURITY.md) | Security incident information and known advisories. |

## License

Distributed under the [MIT License](LICENSE).

## Author

**Harold Alejandro Villanueva Borda**

- [GitHub](https://github.com/HarryLexvb)
- harrylex8@gmail.com
