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

## Running tests

```bash
python manage.py test
```

## Project structure

| Folder | Purpose |
|---|---|
| `config/` | Project settings and main URL configuration |
| `accounts/` | Users, roles, authentication, system setup |
| `repositories/` | Repositories, tags, search (Explore) |
| `organizations/` | Organizations, members, teams |
| `templates/` | Shared HTML templates |
| `static/` | Shared CSS, JavaScript and images |