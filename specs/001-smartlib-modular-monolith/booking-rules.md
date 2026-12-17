# Booking Engine Specification & Business Rules (SmartLib)

> **Scope:** `src/smartlib/services/approval_strategy.py`, `src/smartlib/services/booking_service.py`, `src/smartlib/tests/integration/test_booking_exclusion.py`
> **Aligned With:** PA02 (SRS), PA03 (Design & Data Specification), PA04 (Test Design & Decision Tables)

---

## 1. Domain Constants & Business Rules (`BR-01` – `BR-06`)

| Rule ID | Rule Name | Exact Constraint & Implementation Details |
| :--- | :--- | :--- |
| **BR-01** | **Weekly Student Quota** | Maximum cumulative duration of **8.0 hours per calendar week** per student (`STUDENT.user_id`). Counted across all active/completed bookings where the student is either the representative (`BOOKING.representative_id`) OR a group participant (`BOOKING_MEMBER.student_id`), excluding `REJECTED`, `CANCELLED`, and `CANCELLED_BY_LIBRARY` statuses. |
| **BR-02** | **Session & Daily Quota** | • **Single-session max:** `0 < duration <= 4.0 hours` (`end_time > start_time`).<br>• **Daily max:** Cumulative duration of **4.0 hours per calendar day** per student (across all `PENDING`, `APPROVED`, `COMPLETED` bookings on that date). |
| **BR-03** | **Mandatory Booking Info** | Every booking submission MUST validate:<br>1. `room_id` refers to a room with `status == 'ACTIVE'`.<br>2. Valid `start_time` and `end_time` (`end_time > start_time`).<br>3. `representative_id` belongs to an active user with `role == 'STUDENT'`.<br>4. `purpose` is a non-blank string after trimming whitespace and has a maximum of 255 characters; empty or whitespace-only strings are rejected at the `BookingService` layer.<br>5. The `create_booking(..., members: Iterable[Student], purpose: str)` scaffold signature is preserved. `members` MUST be non-empty, contain no duplicate students, include the representative student, and satisfy `1 <= len(members) <= room.capacity`. Duplicate and representative checks compare actual `Student` identities.<br>6. `member_count` is derived automatically as `len(members)` when creating `Booking` and `BookingMember` records; it is not an independent create-input parameter. Every unique member is persisted in `BOOKING_MEMBER`. |
| **BR-04** | **Operating Hours** | Official library operating hours: **08:00 – 17:00**. `BookingService` defines these as service-layer constants `OPEN_TIME = time(8, 0)` and `CLOSE_TIME = time(17, 0)`; they are not database fields. Both `start_time` and `end_time` must fall on the same operational day and satisfy `OPEN_TIME <= start_time.time() < end_time.time() <= CLOSE_TIME`. |
| **BR-05** | **No Double-Booking** | For the same `room_id`, no two bookings with status in `('PENDING', 'APPROVED')` may overlap (`proposed_start < existing_end AND proposed_end > existing_start`). Adjacent bookings (`end_time == next.start_time`) ARE allowed.<br>• **Concurrency & Atomicity (`NFR-03`, `NFR-06`, `ADR-002`):** Wrap conflict check + creation inside `transaction.atomic()`, acquire row-level lock (`select_for_update()`) on the `Room` row, and catch `django.db.utils.IntegrityError` from the PostgreSQL GiST `ExclusionConstraint` (`btree_gist`) to raise a clean domain conflict exception. |
| **BR-06** | **Maintenance Override** | • New bookings/reschedules MUST be rejected if `[proposed_start, proposed_end)` overlaps any `MAINTENANCE_PERIOD` for that `room_id` (`proposed_start < maint.end_time AND proposed_end > maint.start_time`).<br>• When a Librarian schedules maintenance (`UC-09`), all overlapping `PENDING` or `APPROVED` bookings on that room are automatically transitioned to `CANCELLED_BY_LIBRARY` with `status_reason = maintenance.reason`, and notification emails are enqueued. |

---

## 2. Approval Modes & Strategy Pattern (`UC-07`, `UC-11`, `UC-12`)

* **Runtime Configuration (`SETTING` table):**
  * Key: `setting_name = "auto_approval_enabled"`
  * Values: `"false"` (Default — Manual Review Mode) or `"true"` (FCFS Auto-Approval Mode).
