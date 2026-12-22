# Presentation Contracts

All web presentation is server-rendered through Django views and templates. Route modules are included by `config/urls.py`; the root URL module does not bind views directly.

| Module | Surface | Use-case references |
|---|---|---|
| `smartlib/urls_auth.py`, `views/auth.py` | Login and session entry | UC-01 |
| `smartlib/urls_student.py`, `views/student.py` | Room search, booking, personal bookings, cancel, reschedule | UC-02–UC-06, UC-10 |
| `smartlib/urls_librarian.py`, `views/librarian.py` | Review queue, approval mode, room inventory, maintenance | UC-07–UC-09, UC-11 |
| `smartlib/urls_ai.py`, `views/ai.py` | Natural-language room search, floor-plan Q&A, booking prompt | UC-14–UC-16 |
| `smartlib/middleware.py` — `AuthAndRBACMiddleware` | Session and student/librarian access boundary | UC-01 and role-specific use cases |
| `templates/base.html` | Shared server-rendered page frame | Presentation shell |

Views accept requests, invoke service contracts, and render results. They do not implement BR-01–BR-06. The detailed interaction and accessibility behavior is outside this structural scaffold.
