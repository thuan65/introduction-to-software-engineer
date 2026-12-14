# Project Constitution: SmartLib Booking

## 1. Architectural & Technical Principles
- **System Overview:** Single-tenant web application for university library study-room reservations (no online payments, no native mobile apps, no cloud-hosted AI).
- **Architectural Style:** Modular Monolith using Layered Architecture (`Presentation/Views` -> `Business Logic/Services` -> `Data Access/ORM & Integration Adapters` -> `PostgreSQL`) and Django MVT with Server-Side Rendering (SSR) + Tailwind CSS (no separate SPA).
- **Tech Stack & Environment:** Python 3.x, Django (built-in ORM), PostgreSQL 15/16 (with `btree_gist` extension), Docker Compose (local dev), Supabase Cloud (prod DB & storage), Render/Railway (web host), PyTest + Playwright (testing).
- **Repository Layout:**
  - `/src`: Django project, apps, domain models, services, adapters, templates, and tests.
  - `/docs`: Project management, requirements, design (C4, ADRs, UML, UI), test plans, and AI usage logs.
- **Core Architectural Guardrails:**
  - Business rules (`BR-01` to `BR-06`) must reside strictly in the Service/Domain layer—never inside Django views or templates.
  - All external dependencies (University IdP, SMTP Email Outbox, Local VLM) must be hidden behind interfaces/adapters for testability and graceful fallback.
  - Double-booking prevention must be enforced at both application level (`SELECT FOR UPDATE` inside atomic transactions) and database level (PostgreSQL GiST exclusion constraint).

---

## 2. Database Schema & Constraints (PostgreSQL)

### 2.1 Tables & Columns

#### `USER`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `user_id` | `BIGINT` | `PK` | Unique account identifier |
| `full_name` | `VARCHAR(100)` | `NOT NULL` | Student or librarian full name |
| `email` | `VARCHAR(254)` | `NOT NULL, UNIQUE` | University email (receives notifications) |
| `role` | `VARCHAR(10)` | `NOT NULL, CHECK (role IN ('STUDENT', 'LIBRARIAN'))` | RBAC discriminator |
| `is_active` | `BOOLEAN` | `NOT NULL, DEFAULT TRUE` | Account active status |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Account creation timestamp |

#### `STUDENT`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `user_id` | `BIGINT` | `PK, FK -> USER(user_id)` | Shared primary key with `USER` |
| `student_code` | `VARCHAR(20)` | `NOT NULL, UNIQUE` | University Student ID (`BR-03`) |

#### `LIBRARIAN`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `user_id` | `BIGINT` | `PK, FK -> USER(user_id)` | Shared primary key with `USER` |
| `staff_code` | `VARCHAR(20)` | `NOT NULL, UNIQUE` | University Staff ID |

#### `FLOOR`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `floor_number` | `SMALLINT` | `PK` | Library floor number |
| `floor_plan_url` | `VARCHAR(255)` | `NULL` | Floor plan image URL/path for AI Q&A (`FR-15`) |

#### `ROOM`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `room_id` | `BIGINT` | `PK` | Unique study room ID |
| `floor_number` | `SMALLINT` | `NOT NULL, FK -> FLOOR(floor_number)` | Floor location |
| `room_number` | `VARCHAR(10)` | `NOT NULL, UNIQUE (floor_number, room_number)` | Unique room code per floor (`UC-08`) |
| `capacity` | `SMALLINT` | `NOT NULL, CHECK (capacity > 0)` | Maximum occupant count |
| `status` | `VARCHAR(10)` | `NOT NULL, DEFAULT 'ACTIVE', CHECK (status IN ('ACTIVE', 'INACTIVE'))` | Soft-disable via `INACTIVE` (`UC-08`) |
| `description` | `TEXT` | `NULL` | Room description |
| `photo_url` | `VARCHAR(255)` | `NULL` | Uploaded room photo URL/path |

