# Quickstart: SmartLib Scaffold Validation

## Prerequisites

- Python 3.12 or later and uv.
- PostgreSQL 15 or 16 with a database role permitted to install `btree_gist` (or an administrator-provisioned extension).
- Repository checked out with the existing `src/pyproject.toml` and `src/uv.lock`.

## Configure and install

From the repository root, configure the local environment with `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, and `DJANGO_SETTINGS_MODULE=config.settings`. Do not commit credentials.

```powershell
Set-Location .\src
uv sync --locked --all-groups
```

## Validate project and migrations

```powershell
python manage.py check
python manage.py migrate --noinput
python manage.py showmigrations
pytest
flake8 config smartlib tests manage.py
```

Expected outcomes: Django system checks pass; the extension migration appears before the initial schema migration; all twelve tables are installed; PostgreSQL accepts adjacent booking intervals and rejects overlapping PENDING/APPROVED bookings for the same room; the focused unit/integration suite and lint command pass.

The matching CI job runs from the repository root checkout but executes project commands with `working-directory: ./src` and a PostgreSQL 16 service. See [the data model](./data-model.md) and [migration workflow in the plan](./plan.md#postgresql-migration-workflow).
