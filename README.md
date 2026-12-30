# Docker Hub

A simplified Docker Hub platform built with Django for the Software Configuration Management course.

## Architecture

The application runs as five containers orchestrated with Docker Compose:

| Service | Image | Purpose |
|---|---|---|
| `nginx` | `nginx:1.27-alpine` | Reverse proxy and static files, the only entry point (port 80) |
| `web` | built from `Dockerfile` | Django application served by Gunicorn |
| `db` | `postgres:16` | PostgreSQL database |
| `redis` | `redis:7-alpine` | In-memory cache |
| `registry` | `registry:2` | Container registry (CNCF Distribution) that stores the pushed images |
| `elasticsearch` | `elasticsearch:9.6.0` | Stores the application logs and makes them searchable |
| `log-shipper` | built from `Dockerfile` | Sends new lines of the application log to Elasticsearch every 30 seconds |
## Getting the code

```bash
git clone <repository-url>
cd docker-hub
```

Create the `.env` file from the template:

```bash
copy .env.example .env       # Windows
cp .env.example .env         # Linux / macOS
```

## Running with Docker (recommended)

### Requirements

- Docker Desktop (or Docker Engine with Docker Compose)

### Steps

1. Set `SECRET_KEY`, `POSTGRES_PASSWORD` and `REDIS_PASSWORD` in `.env`.
   Use letters and digits only for `REDIS_PASSWORD`.
2. Build and start all containers:
   ```bash
   docker compose up --build -d
   ```
3. Open http://localhost

On startup, the `web` container automatically applies migrations, creates the superadmin (only the first time) and collects static files.

### Superadmin

On the first start, a superadmin account is created with a random password:

- Username: `admin` (change it with `SUPERADMIN_USERNAME` in `.env` before the first start)
- Password: written to **`secrets/superadmin_password.txt`** in the project folder

Log in at http://localhost/accounts/login/. On the first login the superadmin must change the password; until then every other page redirects to the password change form.

Without Docker, create the superadmin with `python manage.py setup_superadmin`. The password file is in the same place.

The superadmin can also use the Django admin at http://localhost/admin/.

**Lost password file.** The password is created only once. If `secrets/` is deleted, the command only reports that the superadmin already exists. Set a new password with:

```bash
docker compose exec web python manage.py changepassword admin   # Docker
python manage.py changepassword admin                           # without Docker
```

**Linux.** The file is created by the container as `root` with permissions `600`, so on Linux you may need `sudo cat secrets/superadmin_password.txt` to read it.

**Existing local database.** Migration `0002` makes email unique. If your local database already has users with the same email (including an empty one), the migration fails. Recreate the local database: `docker compose down -v` (Docker) or delete `db.sqlite3` (without Docker).

### Container registry

Images are pushed to and pulled from our own registry through nginx (`http://localhost/v2/`).
Log in with your account from the website, then push to a repository you created there:

```bash
docker login localhost               # username and password from the website
docker pull alpine
docker tag alpine localhost/<username>/<repository>:1.0
docker push localhost/<username>/<repository>:1.0
docker pull localhost/<username>/<repository>:1.0
```

Docker allows `localhost` without HTTPS, so no certificates are needed for local development.

Who can do what:

| | Public repository | Private repository |
|---|---|---|
| Owner | push, pull | push, pull |
| Other users and anonymous | pull | nothing |

- You can only push to a repository that already exists on the website.
- Official repositories (`localhost/<name>`) can be pulled by everyone and pushed by admins.
- Users who still have to change their password must do it on the website first.

Docker gets a short-lived token (5 minutes) from `http://localhost/token/`, signed with the key in `secrets/registry/`.
The `web` container creates the key on its first start. If you delete `secrets/registry/`, run `docker compose down` and `docker compose up -d`, so a new key is created and the registry uses it.

### Logs and Elasticsearch

The application writes its logs to `logs/app.log` in the `app_logs` volume, one JSON line per event (UTC time, level, logger, message and extra fields such as the user).

The `log-shipper` service sends the new lines to Elasticsearch every `LOG_SHIP_INTERVAL` seconds (default 30), into the `app-logs` index. It remembers how far it got in `logs/.ship_state.json`, so each line is sent once. While Elasticsearch is down, the lines wait in `app.log` and are sent when it is back.

```bash
docker compose exec web tail -n 5 logs/app.log        # newest log lines
docker compose logs log-shipper                       # what the shipper sent
curl "http://localhost:9200/app-logs/_count"          # number of logs in Elasticsearch
```

Elasticsearch runs without a password (local development only), so its port is bound to `localhost`. `app.log` is not rotated. If it ever is, lines written to the old file after the last shipment won't reach Elasticsearch (they stay in that file).

### Useful commands

```bash
docker compose ps                      # list running containers
docker compose logs -f web             # follow logs of the web container
docker compose down                    # stop containers (data is kept)
docker compose down -v                 # stop containers and DELETE all data
```

### Connecting with database tools

Ports are bound to `localhost` only.

| Tool | Host | Port | Credentials |
|---|---|---|---|
| PostgreSQL (e.g. DBeaver) | `localhost` | `5433` | `POSTGRES_USER` / `POSTGRES_PASSWORD` from `.env` |
| Redis (e.g. RedisInsight) | `localhost` | `6379` | password: `REDIS_PASSWORD` from `.env` |
| Elasticsearch (e.g. `curl`) | `localhost` | `9200` | none |