#### `EQUIPMENT`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `equipment_id` | `BIGINT` | `PK` | Unique equipment type ID |
| `name` | `VARCHAR(50)` | `NOT NULL, UNIQUE` | e.g., `TV`, `PC`, `Whiteboard`, `Projector` |

#### `ROOM_EQUIPMENT`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `room_id` | `BIGINT` | `PK, FK -> ROOM(room_id)` | Composite PK |
| `equipment_id` | `BIGINT` | `PK, FK -> EQUIPMENT(equipment_id)` | Composite PK |

#### `MAINTENANCE_PERIOD`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `maintenance_id` | `BIGINT` | `PK` | Unique maintenance window ID |
| `room_id` | `BIGINT` | `NOT NULL, FK -> ROOM(room_id)` | Target room under maintenance |
| `start_time` | `TIMESTAMPTZ` | `NOT NULL` | Maintenance start timestamp |
| `end_time` | `TIMESTAMPTZ` | `NOT NULL, CHECK (end_time > start_time)` | Maintenance end timestamp |
| `reason` | `VARCHAR(255)` | `NOT NULL` | Maintenance reason sent in emails (`BR-06`) |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Creation timestamp |

#### `BOOKING`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `booking_id` | `BIGINT` | `PK` | Unique reservation ID |
| `room_id` | `BIGINT` | `NOT NULL, FK -> ROOM(room_id)` | Reserved room |
| `representative_id` | `BIGINT` | `NOT NULL, FK -> USER(user_id)` | Booking student (`role = 'STUDENT'`) |
| `reviewed_by` | `BIGINT` | `NULL, FK -> LIBRARIAN(user_id)` | Reviewing librarian (`NULL` if pending or FCFS) |
| `start_time` | `TIMESTAMPTZ` | `NOT NULL` | Reservation start timestamp |
| `end_time` | `TIMESTAMPTZ` | `NOT NULL, CHECK (end_time > start_time)` | Reservation end timestamp |
| `purpose` | `VARCHAR(255)` | `NULL` | Stated booking purpose (required in UI/service) |
| `member_count` | `SMALLINT` | `NOT NULL, CHECK (member_count >= 1)` | Must equal count of `BOOKING_MEMBER` rows (`BR-03`) |
| `status` | `VARCHAR(25)` | `NOT NULL, DEFAULT 'PENDING', CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED', 'CANCELLED', 'CANCELLED_BY_LIBRARY', 'COMPLETED'))` | Booking lifecycle state |
| `status_reason` | `TEXT` | `NULL` | Reason for rejection, student cancel, or maintenance cancel |
| `reviewed_at` | `TIMESTAMPTZ` | `NULL` | Librarian review timestamp |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Submission timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Last modification timestamp |

#### `BOOKING_MEMBER`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `booking_id` | `BIGINT` | `PK, FK -> BOOKING(booking_id)` | Composite PK |
| `student_id` | `BIGINT` | `PK, FK -> STUDENT(user_id)` | Composite PK; includes representative + all members (`BR-03`) |

#### `SETTING`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `setting_name` | `VARCHAR(50)` | `PK` | Key-value config (e.g., `auto_approval_enabled`) |
| `setting_value` | `VARCHAR(255)` | `NOT NULL` | Config value (`'true'` / `'false'`) |

#### `NOTIFICATION` (Transactional Outbox Table)
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `notification_id` | `BIGINT` | `PK` | Outbox message ID |
| `booking_id` | `BIGINT` | `NULL, FK -> BOOKING(booking_id)` | Related booking event |
| `recipient_email` | `VARCHAR(254)` | `NOT NULL` | Target recipient email |
| `type` | `VARCHAR(30)` | `NOT NULL` | `SUBMITTED`, `APPROVED`, `REJECTED`, `CANCELLED`, `MAINTENANCE_CANCELLED` |
| `message` | `TEXT` | `NOT NULL` | Rendered notification payload |
| `status` | `VARCHAR(15)` | `NOT NULL, DEFAULT 'NOT_SENT', CHECK (status IN ('NOT_SENT', 'SENT'))` | Delivery state for `EmailOutboxWorker` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Enqueue timestamp (`NFR-09` <= 1h) |