* **Strategy Interface & Implementations (`approval_strategy.py`):**
  * `IApprovalStrategy`: Defines `initial_status(self, booking: Booking) -> str`, using the exact scaffold method name.
  * `ManualApprovalStrategy`: Returns `BookingStatus.PENDING` (`"PENDING"`). `reviewed_by` and `reviewed_at` remain `None`.
  * `FCFSApprovalStrategy`: Returns `BookingStatus.APPROVED` (`"APPROVED"`) immediately upon passing all rules (`BR-01`–`BR-06`). `reviewed_by` and `reviewed_at` remain `None` (distinguishing auto-approved bookings from librarian-reviewed ones).
  * Factory/Resolver: Reads `auto_approval_enabled` from `Setting` (defaulting to `False` if row does not exist) and returns `FCFSApprovalStrategy` when `"true"` else `ManualApprovalStrategy`.

---

## 3. Booking Lifecycle State Machine (`DG-08`)

Valid values for `BOOKING.status`:
`PENDING`, `APPROVED`, `REJECTED`, `CANCELLED`, `CANCELLED_BY_LIBRARY`, `COMPLETED`.

| Current State | Trigger / Use Case | Next State | Guard Conditions & Side Effects |
| :--- | :--- | :--- | :--- |
| *(Initial)* | `create_booking` (`Manual` mode) | `PENDING` | Passes `BR-01`..`BR-06`; enqueues confirmation email. |
| *(Initial)* | `create_booking` (`FCFS` mode) | `APPROVED` | Passes `BR-01`..`BR-06`; enqueues confirmation email. |
| `PENDING` | `review_booking(..., approve=True)` (`UC-07`) | `APPROVED` | Actor is `LIBRARIAN`; re-verifies no conflict; sets `reviewed_by`, `reviewed_at`; enqueues approval email. |
| `PENDING` | `review_booking(..., approve=False)` (`UC-07`) | `REJECTED` | Actor is `LIBRARIAN`; `reason` MUST be non-blank; sets `status_reason`, `reviewed_by`, `reviewed_at`; releases slot; enqueues rejection email. |
| `PENDING` or `APPROVED` | `cancel_booking` (`UC-06`) | `CANCELLED` | Actor is `booking.representative_id`; `now() < booking.start_time`; optional `reason` saved to `status_reason`; immediately frees slot & quota; enqueues cancellation email. |
| `PENDING` or `APPROVED` | Maintenance Override (`UC-09`, `BR-06`) | `CANCELLED_BY_LIBRARY` | Triggered when `MAINTENANCE_PERIOD` overlaps booking; sets `status_reason = maintenance.reason`; enqueues maintenance cancellation email. |
| `APPROVED` | Booking end time passed | `COMPLETED` | Terminal state; hours remain counted toward historical quota. |

*Terminal states (`REJECTED`, `CANCELLED`, `CANCELLED_BY_LIBRARY`, `COMPLETED`) cannot transition to any other state.*

---

## 4. Detailed Use Case Workflows (`booking_service.py`)

### 4.1 Create Booking (`UC-03`, `UC-04`, `UC-12`)
1. **Validate Input & Room (`BR-03`, `BR-04`):**
   * Verify `room.status == 'ACTIVE'`.
   * Verify `end_time > start_time` and `08:00 <= start_time` and `end_time <= 17:00` (same day).
   * Verify `room.status == 'ACTIVE'` and validate `purpose` as non-blank after trimming whitespace, rejecting empty or whitespace-only strings at the `BookingService` layer.
   * Preserve `create_booking(..., members: Iterable[Student], purpose: str)`. Materialize `members` once, verify that it is non-empty, contains no duplicate students, includes `representative`, and satisfies `1 <= len(members) <= room.capacity`.
   * Automatically set `member_count = len(members)` on the `Booking` record and persist each unique member in a `BookingMember` record; do not accept `member_count` or `member_student_ids` as separate create parameters.
2. **Validate Duration & Quotas (`BR-01`, `BR-02`):**
   * `duration = (end_time - start_time).total_seconds() / 3600.0`.
   * Reject if `duration > 4.0`.
   * Check daily sum for representative (and participating members) on `start_time.date()`: reject if `existing_daily_hours + duration > 4.0`.
   * Check ISO/calendar week sum (`Monday 00:00` to `Sunday 23:59`) for representative: reject if `existing_weekly_hours + duration > 8.0`.
