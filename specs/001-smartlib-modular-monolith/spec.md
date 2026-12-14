# Feature Specification: SmartLib Modular Monolith Scaffold

**Feature Branch**: `[001-smartlib-modular-monolith]`

**Created**: 2026-12-14

**Status**: Draft

**Input**: User description: "Scaffold the Layered Modular Monolith architecture for SmartLib Booking entirely inside the top-level src directory in strict accordance with the project constitution."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Establish the Django Application Foundation (Priority: P1)

As a developer, I need the SmartLib Django application, configuration, and root routing structure to exist so subsequent feature work can run from one repository location.

**Why this priority**: This is the executable foundation required before models, presentations, services, or integration adapters can be developed and tested.

**Independent Test**: Initialize the application from the top-level src directory and verify that project configuration, application startup, URL routing, and template discovery are available without Django files or configuration at the repository root.

**Acceptance Scenarios**:

1. **Given** a clean repository, **When** the scaffold is created, **Then** the Django project configuration and management entry point exist only beneath the top-level src directory.
2. **Given** the top-level src directory is used as the execution root, **When** project routes are loaded, **Then** root routing delegates presentation routes by included URL modules and no duplicate src/src hierarchy exists.

---

### User Story 2 - Define the Data Foundation and Conflict Protection (Priority: P1)

As a developer, I need the complete domain schema and migration foundation to exist so all booking use cases can be built on consistent entities and database protection.

**Why this priority**: The domain model and database-level conflict rule are central guardrails for UC-01 through UC-16 and prevent unsafe reservation data.

**Independent Test**: Inspect and migrate the scaffold against PostgreSQL to verify all named entities, required relationships, indexes, the extension enablement, and the exclusion constraint are represented.

**Acceptance Scenarios**:

1. **Given** a PostgreSQL database, **When** initial migrations are applied, **Then** all twelve required data entities and their relationships are available.
2. **Given** pending or approved overlapping reservations for the same room, **When** data is written concurrently or sequentially, **Then** the database rejects the overlap under BR-05.

---

### User Story 3 - Separate Business and Integration Responsibilities (Priority: P1)

As a developer, I need distinct business services and external integration interfaces so domain behavior remains independent of views and replaceable dependencies.

**Why this priority**: This separation enforces the constitution's modular-monolith boundaries and enables testability before detailed logic is implemented.

**Independent Test**: Import the scaffold modules and verify the named service, strategy, and adapter contracts exist independently of presentation code.

**Acceptance Scenarios**:

1. **Given** the scaffold, **When** a developer inspects the business modules, **Then** booking, room, authentication, AI, approval, and strategy contracts are separated into individual modules.
2. **Given** the scaffold, **When** authentication, notification, or VLM behavior is replaced in tests, **Then** each external dependency is accessed through an explicit interface contract.

---

### User Story 4 - Establish Presentation, Security, and Quality Surfaces (Priority: P2)

As a developer, I need presentation route groups, middleware, view skeletons, templates, and quality configuration so role-specific work and automated validation can begin safely.

**Why this priority**: It establishes the first implementation boundary for student, librarian, and AI journeys while keeping business rules out of views and templates.

**Independent Test**: Load the presentation modules and configuration as a project, verify role-oriented route groups and middleware registration points, and run the configured quality and test commands.

**Acceptance Scenarios**:

1. **Given** the scaffold routes, **When** authentication is intercepted, **Then** role separation and middleware protection are represented for student and librarian surfaces.
2. **Given** a developer runs project quality configuration, **When** tests or lint checks start, **Then** pytest and flake8 settings resolve beneath the top-level src directory.

---

### Edge Cases