### 2.2 Critical Database Constraints & Indexes
- **Double-Booking Exclusion Constraint (`BR-05`, `NFR-03`):**
  - Enable `btree_gist` extension.
  - `EXCLUDE USING gist (room_id WITH =, tstzrange(start_time, end_time) WITH &&) WHERE (status IN ('PENDING', 'APPROVED'))` on `BOOKING`.
- **Soft-Delete Integrity (`UC-08`):** Rooms with future bookings cannot be hard-deleted; transition `ROOM.status` to `'INACTIVE'`.
- **Required Performance Indexes:**
  - `BOOKING(representative_id, start_time DESC)` (B-tree)
  - `BOOKING(created_at) WHERE status = 'PENDING'` (Partial B-tree)
  - `BOOKING_MEMBER(student_id)` (B-tree)
  - `ROOM(status, capacity)` (B-tree)
  - `ROOM_EQUIPMENT(equipment_id)` (B-tree)
  - `MAINTENANCE_PERIOD(room_id, start_time, end_time)` (B-tree)

---

## 3. Services, Strategies & Integration Adapters

### 3.1 Presentation & Security Layer (Django MVT & Middleware)
- **`AuthAndRBACMiddleware`:** Intercepts HTTP requests, validates active sessions, and enforces role-based access (`STUDENT` vs. `LIBRARIAN`).
- **`StudentPortalViews`:** SSR views/forms for `SCR-02` (Find a Room), `SCR-03` (Booking Modal), `SCR-04` (My Bookings, Cancel, Reschedule). Delegates all domain logic to services.
- **`LibrarianAdminViews`:** SSR spreadsheet-style views for `SCR-05` (Pending Requests Queue, Auto-Approval Toggle) and `SCR-06` (Room Inventory & Maintenance Management).
- **`AIChatController`:** Handles natural-language search, floor-plan Q&A, and booking prompts (`SCR-07`), delegating to `AIAssistantService`.

### 3.2 Business Logic Layer (Domain Services & Strategies)
- **`BookingService`:**
  - `createBooking(student, room, slot, members, purpose) -> Booking`: Runs conflict check, quota validation, initial status resolution via `IApprovalStrategy`, DB persistence, and outbox email enqueue inside one atomic transaction (`SELECT FOR UPDATE` on `StudyRoom`).
  - `checkConflict(roomId, start, end) -> bool`: Checks overlapping `PENDING`/`APPROVED` bookings and `MAINTENANCE_PERIOD` records in `<= 100 ms`.
  - `validateQuota(studentId, date, duration) -> bool`: Enforces `4h/session`, `4h/day`, and `8h/week` limits across all bookings where the student is a participant (`BOOKING_MEMBER`).
  - `cancelBooking(bookingId, student, reason) -> void`: Validates ownership and upcoming status, transitions to `CANCELLED`, releases slot synchronously (`<= 1 s`), and enqueues notification.
  - `reviewBooking(bookingId, librarian, approve, reason) -> void`: Guarded transaction approving (`APPROVED`) or rejecting (`REJECTED` with mandatory reason) a `PENDING` request; prevents concurrent double-processing.
  - `rescheduleBooking(bookingId, student, newSlot) -> Booking`: Re-validates quotas, operating hours, and conflicts before updating slot and releasing old interval.
  - `getStudentBookings(studentId) -> List[Booking]`: Queries upcoming, completed, and cancelled reservations.
- **`IApprovalStrategy` (Strategy Pattern):**
  - `ManualApprovalStrategy`: Sets initial booking status to `PENDING`.
  - `FCFSApprovalStrategy`: Sets initial booking status to `APPROVED` immediately when `auto_approval_enabled = true` and no conflict exists.