PostgreSQL uses port `5433` to avoid conflicts with a locally installed PostgreSQL.

## Local development (without Docker)

Without Docker, the project uses SQLite and a local memory cache instead of PostgreSQL and Redis.

### Requirements

- Python 3.12+

### Steps

1. Create and activate a virtual environment:
   ```bash
   python -m venv venv
   venv\Scripts\activate        # Windows (cmd)
   venv\Scripts\Activate.ps1    # Windows (PowerShell)
   source venv/bin/activate     # Linux / macOS
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Apply migrations and start the server:
   ```bash
   python manage.py migrate
   python manage.py runserver
   ```
4. Open http://127.0.0.1:8000

## Running tests and code checks

Install the development tools once:

```bash
pip install -r requirements-dev.txt
```

Run the same checks as CI:

```bash
ruff check .                         # errors and import order (ruff check . --fix fixes most of them)
black --check .                      # formatting (black . reformats the code)
python manage.py test                # all tests (unit and integration)
python manage.py test accounts       # tests of one app
coverage run manage.py test          # all tests, measuring coverage
coverage report                      # coverage report after the run above
```

Tests use Django's test tools (`TestCase`, `setUpTestData`, `setUp`, the test `Client`) and live in
each app's `tests/` folder, in files named `test_*.py`.

Locally the tests use SQLite. When `POSTGRES_HOST` is set (as in CI and Docker), Django uses
PostgreSQL with the `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_PORT` variables.

## Frontend

Pages use [Bootstrap 5](https://getbootstrap.com/docs/5.3/). The files are in `static/vendor/bootstrap/`, so the site works without internet access.

- New pages extend `base.html` and use Bootstrap classes (`card`, `btn`, `row`/`col-*` and so on).
- Forms are rendered with [django-bootstrap5](https://django-bootstrap5.readthedocs.io/): `{% load django_bootstrap5 %}` and `{% bootstrap_form form %}`.
- `static/css/style.css` holds only project-specific rules.

Without `DEBUG`, static file names contain a content hash and are cached for a year. With `DEBUG=True` (local Docker), the browser checks for changes on every load, so Ctrl+F5 is not needed.

## Continuous integration

`.github/workflows/pr-develop.yml` runs on every pull request to `develop` or `main` and after each merge into `develop`:

1. **Lint**: ruff and black
2. **Tests**: all unit and integration tests (`python manage.py test`) against PostgreSQL and Redis services, with a migration check and a coverage report (shown in the run summary and uploaded as an artifact)
3. **Docker build**: checks that the application image builds

Lint and Docker build run in parallel; Tests start after lint passes.
A pull request can be merged only when all checks pass.

## Deployment

`.github/workflows/deploy-main.yml` runs after each merge into `main` and when a version tag (`v1.2.3`) is pushed. It can also be started by hand from the Actions tab, but it pushes the image only from `main` or a version tag:

1. **Tests**: the same tests as in CI
2. **Build and push**: builds the Docker image and pushes it to Docker Hub as `<user>/docker-hub:latest`, `<user>/docker-hub:<commit SHA>` and, for a version tag, `<user>/docker-hub:1.2.3`

The image is pushed only if the tests pass. The workflow needs the repository variable `DOCKERHUB_USERNAME` and the secret `DOCKERHUB_TOKEN` (a Docker Hub access token with read and write access).

## Environment variables

| Variable | Description |
|---|---|
| `SECRET_KEY` | Django secret key |
| `DEBUG` | `True` or `False` |
| `ALLOWED_HOSTS` | Comma-separated list of allowed hosts |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | PostgreSQL database, user and password |
| `REDIS_PASSWORD` | Redis password |
| `SUPERADMIN_USERNAME`, `SUPERADMIN_EMAIL` | Username and email of the superadmin created on the first start (default: `admin`, `admin@localhost`) |
| `LOG_LEVEL` | Lowest level that is logged: `DEBUG`, `INFO` (default), `WARNING`, `ERROR` |
| `LOG_DIR` | Folder for `app.log` (default: `logs/` in the project) |
| `LOG_SHIP_INTERVAL` | Seconds between sending new log lines to Elasticsearch (default: `30`) |

`POSTGRES_HOST`, `POSTGRES_PORT` and `REDIS_URL` are set by `docker-compose.yml`.
When `POSTGRES_HOST` is not set, the project uses SQLite. When `REDIS_URL` is not set, it uses a local memory cache.

## Project structure

| Path | Purpose |
|---|---|
| `config/` | Project settings, main URL configuration, logging (JSON formatter, request logging middleware) |
| `accounts/` | Users, roles, authentication, system setup |
| `repositories/` | Repositories, tags, search (Explore) |
| `registry_auth/` | Token server for `docker login`, push and pull, and its signing keys |
| `analytics/` | Sending the application log to Elasticsearch (`ship_logs` command) |
| `templates/` | Shared HTML templates |
| `static/` | Shared CSS, JavaScript and images, Bootstrap in `static/vendor/` |
| `nginx/` | nginx configuration |
| `registry/` | Registry configuration (`config.yml`) |
| `Dockerfile` | Image for the Django application |
| `docker-entrypoint.sh` | Creates the registry keys, runs migrations and `collectstatic` before starting Gunicorn |
| `docker-compose.yml` | All services and how they are connected |