- No external authentication provider, SMTP service, or local VLM is assumed to be available during scaffolding.
- Existing repository files must not be moved or overwritten outside the requested scaffold scope.
- A room may contain overlapping tentative and approved reservations only as distinct proposed data; database protection must still prevent overlap.
- Detailed business behavior is intentionally omitted until implementation phases; only contracts and structure are delivered.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The project MUST place the Django project configuration, application, templates, tests, and quality configuration exclusively beneath the top-level src directory.
- **FR-002**: The project MUST NOT contain Django project or application files at the repository root and MUST NOT create a nested src/src directory.
- **FR-003**: The project MUST provide a Django project named config at src/config with environment-variable-separated settings and one root URL configuration using include only for route delegation.
- **FR-004**: The project MUST provide a main application at src/smartlib with a Django management entry point at src/manage.py.
- **FR-005**: The domain model MUST define User, Student, Librarian, Floor, Room, Equipment, RoomEquipment, MaintenancePeriod, Booking, BookingMember, Setting, and Notification entities.
- **FR-006**: Initial migrations MUST enable the PostgreSQL btree_gist extension and define indexes and constraints required by the domain.
- **FR-007**: The booking table migration MUST include a GiST exclusion constraint that prevents overlapping PENDING or APPROVED room bookings as required by BR-05.
- **FR-008**: Business services MUST be separated into individual booking, approval strategy, room, authentication, and AI assistant modules beneath src/smartlib/services.
- **FR-009**: The approval strategy surface MUST expose IApprovalStrategy, ManualApprovalStrategy, and FCFSApprovalStrategy contracts.
- **FR-010**: Integration adapters MUST be separated beneath src/smartlib/adapters and expose authentication, notification outbox, and local VLM interfaces.
- **FR-011**: Presentation routes MUST be split into authentication, student, librarian, and AI route modules beneath src/smartlib.
- **FR-012**: The presentation layer MUST provide an authentication and role middleware contract, view skeletons, and a shared base template.
- **FR-013**: Every generated class, method signature, and docstring SHOULD reference the applicable UC-01 through UC-16 and BR-01 through BR-06 requirements where relevant.
- **FR-014**: Scaffold modules MUST contain only class definitions, method signatures, and docstrings; detailed business logic, database mutations, and external I/O behavior MUST remain unimplemented.
- **FR-015**: The repository root MUST contain a CI workflow that validates the src project without placing Django files outside src.
- **FR-016**: The scaffold MUST preserve architectural guardrails that keep business rules out of views and templates and external dependencies behind interfaces.

### Key Entities *(include if feature involves data)*

- **User and Role Profiles**: Account identity shared with Student or Librarian role-specific information.
- **Floor and Room Inventory**: Physical room locations, availability status, capacity, media, and equipment relationships.
- **Maintenance Period**: A room-specific interval that governs availability and cancellation behavior under BR-06.
- **Booking and Booking Member**: A reservation, its representative, participants, lifecycle status, and scheduling interval.
- **Setting**: Configuration value controlling approval mode and related system behavior.
- **Notification**: Transactional email outbox record tied to booking outcomes and maintenance events.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A clean repository can complete project startup and migration discovery with zero Django project or application files outside the top-level src directory.
- **SC-002**: 100 percent of the twelve required domain entities are discoverable from the application model and migration surfaces.
- **SC-003**: An overlapping PENDING or APPROVED booking is rejected by the database in automated PostgreSQL validation without relying on application code.
- **SC-004**: 100 percent of required service, strategy, adapter, route, middleware, view, template, and quality configuration paths are present and importable.
- **SC-005**: Automated structural validation confirms business-rule logic files contain no detailed implementation and views contain no direct domain-rule implementations.
- **SC-006**: The CI workflow discovers and validates the src project and its test configuration in a clean environment.

## Assumptions

- PostgreSQL 15 or 16 is available for migration validation and the database name and credentials are supplied through environment variables.
- The scaffold is a planning and implementation foundation; detailed UC and BR behavior is scheduled for later implementation tasks.
- Local development uses the top-level src directory as the Python and Django execution root.
- External identity, SMTP, and VLM systems remain replaceable and are not required to be available for the scaffold to pass structural validation.
