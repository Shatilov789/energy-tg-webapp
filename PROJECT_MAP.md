# PROJECT MAP

A map of the project by area, so a change can start from the right files without reading everything.

---

## 1. Auth & users

Telegram Web App auth, roles (admin / worker), user management.

- `backend/app/core/security.py` — `initData` check, dev header (development only), `get_current_user`, `require_admin`
- `backend/app/models/user.py` — `User` (telegram_id, role, is_active, soft delete)
- `backend/app/schemas/user.py` — `UserResponse`, `UserCreate`, `UserBriefResponse`
- `backend/app/api/endpoints/auth.py` — `GET /api/auth/me`
- `backend/app/api/endpoints/users.py` — `GET /api/users/` (colleagues)
- `backend/app/api/endpoints/admin.py` — `GET/POST /api/admin/users`, `PATCH .../toggle-active`
- `backend/app/services/seed.py` — admin from `ADMIN_TELEGRAM_ID`, dev worker
- `backend/app/models/role.py` — `Role` with its permissions, processes and stage executors; `user_roles`
- `backend/app/services/access.py` — `can()`: the only place with the access rules (not enforced by the API yet)
- Roles in the admin panel (#63): `backend/app/api/endpoints/role_admin.py` — `/api/admin/roles`, `backend/app/services/roles.py`, `backend/app/schemas/role.py`; `frontend/src/components/admin/RolesTab.jsx`, `RoleModal.jsx`, `frontend/src/permissions.js`; `backend/tests/test_role_admin.py`
- Roles of a person (#64): `PUT /api/admin/users/{id}/roles` in `admin.py`; `components/admin/UserRolesModal.jsx`, `CheckRow.jsx`; `has_access` in `GET /api/auth/me`; `backend/tests/test_user_roles.py`
- `frontend/src/api/client.js` — auth headers, `getMe`

---

## 2. Objects and business processes

An object («Обʼєкт», `Deal` in code) moves through the stages of its process.

- `backend/app/processes/definition.py` — stage and transition format
- `backend/app/processes/<name>.py` — one file per process (`ses`, `askoe`, `standard`, `nonstandard`, `ip`, `commerce`, `mobile`)
- `backend/app/processes/registry.py` — all known processes
- `backend/app/processes/executors.py` — the only allowed stage executor names (`role_owner`)
- `backend/app/processes/catalog.py` — syncs the stage catalog into the DB at startup
- `backend/app/processes/engine.py` — starts objects, advances stages (row lock against double taps), changes criticality
- `backend/app/models/deal.py` — `Deal`, `Stage`, `DealStageProgress` (one visit to a stage), `DealStageComment`
- `backend/app/schemas/deal.py`
- `backend/app/api/endpoints/deals.py` — `/api/deals/…`
- `backend/app/services/deal_log.py` — object log `GET /api/deals/{id}/log`: creation, criticality changes, stages done (who, decision), the end
- `frontend/src/pages/HomePage.jsx` — object list
- `frontend/src/pages/NewDealPage.jsx` — create an object
- `frontend/src/pages/DealPage.jsx` — an object: tabs «Етапи» (stages, «Далі», «Так/Ні») and «Лог»
- `frontend/src/components/deal/DealLog.jsx` — the «Лог» tab
- `frontend/src/processes.js` — process labels and icons
- Deadline of an object (required at creation, only an admin moves it; a separate table so stage deadlines can come later):
  - `backend/app/models/deadline.py` — `DealDeadline` (`progress_id` NULL = the whole object)
  - `backend/app/services/deadlines.py` — state (days left, soon / overdue), setting it with a log line
  - `backend/app/services/reminders.py` — `REMINDER_RULES` (7 days ahead once, overdue daily), recipients, admin reminder
  - `backend/app/services/reminder_scheduler.py` — background check every `REMINDER_CHECK_HOURS`, started in `main.py` lifespan
  - `PATCH /api/deals/{id}/deadline` (admin); `backend/app/api/endpoints/deadline_admin.py` — `/api/admin/deadlines`, `.../{deal_id}/remind`
  - `frontend/src/deadline.js`, `components/DeadlinePicker.jsx`, `components/deal/DeadlineLine.jsx`, `components/admin/DeadlinesTab.jsx`, `RemindModal.jsx`
  - `backend/tests/test_deadlines.py`
  - Requests to move it (a worker asks, an admin decides): `models/deadline_request.py`, `services/deadline_requests.py`, `POST /api/deals/{id}/deadline-requests`, `/api/admin/deadlines/requests…`; `components/DeadlineRequestCard.jsx`; `backend/tests/test_deadline_requests.py`
- Criticality (normal / high / critical, critical first in the list): `PATCH /api/deals/{id}/criticality`; `frontend/src/criticality.js`, `components/CriticalityPill.jsx`, `components/deal/CriticalityPicker.jsx`
- `backend/tests/test_deals.py`, `backend/tests/test_processes.py`
- Stage chat photos (a photo is a chat message; deleting is soft — row marked, files to `archive/`, log line):
  - `backend/app/models/photo.py` — `StagePhoto`; `DealStageComment.photos` / `live_photos` / `is_hidden`
  - `backend/app/services/photo_files.py` — check and re-encode to JPEG (HEIC, no EXIF), thumbnail, files on disk (`settings.upload_dir`)
  - `backend/app/services/stage_photos.py` — serve / delete (sender or admin)
  - `POST /api/deals/{id}/stages/{progress_id}/messages/files` (multipart: `photos` and/or `documents`, in `stage_messages.py`; request size limits: `max_message_mb`, `frontend/nginx.conf`, `MAX_MESSAGE_MB` in `documents.js`); `backend/app/api/endpoints/photos.py` — `GET /api/photos/{id}`, `.../thumb`, `POST .../download-link`, `DELETE`
  - `frontend/src/components/deal/photos.js` (compression, blob URLs behind auth), `PhotoGrid.jsx`, `PhotoViewer.jsx`, `PickedPhotos.jsx`
  - `backend/tests/test_stage_photos.py`
- Stage chat documents (#46; kept as they came, type checked by content, deleted softly like photos):
  - `backend/app/models/document.py` — `StageDocument`; `DealStageComment.documents` / `live_documents`
  - `backend/app/services/document_files.py` — accepted types (`DOCUMENT_TYPES`) and their content checks, files on disk
  - `backend/app/services/stage_documents.py` — find / delete (sender or admin)
  - `backend/app/api/endpoints/documents.py` — `POST /api/documents/{id}/download-link`, `DELETE`
  - `frontend/src/components/deal/documents.js`, `DocumentCard.jsx`, `PickedDocuments.jsx`, `AttachMenu.jsx` (paperclip menu), `ConfirmDeleteModal.jsx`
  - `backend/tests/test_stage_documents.py`
- Downloads to the device (photos and documents): `backend/app/services/download_links.py` (signed short-lived token, `APP_SECRET_KEY`), `backend/app/api/endpoints/files.py` — `GET /api/files/{token}` without auth; `frontend/src/components/deal/downloads.js` (Telegram `downloadFile` → `openLink` → plain link; tells the person it started, `hooks/useTimedText.js`)

---

## 3. Admin panel

- `frontend/src/pages/AdminPage.jsx` — user management
- `frontend/src/components/admin/UsersTab.jsx`, `CreateUserModal.jsx`
- `backend/tests/test_admin.py`
- Process map (view only; the editor is #50): `backend/app/api/endpoints/process_admin.py` — `GET /api/admin/processes/{name}`, `backend/app/schemas/process.py`; `components/admin/ProcessesTab.jsx`, `pages/ProcessPage.jsx`, `components/process/` (`layout.js` — places cards and arrows, `ProcessMap.jsx`, `StageInfo.jsx`), `hooks/useDragScroll.js`; `backend/tests/test_process_admin.py`

---

## 4. Notifications

An in-app record plus a Telegram push, sent only after the transaction commits.
A notification points at an object (`deal_id`) and optionally a stage visit (`progress_id`).

- `backend/app/services/notifications.py` — `notify()`
- `backend/app/models/notification.py` — `Notification`, `NotificationType` (stored as a string)
- `backend/app/api/endpoints/notifications.py` — list, unread count, mark read
- `frontend/src/pages/NotificationsPage.jsx` — list; the action opens `/deals/:id`
- `backend/tests/test_notifications.py`, `backend/tests/test_notify.py`

---

## 5. Infrastructure

- `docker-compose.yml` (local), `docker-compose.deploy.yml` (server), `DEPLOY.md`
- `deploy/deploy.sh` (pull images by commit, migrate, start; puts the old version back on failure), `deploy/rollback.sh`, `deploy/common.sh`
- `deploy/backup.sh`, `deploy/restore.sh`, `deploy/backups.sh` — database dumps and a copy of the uploads in `/opt/energy/backups/<stack>/`; `deploy.sh` makes one before the migrations of the live stack; CI checks backup → loss → restore
- `backend/Dockerfile` — stages `build` → `runtime` (production: no compilers, user `app`, HEALTHCHECK) → `dev` (+ tests and linters, local compose); `frontend/Dockerfile`
- `backend/requirements.txt` (production) and `backend/requirements-dev.txt` (+ pytest, ruff, black, aiosqlite; CI)
- `backend/app/db/` — engine, session, `Base`, `SoftDeleteMixin`
- `backend/alembic/versions/` — migrations (`0003` dropped the old questionnaire section)
- `backend/app/services/bot.py` — Telegram bot: `/start`, access requests, `/myid`, pushes, the permanent «Відкрити CRM» menu button
- `backend/app/services/audit.py` — audit log
- `backend/app/services/upload_log.py` — refused photo uploads in the audit log (who, file name, reason); see DEPLOY.md for reading them
- `.github/workflows/` — CI (ruff, black, pytest, migrations, frontend build), images to GHCR tagged with the commit, deploy

---

## 6. Styles

- `frontend/src/styles/global.css` — one file, style «Світлий» (DESIGN.md)

---

## Quick commands

```bash
docker compose up -d --build            # rebuild after changes
docker compose logs backend --tail=20   # backend logs
PYTHONPATH=. python -m pytest backend/tests
alembic -c backend/alembic.ini upgrade head
```
