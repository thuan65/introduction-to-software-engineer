# Service Contracts

These are internal Python module boundaries, not public HTTP APIs. They describe the scaffold's signatures and responsibility placement; method bodies remain unimplemented.

| Module / contract | Responsibility | Use-case and rule references |
|---|---|---|
| `services/booking_service.py` — `BookingService` | Declare create, conflict-check, quota validation, cancel, review, reschedule, and student booking query operations. Coordinate atomic persistence and room locking in the eventual implementation. | UC-03–UC-07, UC-10, UC-12, UC-16; BR-01–BR-05 |
| `services/approval_strategy.py` — `IApprovalStrategy` | Define initial booking status selection; `ManualApprovalStrategy` and `FCFSApprovalStrategy` provide strategy declarations. | UC-03, UC-11, UC-12; BR-05 |
| `services/room_service.py` — `RoomService` | Declare available-room search, room profile management, soft-disable, and maintenance scheduling. | UC-02, UC-08, UC-09; BR-04–BR-06 |
| `services/auth_service.py` — `AuthService` | Declare authentication through `IAuthAdapter` and role authorization. | UC-01 |
| `services/ai_assistant_service.py` — `AIAssistantService` | Declare natural-language search, floor-plan Q&A, and booking preparation delegated to `BookingService`. | UC-14–UC-16; BR-01–BR-05 |

All service classes and public method docstrings identify relevant UC/BR references. Business rules belong here or in the domain layer, never in Django views or templates.