3. **Atomic Conflict Check & Persistence (`UC-04`, `BR-05`, `BR-06`, `NFR-06`):**
   * Enter `with transaction.atomic():`.
   * Lock room row: `Room.objects.select_for_update().get(pk=room.pk)`.
   * Check maintenance overlap: reject if any `MaintenancePeriod` for `room` satisfies `start_time < maint.end_time and end_time > maint.start_time`.
   * Check active booking overlap: reject if any `Booking` for `room` with `status__in=['PENDING', 'APPROVED']` satisfies `start_time < b.end_time and end_time > b.start_time`.
   * Resolve strategy via `ApprovalPolicy` / `Setting` (`ManualApprovalStrategy` vs `FCFSApprovalStrategy`) to set initial `status`.
   * Save `Booking` and bulk-create `BookingMember` rows inside a `try ... except IntegrityError:` block (catching PostgreSQL GiST exclusion violation and raising the booking conflict error).
4. **Enqueue Notification (`DG-05`):**
   * Enqueue confirmation notification (`Notification` outbox record) without blocking transaction rollback on mail failure.

### 4.2 Reschedule Booking (`UC-10`)
1. Verify booking belongs to requesting student, `status in ('PENDING', 'APPROVED')`, and `now() < booking.start_time`.
2. Validate new `(start_time, end_time)` against `BR-01`..`BR-06` **excluding the current booking's own ID and hours** from overlap and quota calculations so the student is not double-counted against themselves.
3. Inside `transaction.atomic()` with `select_for_update()` on the room, update `start_time`, `end_time`, and reset `status` according to active `IApprovalStrategy` (`PENDING` if Manual, `APPROVED` if FCFS). Catch `IntegrityError` if GiST constraint triggers.
4. Enqueue reschedule notification.

### 4.3 Cancel Booking (`UC-06`)
1. Verify `booking.representative_id == student.user_id`.
2. Verify `booking.status in ('PENDING', 'APPROVED')` and `now() < booking.start_time`.
3. Transition status to `CANCELLED`, store optional `reason` in `status_reason`, save `updated_at`, and enqueue cancellation notification.

### 4.4 Review Booking Request (`UC-07`)
1. Verify actor has `LIBRARIAN` role.
2. Inside `transaction.atomic()`, lock booking row (`Booking.objects.select_for_update().get(pk=booking_id)`).
3. If `booking.status != 'PENDING'`, raise stale-request error (`"This request has already been processed."`).
4. If `approve is True`: re-verify no maintenance/booking conflict exists, transition to `APPROVED`, set `reviewed_by = librarian` and `reviewed_at = now()`, enqueue approval email.
5. If `approve is False`: verify `reason` is non-blank, transition to `REJECTED`, set `status_reason = reason`, `reviewed_by = librarian`, `reviewed_at = now()`, enqueue rejection email.

---

## 5. Standard Error Messages & Decision Table (`DT-01` – `DT-04`)

Use clear domain exceptions (e.g., `BookingValidationError`, `BookingConflictError`, `QuotaExceededError`, `PermissionDeniedError`) carrying these exact messages from `PA02`/`PA04`:

| Condition / Failure Case | Rule / UC | Expected Error Message |
| :--- | :--- | :--- |
| Weekly total (`existing + requested > 8h`) | `BR-01` (`TC-13`) | `"Weekly booking limit exceeded."` |
| Single session (`requested > 4h` or `end <= start`) | `BR-02` (`TC-15`) | `"Maximum session duration is 4 hours."` |
| Daily total (`existing + requested > 4h`) | `BR-02` (`TC-17`) | `"Daily booking limit exceeded."` |
| Missing/invalid group IDs, count mismatch, or > capacity | `BR-03` (`TC-10`, `TC-11`) | `"Invalid group member information or member count."` |
| Time outside `08:00–17:00` | `BR-04` (`TC-20`) | `"Bookings are only allowed within official library operating hours (08:00–17:00)."` |
| Overlaps existing `PENDING`/`APPROVED` booking or GiST `IntegrityError` | `BR-05` (`TC-18`) | `"The selected time slot conflicts with an existing reservation."` |
| Overlaps `MAINTENANCE_PERIOD` or room `INACTIVE` | `BR-06` (`TC-21`) | `"The selected time slot is unavailable due to scheduled room maintenance."` |
| Cancelling another user's booking or started/terminal booking | `UC-06` (`TC-26`, `TC-27`) | `"You are not allowed to cancel this booking."` |
| Reviewing an already-processed booking | `UC-07` (`TC-30`) | `"This request has already been processed."` |
| Rejecting without a non-blank reason | `UC-07` (`TC-29`) | `"Rejection reason is required."` |
```[cite: 4, 5, 6]