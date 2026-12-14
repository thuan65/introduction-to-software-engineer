# Implementation Plan: SmartLib Modular Monolith Scaffold

**Branch**: `001-smartlib-modular-monolith` | **Date**: 2026-12-14 | **Spec**: [spec.md](./spec.md)

## Summary

Create the SmartLib Django modular-monolith scaffold entirely beneath the existing top-level `src/` directory. Preserve its `pyproject.toml` and `uv.lock`, establish distinct presentation, service, and integration adapter modules, define the twelve PostgreSQL domain entities, and apply an ordered PostgreSQL migration workflow: enable `btree_gist` before creating the booking exclusion constraint. Add GitHub Actions CI at the repository root with every project command running in `./src`, backed by PostgreSQL 16.

## Technical Context

**Language/Version**: Python 3.12 minimum, compatible with Django 6.1.4 and declared by `src/pyproject.toml`.

**Primary Dependencies**: Existing `src/pyproject.toml` dependencies: Django (`>=6.1.4`), psycopg 3 binary, python-dotenv, Gunicorn, and WhiteNoise. Existing development group supplies pytest, pytest-django, pytest-cov, Playwright, Black, and Flake8.

**Storage**: PostgreSQL 15/16; PostgreSQL 16 will be used in CI. PostgreSQL environment variables are read by Django settings; no SQLite substitute is used for migration or exclusion-constraint validation.

**Testing**: pytest with pytest-django, Django system checks, migration application, and Flake8. Project commands run from `src/`. Focused PostgreSQL tests validate the BR-05 exclusion behavior.

**Target Platform**: Linux CI runner and a Python 3.11+ server environment.

**Project Type**: Server-rendered Django web application, with one repository-local project rooted at `src/`.

**Performance Goals**: This scaffold defines architecture and database integrity. Feature-level response-time targets remain governed by the specification and are not benchmarked by scaffolding.

**Constraints**: No Django source or project configuration at repository root; no `src/src/`; root `config/urls.py` delegates using `include()` only; business behavior is limited to declarations/signatures/docstrings; CI uses `working-directory: ./src`; integrations remain behind interfaces; PostgreSQL enforces BR-05.

**Scale/Scope**: One Django project, one `smartlib` application, twelve domain tables, service and adapter contracts for UC-01–UC-16 / BR-01–BR-06, and one CI job.

## Constitution Check

| Principle | Gate | Design evidence |
|---|---|---|
| Modular monolith and Django MVT | Pass | A single `config` project and `smartlib` app, with presentation, services, models, and adapters in distinct modules. |
| All application files under `/src` | Pass | The complete tree below is rooted at `src/`; only `.github/workflows/ci.yml` and planning artifacts are outside it. |
| Business rules stay in service/domain layer | Pass | View and template contracts delegate; business behavior is not implemented in the scaffold. |
| External systems hidden behind interfaces | Pass | IdP, email outbox, and local VLM integrations expose interfaces and adapter classes. |
| Double-booking prevention in application and database layers | Pass | Service contract records transactional room locking; PostgreSQL migration adds the GiST exclusion constraint. |
| SSR, no separate SPA | Pass | Django templates and server-rendered views are the only presentation path. |

No constitution violations or unresolved design choices block Phase 1.

## Project Structure

### Documentation (this feature)

```text
specs/001-smartlib-modular-monolith/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
    ├── services.md
    ├── adapters.md
    └── presentation.md
```

### Source Code

