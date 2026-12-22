# Data Model: SmartLib Booking

The schema comprises the twelve required PostgreSQL tables. `bigint` identifiers are used unless the constitution specifies another key type. All timestamps are timezone-aware. Detailed business behavior is deferred; the declarations and database constraints encode only the specified invariants.

## Entities

| Entity | Key fields | Relationships and validation |
|---|---|---|
| `User` | `user_id` BIGINT PK, `full_name` varchar(100), `email` varchar(254), `role` varchar(10), `is_active` boolean, `created_at` timestamptz | Email unique; role is STUDENT or LIBRARIAN; parent for both role profiles and booking representative. |
| `Student` | `user_id` PK/FK to User, `student_code` varchar(20) | Shared primary key with User; student code unique. |
| `Librarian` | `user_id` PK/FK to User, `staff_code` varchar(20) | Shared primary key with User; staff code unique. |
| `Floor` | `floor_number` SMALLINT PK, nullable `floor_plan_url` varchar(255) | Parent of rooms; floor plan used by UC-15. |
| `Room` | `room_id` BIGINT PK, `floor_number`, `room_number` varchar(10), `capacity` SMALLINT, `status`, nullable `description`, nullable `photo_url` | Belongs to Floor; `(floor_number, room_number)` unique; capacity greater than zero; status ACTIVE or INACTIVE. Referenced by bookings, equipment links, and maintenance periods. |
| `Equipment` | `equipment_id` BIGINT PK, `name` varchar(50) | Equipment name unique; linked to rooms through RoomEquipment. |
| `RoomEquipment` | `room_id` PK/FK, `equipment_id` PK/FK | Composite primary key; each row connects one room to one equipment type. |
| `MaintenancePeriod` | `maintenance_id` BIGINT PK, `room_id`, `start_time`, `end_time`, `reason` varchar(255), `created_at` | Belongs to Room; end must be after start; reason supports BR-06 notification. |
| `Booking` | `booking_id` BIGINT PK, `room_id`, `representative_id`, nullable `reviewed_by`, `start_time`, `end_time`, nullable `purpose`, `member_count`, `status`, nullable `status_reason`, nullable `reviewed_at`, `created_at`, `updated_at` | Room FK; representative FK to User; reviewer FK to Librarian; end after start; member count at least one; status in PENDING, APPROVED, REJECTED, CANCELLED, CANCELLED_BY_LIBRARY, COMPLETED. GiST exclusion constraint enforces BR-05 for active statuses. |
| `BookingMember` | `booking_id` PK/FK, `student_id` PK/FK to Student | Composite primary key; participant membership includes the representative under BR-03. |
| `Setting` | `setting_name` varchar(50) PK, `setting_value` varchar(255) | String setting, including `auto_approval_enabled`. |
| `Notification` | `notification_id` BIGINT PK, nullable `booking_id`, `recipient_email`, `type`, `message`, `status`, `created_at` | Nullable Booking FK; outbox status NOT_SENT or SENT; notification types cover submission, review, cancellation, and maintenance outcomes. |

## State and Integrity Rules

- **Booking lifecycle**: `PENDING` may transition to `APPROVED` or `REJECTED`; eligible bookings may transition to `CANCELLED` or `CANCELLED_BY_LIBRARY`; completed reservations use `COMPLETED`. The scaffold defines values and storage, not transition procedures.
- **Approval mode**: `auto_approval_enabled=false` corresponds to manual pending review; `true` selects the FCFS strategy (UC-11/UC-12).
- **Room availability**: Inactive rooms remain for historical integrity and are excluded from new searches (UC-08).
- **BR-05 database rule**: For a given room, no two rows whose status is PENDING or APPROVED may have overlapping `[start_time, end_time)` intervals. The GiST exclusion condition pairs equality on `room_id` with overlap on `tstzrange(start_time, end_time, '[)')`.
- **BR-06 service rule**: Maintenance creation cancels affected active bookings and creates notification outbox records; the data relationships support this operation.
- **Quota, operating hours, membership completeness, and ownership**: These are service-layer invariants under BR-01–BR-04 and relevant use cases, not expressible as ordinary single-row constraints in this scaffold.

## Indexes

Plan indexes for `Booking(representative_id, start_time DESC)`, partial `Booking(created_at)` where status is PENDING, `BookingMember(student_id)`, `Room(status, capacity)`, `RoomEquipment(equipment_id)`, and `MaintenancePeriod(room_id, start_time, end_time)`, as specified by the constitution.
