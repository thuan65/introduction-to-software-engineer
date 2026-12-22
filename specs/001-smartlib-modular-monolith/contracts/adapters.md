# Integration Adapter Contracts

Adapters isolate external systems and keep service tests independent of network services. Signatures are declarations only.

| Module / contract | Implementations | Boundary |
|---|---|---|
| `adapters/auth_adapter.py` — `IAuthAdapter` | `UniversityIdPAdapter` | Authentication request/identity mapping for UC-01. |
| `adapters/notification_adapter.py` — `INotificationSender` | `EmailNotificationSender`, `EmailOutboxWorker` | Persist notification intent through the outbox and dispatch queued email for UC-03, UC-06, UC-07, UC-09, UC-13 / BR-06. |
| `adapters/vlm_client.py` — `IVLMClient` | `LocalVLMClient` | Local-only vision-language operations for UC-14 and UC-15; network behavior is deferred. |

Adapters do not own booking policy. AI booking must enter through `BookingService`, and notification records must be associated with the transactional domain operation as specified by the constitution.
