# Research: SmartLib Modular Monolith Scaffold

**Date**: 2026-12-14

## Decisions

### Project root and dependency workflow

- **Decision**: Treat the existing `src/` directory as the project root and preserve its `pyproject.toml` and `uv.lock` as the dependency sources. Align the Python minimum with Django 6.1.4's Python 3.12+ requirement.
- **Rationale**: The repository already has a managed project and lockfile at `src/`; creating a nested project would violate the requested layout and duplicate dependency management.
- **Alternatives considered**: Move project files to the repository root or create `src/src/`; both violate the feature scope.

- **Compatibility adjustment**: The original manifest declared Python 3.11+, while Django 6.1.4 requires Python 3.12+. The project minimum is set to Python 3.12, and CI uses the repository-pinned Python 3.14 runtime so the locked installation is satisfiable.

### PostgreSQL booking overlap protection

- **Decision**: Install `btree_gist` in a dedicated first migration and make the initial schema migration depend on it. Represent the booking interval as `tstzrange(start_time, end_time, '[)')`; add a GiST exclusion constraint on room equality and interval overlap for `PENDING` and `APPROVED`.
- **Rationale**: Django documents `ExclusionConstraint` as a PostgreSQL constraint implemented with GiST and says the `btree_gist` extension is required for scalar equality operators. An explicit dependency guarantees that the operator class exists before the constraint is installed. Half-open intervals allow back-to-back bookings.
- **Alternatives considered**: Rely solely on service-side overlap checks, which cannot guarantee integrity under concurrent writes; use a range field instead of the required start/end fields, which diverges from the specified schema; install the extension manually everywhere, which makes development and CI migrations less reproducible.
- **Operational caveat**: Installing extensions can require database privileges. Django's `BtreeGistExtension` migration is used where the migration role has permission; restricted managed environments must provision the extension administratively before migrations.

### PostgreSQL test service

- **Decision**: Run integration and migration validation against a PostgreSQL 16 GitHub Actions service container with a readiness health check.
- **Rationale**: The GiST constraint and extension are PostgreSQL-specific and cannot be verified against SQLite. GitHub documents service containers for databases and requires port publishing when jobs run directly on hosted runners.
- **Alternatives considered**: Use SQLite or mock constraint behavior, which would not validate actual database enforcement; use an externally hosted test database, which adds secrets and non-deterministic dependencies to CI.

### CI dependency installation and working directory

- **Decision**: Install via `uv sync --locked --all-groups` from `./src`, then run Django checks, migrations, tests, and Flake8 with `defaults.run.working-directory: ./src`.
- **Rationale**: The existing uv manifest and lock define application and test dependencies. Job-level working directory keeps all project commands anchored to the requested top-level source directory while workflow discovery stays repository-root-relative.
- **Alternatives considered**: Add a second requirements file or install packages ad hoc; that would duplicate existing dependency metadata.

## References

- Django 5.2 PostgreSQL constraints: https://docs.djangoproject.com/en/5.2/ref/contrib/postgres/constraints/
- Django 5.2 PostgreSQL migration operations and `BtreeGistExtension`: https://docs.djangoproject.com/en/5.2/ref/contrib/postgres/operations/
- Django 5.2 PostgreSQL range fields: https://docs.djangoproject.com/en/5.2/ref/contrib/postgres/fields/
- PostgreSQL `btree_gist`: https://www.postgresql.org/docs/current/btree-gist.html
- PostgreSQL range types: https://www.postgresql.org/docs/current/rangetypes.html
- GitHub Actions service containers: https://docs.github.com/en/actions/tutorials/use-containerized-services/use-docker-service-containers
