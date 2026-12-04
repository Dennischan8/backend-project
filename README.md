# Maryland Trails API

A JWT-authenticated Flask API for managing a user's personal Maryland hiking to-hike list ("trails").

## API overview

- **Tech stack:** Flask, SQLAlchemy, Alembic/Flask-Migrate, JWT (HS256), PostgreSQL 16 via Docker Compose (SQLite `instance/dev.db` for local non-Docker dev), Gunicorn
- **User:** id, email (unique, case-insensitive), password_hash, role (user/admin), created_at
- **Trail:** id, owner_id → User.id, name, location, distance_miles, difficulty, notes, priority, created_at

## Running with Docker Compose

This runs the API (Gunicorn) and a PostgreSQL 16 database together, with the database stored in a Docker volume.

### Prerequisites
- Docker with the Compose plugin. Check with `docker compose version`.
- You don't need Python installed to run the app this way.

### Environment setup
1. Copy the example file:
   ```bash
   cp .env.example .env
   ```
2. Edit `.env` and set real values for `JWT_SECRET`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` and `APP_ENV`.

`.env` holds your real secrets and is gitignored, so it is never committed. `.env.example` is tracked and lists only the variable names with placeholder values.

Compose builds the app's `DATABASE_URL` from the `POSTGRES_*` values, using the hostname `db`. The `DATABASE_URL` line in `.env` is only for running outside Docker. Avoid `$` in values, and avoid `@ / : #` in the Postgres password.

### Start the services
```bash
docker compose up --build
```
Add `-d` to run in the background. Wait until `docker compose ps` shows `db` as `healthy`. The API is then at http://localhost:8000.

### Run migrations
In a second terminal, with the services running:
```bash
docker compose exec web flask db upgrade
```

### Verify it works
1. Health check:
   ```bash
   curl http://localhost:8000/health
   ```
2. Register a user:
   ```bash
   curl -X POST http://localhost:8000/auth/register \
     -H "Content-Type: application/json" \
     -d '{"email":"hiker1@example.com","password":"longenough1"}'
   ```
3. Log in and copy the token from the response:
   ```bash
   curl -X POST http://localhost:8000/auth/login \
     -H "Content-Type: application/json" \
     -d '{"email":"hiker1@example.com","password":"longenough1"}'
   ```
   Then save it in your shell:
   ```bash
   TOKEN=<paste access token here>
   ```
4. Create a trail:
   ```bash
   curl -X POST http://localhost:8000/trails \
     -H "Authorization: Bearer $TOKEN" \
     -H "Content-Type: application/json" \
     -d '{"name":"Billy Goat Trail","location":"Great Falls, MD","distance_miles":4.7,"difficulty":"hard"}'
   ```
5. List your trails:
   ```bash
   curl -H "Authorization: Bearer $TOKEN" http://localhost:8000/trails
   ```
6. Optional, to confirm the data persists:
   ```bash
   docker compose down
   docker compose up -d
   curl -H "Authorization: Bearer $TOKEN" http://localhost:8000/trails
   ```
   The trail is still listed, because the data lives in the `pgdata` volume. If the token has expired, log in again.

### Stopping and resetting
- `docker compose down` stops the containers and keeps your data.
- `docker compose down -v` also deletes the `pgdata` volume and all data. Use it after changing the Postgres credentials, since Postgres applies them only on first initialization.

### Troubleshooting
- Port 5432 is already in use: change the host side of the `db` port mapping, for example `"5433:5432"`.
- Port 8000 is already in use: stop whatever else is using it, or change the host side of the `web` mapping.
- `web` can't connect to the database: check that the `POSTGRES_*` values match the ones the volume was first created with.

## Authentication & authorization

### Register: `POST /auth/register`
- Body: `email` (valid, max 255 chars), `password` (8–128 chars)
- Success: 201 with `id`, `email`, `created_at`
- Stores only a password hash, via `user.set_password()`.

### Login: `POST /auth/login`
- Body: `email`, `password`
- Success: returns a JWT access token (HS256) with `sub` (user id), `role`, `exp`.

### Auth rules
- Missing, expired, or invalid token → 401 with `{"error": "unauthorized", "message": ...}`
- All `/trails` routes require a valid token.
- Trail access is owner-scoped: each user only sees and changes their own trails.
- Other users' trails behave as if they don't exist → 404 `{"error": "not_found", "message": "trail not found"}`

### Admin route: `GET /admin/ping`
- Normal users → 403 `{"error": "forbidden", "message": "admin access required"}`
- Admins → 200 `{"admin": "<email>", "status": "ok"}`

## User endpoints
- `GET /auth/me`: returns the current user profile (id, email, created_at).
- `PATCH /auth/me`: updates the current user (list the allowed fields here).

## Trail endpoints (owner-scoped)

All require `Authorization: Bearer <token>` and operate only on the current user's trails.

### `POST /trails`
Creates a trail owned by the current user. Returns 201 with the full trail JSON, including id, owner_id and created_at.

### `GET /trails` (paginated)
Query params: `page` (default 1), `per_page` (default 10). Returns 200 with:

```json
{
  "items": [],
  "page": 1,
  "pages": 3,
  "per_page": 10,
  "total": 25
}
```
`items` holds this user's trails only, up to `per_page`.

### `GET /trails/<id>`
- Owned trail → 200 with the trail JSON.
- Missing or another user's trail → 404 `{"error": "not_found", "message": "trail not found"}`
- Non-numeric id (for example `/trails/abc`) → 404 `{"error": "not_found", "message": "resource not found"}`

### `PATCH /trails/<id>`
Partially updates an owned trail. Returns 200 with the updated trail JSON, or 404 as above.

### `DELETE /trails/<id>`
Deletes an owned trail. Returns 204 on success, or 404 as above.