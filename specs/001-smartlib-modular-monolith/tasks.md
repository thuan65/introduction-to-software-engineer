# Tasks: SmartLib Modular Monolith Scaffold

**Input**: Design documents from `specs/001-smartlib-modular-monolith/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), and [contracts/](./contracts/)

**Organization**: Tasks are grouped by the specification's user stories. Within the story phases, implementation follows the requested layer order: Data → Adapters → Services → Presentation → Tests & CI. Project bootstrap and shared package setup precede those layers.

## Phase 1: Setup

**Purpose**: Establish package and migration discovery points inside the existing top-level `src/`; preserve the existing `src/pyproject.toml` and `src/uv.lock`.

- [X] T001 Create package initializers in `src/config/__init__.py`, `src/smartlib/__init__.py`, `src/smartlib/services/__init__.py`, `src/smartlib/adapters/__init__.py`, `src/smartlib/views/__init__.py`, and `src/smartlib/migrations/__init__.py`; do not create `src/src/` or move the existing project manifests.

---

## Phase 2: Foundational Project Bootstrap

**Purpose**: Create the minimal environment-configured Django project required before the application layers can be added.

- [X] T002 Configure `src/config/settings.py` to read `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, and PostgreSQL `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, and `DB_PORT` from environment variables, set `DATABASES` to Django's PostgreSQL backend, register the SmartLib app, configure server-rendered templates, and set `ROOT_URLCONF` to `config.urls`; align `src/pyproject.toml`'s Python minimum and `src/uv.lock` with Django 6.1.4's Python 3.12+ requirement.
- [X] T003 Create `src/manage.py` to set `DJANGO_SETTINGS_MODULE=config.settings` and dispatch Django's management command.
- [X] T004 Create `src/config/asgi.py` and `src/config/wsgi.py` as Django application entry points using `config.settings`.

**Checkpoint**: Django's project settings and management entry point are rooted at `src/`; the existing dependency manifest and lockfile remain authoritative.

---

## Phase 3: User Story 1 - Establish the Django Application Foundation (Priority: P1) 🎯 MVP

**Goal**: Provide a runnable Django project and SmartLib application without placing Django project files at the repository root.

**Independent Test**: From `src/`, run `python manage.py check`; verify the project and app load with no Django source outside `src/` and no nested `src/src/`.

### Implementation

- [X] T005 [US1] Create `src/smartlib/apps.py` with the SmartLib `AppConfig` and stable application label.
- [X] T006 [US1] Create the initial `src/config/urls.py` routing skeleton with an empty `urlpatterns` so the project can pass startup checks before presentation routes are added; replace it with include-only route delegation in T029.

**Checkpoint**: `python manage.py check` succeeds from `src/` with project configuration separated from environment variables.

---

## Phase 4: User Story 2 - Define the Data Foundation and Conflict Protection (Priority: P1)

**Goal**: Define all twelve domain entities and the PostgreSQL integrity constraints, including the BR-05 double-booking exclusion constraint.

**Independent Test**: Apply the migrations to PostgreSQL 15/16; verify all twelve tables, expected relationships/indexes, and rejection of overlapping PENDING/APPROVED bookings for the same room.

### Data Layer

- [X] T007 [US2] Define `User`, `Student`, `Librarian`, and `Floor` in `src/smartlib/models.py`, using the canonical field definitions in `data-model.md` for `User.user_id`, `User.full_name`, `User.email`, `User.role`, `User.is_active`, `User.created_at`, `Student.user_id`, `Student.student_code`, `Librarian.user_id`, `Librarian.staff_code`, `Floor.floor_number`, and `Floor.floor_plan_url`.
- [X] T008 [US2] Define `Room`, `Equipment`, and `RoomEquipment` in `src/smartlib/models.py`, using the canonical field definitions in `data-model.md` for `Room.room_id`, `Room.floor_number`, `Room.room_number`, `Room.capacity`, `Room.status`, `Room.description`, `Room.photo_url`, `Equipment.equipment_id`, `Equipment.name`, `RoomEquipment.room_id`, and `RoomEquipment.equipment_id`.
- [X] T009 [US2] Define `MaintenancePeriod`, `Booking`, `BookingMember`, `Setting`, and `Notification` in `src/smartlib/models.py`, using the canonical field definitions in `data-model.md` for `MaintenancePeriod.maintenance_id`, `MaintenancePeriod.room_id`, `MaintenancePeriod.start_time`, `MaintenancePeriod.end_time`, `MaintenancePeriod.reason`, `MaintenancePeriod.created_at`, `Booking.booking_id`, `Booking.room_id`, `Booking.representative_id`, `Booking.reviewed_by`, `Booking.start_time`, `Booking.end_time`, `Booking.purpose`, `Booking.member_count`, `Booking.status`, `Booking.status_reason`, `Booking.reviewed_at`, `Booking.created_at`, `Booking.updated_at`, `BookingMember.booking_id`, `BookingMember.student_id`, `Setting.setting_name`, `Setting.setting_value`, `Notification.notification_id`, `Notification.booking_id`, `Notification.recipient_email`, `Notification.type`, `Notification.message`, `Notification.status`, and `Notification.created_at`.
- [X] T010 [US2] Add `src/smartlib/migrations/0001_enable_btree_gist.py` with Django's `BtreeGistExtension` operation so the PostgreSQL extension is available before schema constraints require it.
- [X] T011 [US2] Add `src/smartlib/migrations/0002_initial.py` depending on T010; create all twelve models, their relationships and indexes, and the GiST exclusion constraint over `Booking.room_id`, `Booking.start_time`, `Booking.end_time`, and `Booking.status` that enforces BR-05 for PENDING/APPROVED rows using half-open timestamp ranges.

**Checkpoint**: Applying migrations on PostgreSQL creates the schema only after enabling `btree_gist`; database enforcement rejects conflicting active booking intervals.

---

## Phase 5: User Story 3 - Separate Business and Integration Responsibilities (Priority: P1)

**Goal**: Establish mockable adapter boundaries first, then service contracts that depend on those boundaries and the domain data layer.

**Independent Test**: Import each adapter and service module; verify its specified interfaces and classes exist and contain only declarations, signatures, and UC/BR-referencing docstrings.

### Integration Adapters

- [X] T012 [P] [US3] Define `IAuthAdapter` and `UniversityIdPAdapter` declarations in `src/smartlib/adapters/auth_adapter.py` for UC-01.
- [X] T013 [P] [US3] Define `INotificationSender`, `EmailNotificationSender`, and `EmailOutboxWorker` declarations in `src/smartlib/adapters/notification_adapter.py` for UC-03, UC-06, UC-07, UC-09, UC-13, and BR-06.
- [X] T014 [P] [US3] Define `IVLMClient` and `LocalVLMClient` declarations in `src/smartlib/adapters/vlm_client.py` for UC-14 and UC-15.

### Business Services

- [X] T015 [US3] Define `IApprovalStrategy`, `ManualApprovalStrategy`, and `FCFSApprovalStrategy` declarations in `src/smartlib/services/approval_strategy.py` for UC-03, UC-11, and UC-12.
- [X] T016 [US3] Define the `BookingService` method signatures and UC/BR docstrings in `src/smartlib/services/booking_service.py` for UC-03–UC-07, UC-10, UC-12, and UC-16; include the future transaction/room-locking contract without implementing business logic.
- [X] T017 [P] [US3] Define the `RoomService` method signatures and UC/BR docstrings in `src/smartlib/services/room_service.py` for UC-02, UC-08, and UC-09.
- [X] T018 [P] [US3] Define the `AuthService` method signatures and UC docstrings in `src/smartlib/services/auth_service.py` for UC-01, delegating identity verification through `IAuthAdapter`.
- [X] T019 [US3] Define the `AIAssistantService` method signatures and UC/BR docstrings in `src/smartlib/services/ai_assistant_service.py` for UC-14–UC-16; declare use of `IVLMClient`, `RoomService`, and `BookingService` without implementing I/O or booking logic.

**Checkpoint**: External integrations are replaceable through interfaces and the business service contracts remain independent of Django views.

---

## Phase 6: User Story 4 - Establish Presentation, Security, and Quality Surfaces (Priority: P2)

**Goal**: Add role-oriented SSR view skeletons, routing modules, middleware, and shared template; keep business rules out of presentation code.

**Independent Test**: Resolve the four included route modules, verify the middleware and view skeletons import, and confirm the shared template is discoverable from `src/`.

### Presentation Layer

- [X] T020 [P] [US4] Define the `AuthAndRBACMiddleware` class and request/response method signatures in `src/smartlib/middleware.py`, with UC-01 and role-access docstrings and no inline business-rule implementation.
- [X] T021 [P] [US4] Create authentication view skeleton classes in `src/smartlib/views/auth.py` that delegate to `AuthService` for UC-01.
- [X] T022 [P] [US4] Create student view skeleton classes in `src/smartlib/views/student.py` that delegate room search and booking operations to services for UC-02–UC-06 and UC-10.
- [X] T023 [P] [US4] Create librarian view skeleton classes in `src/smartlib/views/librarian.py` that delegate booking review, approval-mode, room, and maintenance operations to services for UC-07–UC-09 and UC-11.
- [X] T024 [P] [US4] Create AI view skeleton classes in `src/smartlib/views/ai.py` that delegate search, floor-plan Q&A, and booking preparation to `AIAssistantService` for UC-14–UC-16.
- [X] T025 [P] [US4] Create authentication URL patterns in `src/smartlib/urls_auth.py` targeting the auth view skeletons.
- [X] T026 [P] [US4] Create student URL patterns in `src/smartlib/urls_student.py` targeting the student view skeletons.
- [X] T027 [P] [US4] Create librarian URL patterns in `src/smartlib/urls_librarian.py` targeting the librarian view skeletons.
- [X] T028 [P] [US4] Create AI URL patterns in `src/smartlib/urls_ai.py` targeting the AI view skeletons.
- [X] T029 [US4] Replace the temporary route skeleton in `src/config/urls.py` with include-only delegation to `smartlib.urls_auth`, `smartlib.urls_student`, `smartlib.urls_librarian`, and `smartlib.urls_ai`.
- [X] T030 [P] [US4] Create the shared server-rendered base template at `src/templates/base.html` without implementing business rules or client-side SPA behavior.

**Checkpoint**: Role-specific presentation surfaces route through the service layer, and root routing uses includes rather than direct view handlers.

---

## Phase 7: Tests & CI (Cross-Cutting)

**Purpose**: Configure the required test/lint entry points and validate the final layered scaffold against PostgreSQL in GitHub Actions.

- [X] T031 [P] Create `src/pytest.ini` with `config.settings` as the Django settings module and pytest discovery rooted at `src/tests/`; create `src/.flake8` with project lint configuration.
- [X] T032 Create `src/tests/conftest.py` with shared pytest-django fixtures that use the configured PostgreSQL test database without requiring external IdP, SMTP, or VLM services.
- [X] T033 Create `src/tests/unit/test_module_contracts.py` to verify the twelve model classes, required adapter/service declarations, role route modules, middleware, and template path are present and importable.
- [X] T034 Create `src/tests/integration/test_booking_exclusion.py` to validate the PostgreSQL BR-05 constraint: overlapping active intervals for one room fail, adjacent intervals succeed, and non-active booking statuses do not conflict.
- [X] T035 Create `.github/workflows/ci.yml` with an Ubuntu runner, repository-pinned Python 3.14, PostgreSQL 16 service and readiness health check, PostgreSQL environment variables, and `defaults.run.working-directory: ./src`; install via `uv sync --locked --all-groups`, then run Django checks, migrations, pytest, and Flake8.

**Final Checkpoint**: Validate the commands in [quickstart.md](./quickstart.md) from `src/` and confirm the GitHub Actions workflow uses the same PostgreSQL migration path.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies; package initializers preserve the existing project root.
- **Foundational Bootstrap (Phase 2)**: Depends on Setup; creates environment-aware Django configuration and entry points.
- **User Story 1 (Phase 3)**: Depends on the bootstrap; validates the runnable project and app.
- **User Story 2 (Phase 4)**: Depends on project bootstrap; defines the data layer and ordered PostgreSQL migrations.
- **User Story 3 (Phase 5)**: Depends on the data layer; adapter declarations precede services that reference them.
- **User Story 4 (Phase 6)**: Depends on the service layer; view skeletons precede their URL patterns, and root URL inclusion follows all route modules.
- **Tests & CI (Phase 7)**: Depends on all layer scaffolding; validates the complete route and data setup against PostgreSQL.

### User Story Dependencies

- **User Story 1 (P1)**: Depends on project bootstrap; independent project check is available before domain implementation.
- **User Story 2 (P1)**: Depends on project bootstrap; adds PostgreSQL domain entities and BR-05 protection.
- **User Story 3 (P1)**: Depends on User Story 2; adapters are created before dependent business services.
- **User Story 4 (P2)**: Depends on User Story 3; presentation delegates to existing service contracts.

The requested architectural ordering creates an intentional sequence across the user stories; the stories are not parallelizable as full increments. Parallel work is available within independent files as shown below.

### Parallel Opportunities

- **Setup**: No parallel work is required for the package initializer task.
- **US1**: T005 (`apps.py`) and T006 (`config/urls.py`) touch different files and can be implemented in parallel after bootstrap.
- **US2**: Model tasks T007–T009 share `models.py` and must run sequentially; migration tasks follow model completion.
- **US3 Adapters**: T012–T014 touch separate adapter modules and can run in parallel.
- **US3 Services**: T017 and T018 can run in parallel with T015/T016 when their separate files do not conflict; T019 follows completion of the booking and room service contracts.
- **US4 Views**: T020–T024 touch separate files and can run in parallel after the service layer.
- **US4 Routes**: T025–T028 touch separate files and can run in parallel after the corresponding view skeletons; T029 waits for all four route modules.
- **Tests & CI**: T031's config files are independent; T032–T034 and T035 can be prepared in parallel after their required project/configuration surfaces exist, with CI validation requiring the tests and migrations to pass.

## Independent Test Criteria by Story

- **US1**: `cd src && python manage.py check` passes; no Django project/app files exist at repository root or under `src/src/`.
- **US2**: On PostgreSQL 15/16, migrations create all twelve tables and the exclusion test rejects same-room overlapping PENDING/APPROVED rows while allowing adjacent intervals.
- **US3**: Import all adapter and service modules and confirm the declared interface/class names and signatures are available without external services or detailed business logic.
- **US4**: Resolve each route include and verify view, middleware, and shared template discovery without domain rules in presentation modules.

## Implementation Strategy

### MVP First (User Story 1)

1. Complete Setup and Foundational Bootstrap.
2. Complete User Story 1 and run `python manage.py check` from `src/`.
3. Continue to the Data layer before adapters, services, and presentation to honor the requested architecture and database integrity dependencies.

### Incremental Delivery

1. Bootstrap the Django project beneath `src/`.
2. Add all domain models and PostgreSQL migrations; validate BR-05.
3. Add integration adapter interfaces, then business service contracts.
4. Add SSR presentation routes, middleware, view skeletons, and template.
5. Add structural and PostgreSQL integration tests, pytest/Flake8 configuration, and GitHub Actions CI using `working-directory: ./src`.

## Notes

- Every task uses the required checklist format and includes the concrete file path(s) it creates or updates.
- `[P]` appears only where tasks operate on independent files and have no unresolved file-level dependency.
- Tasks define scaffolding only: class definitions, method signatures, and UC/BR docstrings; detailed business logic and external I/O are out of scope.
- For constrained model fields, see each task's explicit `data-model.md` `Entity.field` citations; that document is the canonical source for field definitions.