- **`RoomService`:**
  - `searchAvailableRooms(date, start, end, capacity, equipmentIds) -> List[StudyRoom]`: Queries active rooms directly from PostgreSQL excluding overlapping bookings/maintenance in `<= 1 s`.
  - `saveRoomProfile(librarian, roomData) -> StudyRoom`: Creates/updates room profile and validates unique `(floor_number, room_number)`.
  - `disableRoom(librarian, roomId) -> void`: Soft-disables room (`status = 'INACTIVE'`), preserving historical bookings.
  - `scheduleMaintenance(librarian, roomId, start, end, reason) -> MaintenanceSchedule`: Creates `MAINTENANCE_PERIOD`, automatically transitions overlapping `PENDING`/`APPROVED` bookings to `CANCELLED_BY_LIBRARY`, and enqueues cancellation emails (`BR-06`).
- **`AuthService`:**
  - `authenticate(identifier, password) -> User`: Delegates credential verification to `IAuthAdapter` (`< 500 ms`).
  - `authorize(user, requiredRole) -> bool`: Verifies role permissions (`STUDENT` / `LIBRARIAN`).
- **`AIAssistantService`:**
  - `searchByNaturalLanguage(query) -> List[StudyRoom]`: Uses `IVLMClient` to parse intent/filters and queries `RoomService`; gracefully falls back to keyword search if VLM is offline/slow.
  - `askFloorPlanQuestion(floor, imageUrl, question) -> str`: Queries `IVLMClient` with floor plan image and prompt.
  - `prepareAIBooking(student, params) -> Booking`: Routes any AI-initiated booking strictly through `BookingService.createBooking()` so all rules (`BR-01` to `BR-05`) are enforced.

### 3.3 Data Access & Integration Layer (Adapters & Workers)
- **`IAuthAdapter` / `UniversityIdPAdapter`:** Wraps University Identity Provider authentication and role mapping (mockable for local/CI tests).
- **`INotificationSender` / `EmailNotificationSender` (`NotificationOutboxPublisher`):** Inserts `NOTIFICATION` outbox rows within the active DB transaction so email latency never blocks or rolls back bookings.
- **`EmailOutboxWorker`:** Background worker/cron polling `NOTIFICATION` (`status = 'NOT_SENT'`) and sending via SMTP/TLS with retry logic.
- **`IVLMClient` / `LocalVLMClient`:** HTTP REST client wrapper communicating with the locally hosted Vision-Language Model on the librarian workstation with strict timeout and health checks.

---

## 4. Business Rules & Use Cases

### 4.1 Domain Business Rules (`BR-01` to `BR-06`)
- **`BR-01` (Weekly Student Quota Limit):** Each student ID (`BOOKING_MEMBER.student_id`) is allowed a maximum cumulative total of **8 hours per calendar week**.
- **`BR-02` (Daily & Single-Session Duration Limits):** Maximum **4 hours per session**, and maximum cumulative **4 hours per day** per student.
- **`BR-03` (Mandatory Booking Information):** Every booking must include: (1) Valid Start & End Time, (2) Representative Student ID, (3) Total Member Count (`1 <= member_count <= room.capacity`), (4) Individual Student IDs of all group members (no duplicates, total IDs must match `member_count`), and (5) Non-blank Purpose.
- **`BR-04` (Operating Hours & Slot Validity):** Rooms can only be searched and booked within official library operating hours (`08:00` – `17:00`).
- **`BR-05` (Conflict Prevention / No Double-Booking):** No study room can have overlapping `PENDING` or `APPROVED` bookings (`ProposedStart < ExistingEnd AND ProposedEnd > ExistingStart`).
- **`BR-06` (Maintenance Overriding Rule):** Scheduling a `MAINTENANCE_PERIOD` automatically cancels all overlapping `PENDING` or `APPROVED` bookings (`status = 'CANCELLED_BY_LIBRARY'`) and queues email notifications with the maintenance reason.

### 4.2 Use Cases (`UC-01` to `UC-16`)

