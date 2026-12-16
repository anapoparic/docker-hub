# Docker Hub

A simplified Docker Hub platform built with Django for the Software Configuration Management course.

## Requirements

- Python 3.12+
- Git

## Local setup

1. Clone the repository and enter the project folder:
   ```bash
   git clone <repository-url>
   cd docker-hub
   ```
2. Create and activate a virtual environment:
   ```bash
   python -m venv venv
   venv\Scripts\activate        # Windows (cmd)
   venv\Scripts\Activate.ps1    # Windows (PowerShell)
   source venv/bin/activate     # Linux / macOS
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Create the `.env` file from the template:
   ```bash
   copy .env.example .env       # Windows
   cp .env.example .env         # Linux / macOS
   ```
5. Apply migrations and start the server:
   ```bash
   python manage.py migrate
   python manage.py runserver
   ```
6. Open http://127.0.0.1:8000

## Running tests and code checks

Install the development tools once:

```bash
pip install -r requirements-dev.txt
```

Run the same checks as CI:

```bash
ruff check .                    # errors and import order (ruff check . --fix fixes most of them)
black --check .                 # formatting (black . reformats the code)
pytest                          # all tests
pytest -m "not integration"     # unit tests only
pytest -m integration           # integration tests only (endpoints, APIClient)
pytest --cov --cov-report=term  # tests with a coverage report
```

Mark endpoint tests with `@pytest.mark.integration`; everything else counts as a unit test.

Locally the tests use SQLite. When `POSTGRES_DB` is set (as in CI), Django uses PostgreSQL
with the `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST` and `POSTGRES_PORT` variables.

## Continuous integration

`.github/workflows/pr-develop.yml` runs on every pull request to `develop`:
lint (ruff, black) → PostgreSQL and Redis services → migration check → unit tests →
integration tests → coverage report (shown in the run summary and uploaded as an artifact).
A pull request can be merged only when this workflow passes.

## Project structure

| Folder | Purpose |
|---|---|
| `config/` | Project settings and main URL configuration |
| `accounts/` | Users, roles, authentication, system setup |
| `repositories/` | Repositories, tags, search (Explore) |
| `templates/` | Shared HTML templates |
| `static/` | Shared CSS, JavaScript and images |