```text
src/
├── manage.py
├── pyproject.toml                 # Existing project/dependency manifest
├── uv.lock                        # Existing locked dependency graph
├── pytest.ini
├── .flake8
├── config/
│   ├── __init__.py
│   ├── settings.py                # Reads environment-specific settings from env
│   ├── urls.py                    # include() route delegation only
│   ├── asgi.py
│   └── wsgi.py
├── smartlib/
│   ├── __init__.py
│   ├── apps.py
│   ├── models.py                  # All twelve domain models
│   ├── middleware.py              # AuthAndRBACMiddleware
│   ├── urls_auth.py
│   ├── urls_student.py
│   ├── urls_librarian.py
│   ├── urls_ai.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── booking_service.py
│   │   ├── approval_strategy.py
│   │   ├── room_service.py
│   │   ├── auth_service.py
│   │   └── ai_assistant_service.py
│   ├── adapters/
│   │   ├── __init__.py
│   │   ├── auth_adapter.py
│   │   ├── notification_adapter.py
│   │   └── vlm_client.py
│   ├── views/
│   │   ├── __init__.py
│   │   ├── auth.py
│   │   ├── student.py
│   │   ├── librarian.py
│   │   └── ai.py
│   └── migrations/
│       ├── __init__.py
│       ├── 0001_enable_btree_gist.py
│       └── 0002_initial.py
├── templates/
│   └── base.html
└── tests/
    ├── conftest.py
    ├── unit/
    │   └── test_module_contracts.py
    └── integration/
        └── test_booking_exclusion.py

.github/
└── workflows/
    └── ci.yml
```

**Structure Decision**: Use the existing `src/` as the Python project root, not as a parent of another `src/`. Keep package configuration and locked dependencies there; place settings and routing in `config/`, all domain and layered code in `smartlib/`, shared templates and tests alongside them, and the sole repository-root project-level configuration at `.github/workflows/ci.yml`.

## PostgreSQL Migration Workflow

1. Configure each environment using the same explicit database environment variables (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`) and `DJANGO_SETTINGS_MODULE=config.settings`. Keep credentials out of tracked files.
2. Ensure PostgreSQL 15/16 is available. The migration database role must be allowed to create `btree_gist`; if a managed production role cannot install extensions, provision `CREATE EXTENSION IF NOT EXISTS btree_gist` using the database administrator before running Django migrations.
3. Migration `0001_enable_btree_gist` uses Django's `BtreeGistExtension` operation. It runs before any model migration that installs the exclusion constraint and is safe when the extension already exists.
4. Migration `0002_initial` creates the twelve tables and their declared foreign keys, uniqueness/check constraints, and indexes. The `Booking` model's exclusion constraint is generated/applied only after migration `0001`.
5. The exclusion constraint uses GiST with room equality and overlap of the half-open interval `[start_time, end_time)`, restricted to statuses `PENDING` and `APPROVED`. The database expression must represent `tstzrange(start_time, end_time, '[)')`; this permits adjacent bookings while rejecting genuine overlaps. Enabling `btree_gist` supplies GiST equality support for the scalar room identifier.
6. Apply and verify from `src/` using `python manage.py migrate --noinput`, `python manage.py showmigrations`, and the focused PostgreSQL integration test. The test attempts conflicting active rows and verifies rejection, then verifies adjacent intervals and non-active statuses do not conflict.
7. Rollback follows migration dependency order: remove schema objects using the extension before attempting extension removal. On shared/managed databases, treat extension lifecycle as administrator-managed and do not remove an extension still used by other objects.

## CI Design

- Trigger on pushes, pull requests, and manual dispatch.
- Use an Ubuntu runner with the repository-pinned Python 3.14 and PostgreSQL 16 as a healthy service container (`pg_isready` health check; expose port 5432 to the runner).
- Set PostgreSQL test credentials and database host/port as job environment variables consumed by `config.settings`.
- Set job-level `defaults.run.working-directory: ./src`; checkout still occurs at repository root so `.github/workflows/ci.yml` is discoverable.
- Install the project and development dependency group from the existing lock with `uv sync --locked --all-groups`.
- Run Django checks, apply migrations against the service database, run pytest (including PostgreSQL integration coverage), and run Flake8. Explicitly target project source/configuration paths so dependency environments are not linted.
- CI validates that the workflow can find the project and apply `btree_gist` plus the BR-05 constraint using the same migration graph intended for deployment.

## Complexity Tracking

No constitution exceptions or additional architectural components are introduced.