#### Must-Have Core Use Cases (MVP Priority)
- **`UC-01` Log In (`FR-01` | Actors: Student, Librarian | Screen: `SCR-01`):** Authenticate via `UniversityIdPAdapter` (`< 500 ms`), establish session, and route by role.
- **`UC-02` Search Available Rooms (`FR-02` | Actors: Student, Librarian | Screen: `SCR-02`):** Filter `ACTIVE` rooms by date, time (`BR-04`), minimum capacity, and equipment (`<= 1 s`), excluding occupied or under-maintenance slots.
- **`UC-03` Book Room (`FR-03` | Actor: Student | Screen: `SCR-03`):** Submit reservation with mandatory fields (`BR-03`), validate quotas (`BR-01`, `BR-02`), invoke `UC-04`, persist atomically (`PENDING` or `APPROVED` per mode), and enqueue confirmation email.
- **`UC-04` Check Booking Conflict (`FR-04` | Included by `UC-03`, `UC-10`):** Lock room row (`SELECT FOR UPDATE`) and check overlapping active bookings (`BR-05`) and maintenance periods (`BR-06`) in `<= 100 ms`.
- **`UC-05` View My Bookings (`FR-05` | Actor: Student | Screen: `SCR-04`):** List student's reservations grouped by `Upcoming`, `Completed`, and `Cancelled` (`<= 1 s`).
- **`UC-06` Cancel Booking (`FR-06` | Actor: Student | Screen: `SCR-04`):** Cancel own upcoming `PENDING`/`APPROVED` booking, synchronously release slot (`<= 1 s`), and enqueue cancellation notice.
- **`UC-07` Review Booking Request (`FR-07` | Actor: Librarian | Screen: `SCR-05`):** View `PENDING` queue (ordered by `created_at`), approve or reject (with mandatory reason), prevent concurrent double-review, and enqueue notification.
- **`UC-08` Manage Room Profiles (`FR-08` | Actor: Librarian | Screen: `SCR-06`):** Add, edit, or soft-disable (`INACTIVE`) rooms; enforce unique `(floor_number, room_number)`; prevent hard-delete if future bookings exist.
- **`UC-09` Set Room Maintenance Status (`FR-09` | Actor: Librarian | Screen: `SCR-06`):** Define maintenance interval (`end_time > start_time`) and reason; auto-cancel overlapping bookings (`BR-06`) and queue emails within 1 hour (`NFR-09`).

#### Should-Have Extension Use Cases
- **`UC-10` Reschedule Booking (`FR-10` | Actor: Student | Screen: `SCR-04`):** Modify date/time of an upcoming booking while enforcing `BR-01`–`BR-05` and keeping original slot intact if validation fails.
- **`UC-11` Toggle Auto-Approval Mode (`FR-11` | Actor: Librarian | Screen: `SCR-05`):** Switch `SETTING.auto_approval_enabled` between Manual Review (`false`) and FCFS Auto-Approval (`true`).
- **`UC-12` Auto-Approve Booking Request (`FR-12` | Triggered via `UC-03`):** Automatically set valid, conflict-free bookings to `APPROVED` when `auto_approval_enabled = true`.
- **`UC-13` Send Email Notification (`FR-13` | Async Worker):** `EmailOutboxWorker` polls `NOTIFICATION` outbox and dispatches emails via SMTP for booking submission, approval, rejection, cancellation, and maintenance override.
- **`UC-14` Search Rooms by Natural Language (`FR-14` | Actors: Student, Librarian | Screen: `SCR-07`):** Query rooms via `AIAssistantService` + `LocalVLMClient` with keyword-search fallback.
- **`UC-15` Ask Floor Plan Question (`FR-15` | Actors: Student, Librarian | Screen: `SCR-07`):** Query visual library floor plans (`FLOOR.floor_plan_url`) via `LocalVLMClient`.
- **`UC-16` Book Room via AI Assistant (`FR-16` | Actor: Student | Screen: `SCR-07` -> `SCR-03`):** Pre-fill booking parameters from AI chat and confirm through `UC-03` / `BookingService.createBooking()`.