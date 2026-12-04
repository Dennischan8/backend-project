# Maryland Trails API

A JWT-authenticated Flask API for managing a user's personal Maryland hiking to-hike list ("trails").

## API overview

- **Tech stack:** Flask, SQLAlchemy, Alembic/Flask-Migrate, JWT (HS256), PostgreSQL 16 via Docker Compose (SQLite `instance/dev.db` for local non-Docker dev), Gunicorn
- **User:** id, email (unique, case-insensitive), password_hash, role (user/admin), created_at
- **Trail:** id, owner_id → User.id, name, location, distance_miles, difficulty, notes, priority, created_at (`owner_id` is stored but not returned in API responses)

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
2. Edit `.env` and set real values for `JWT_SECRET`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` and `APP_ENV`. Replace any placeholder text (such as `changeme`). To generate a random `JWT_SECRET`, run `openssl rand -hex 32`.

`.env` holds your real secrets and is gitignored, so it is never committed. `.env.example` is tracked and lists only the variable names with placeholder values.

Compose builds the app's `DATABASE_URL` from the `POSTGRES_*` values, using the hostname `db`. The `DATABASE_URL` line in `.env` is only for running outside Docker. Avoid `$` in values, and avoid `@ / : #` in the Postgres password.

### Start the services
```bash
docker compose up --build
```
Add `-d` to run in the background. Wait until `docker compose ps` shows `db` as `healthy`. The API is then at http://localhost:8000.

### Run migrations (required)
In a second terminal, with the services running:
```bash
docker compose exec web flask db upgrade
```
Do this before registering any users. A fresh database has no tables, and nothing creates them automatically. `/health` does not check the database, so it returns 200 even before migrations have run.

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
   Then save it in your shell. Use the same terminal tab for the rest of these steps, because the variable is lost when the tab closes:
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

### Verify ownership (two-user test)
This confirms that one user cannot see or change another user's trail.

1. Register and log in as User A and User B (use different emails), and save their tokens as `JWT_A` and `JWT_B`.
2. As User A, create a trail. Note its numeric `id` in the response, and use it in place of `<id>` below. A literal `/trails/ID` is not a number and returns a generic 404, which proves nothing.
3. As User B, try to read, update and delete User A's trail:
   ```bash
   curl -i http://localhost:8000/trails/<id> -H "Authorization: Bearer $JWT_B"
   curl -i -X PATCH http://localhost:8000/trails/<id> \
     -H "Authorization: Bearer $JWT_B" -H "Content-Type: application/json" \
     -d '{"notes":"x"}'
   curl -i -X DELETE http://localhost:8000/trails/<id> -H "Authorization: Bearer $JWT_B"
   ```
   Expected: all three return `404` with `{"error": "not_found", "message": "trail not found"}`.
4. As User A, request the same trail. Expected: `200` with the trail JSON, unchanged. This confirms the 404s above come from ownership and not from a missing trail.

### Stopping and resetting
- `docker compose down` stops the containers and keeps your data.
- `docker compose down -v` also deletes the `pgdata` volume and all data. Use it after changing the Postgres credentials, since Postgres applies them only on first initialization. After a reset, run the migrations again.

### Troubleshooting
- `500` on `/auth/register` or `/auth/login`, with `relation "users" does not exist` in `docker compose logs web`: the migrations have not been run. Run `docker compose exec web flask db upgrade`.
- Port 5432 is already in use: change the host side of the `db` port mapping, for example `"5433:5432"`.
- Port 8000 is already in use: stop whatever else is using it, or change the host side of the `web` mapping. Also stop any other copy of this project that is still running.
- `web` can't connect to the database: check that the `POSTGRES_*` values match the ones the volume was first created with.
- `401` with "missing or invalid token": the token variable is empty (for example, you opened a new terminal tab) or the token has expired. Log in again and re-save it.

## Authentication & authorization

### Register: `POST /auth/register`
- Body: `email` (valid, max 255 chars), `password` (8–128 chars)
- Success: 201 with `id`, `email`, `created_at`
- Stores only a password hash, via `user.set_password()`.

### Login: `POST /auth/login`
- Body: `email`, `password`
- Success: 200 with a JWT access token (HS256) with `sub` (user id), `role`, `exp`. Tokens expire after about 1 hour, so log in again to get a new one.
- Wrong email or password: 401 `{"error": "invalid credentials"}` (no `message` field).

### Auth rules
- Missing, expired, or invalid token → 401 with `{"error": "unauthorized", "message": "missing or invalid token"}`
- All `/trails` routes and `/auth/me` require a valid token.
- Trail access is owner-scoped: each user only sees and changes their own trails.
- Other users' trails behave as if they don't exist → 404 `{"error": "not_found", "message": "trail not found"}`. The response is the same for a trail that doesn't exist and one that belongs to someone else, so it does not reveal which trails exist.

### Admin route: `GET /admin/ping`
- Normal users → 403 `{"error": "forbidden", "message": "admin access required"}`
- Admins → 200 `{"admin": "<email>", "status": "ok"}`

## User endpoints
- `GET /auth/me`: returns the current user profile (id, email, created_at).
- `PATCH /auth/me`: updates the current user. Allowed field: `email` (valid address, max 255 characters, stored lowercase). Other fields are ignored.
  - Success → 200 with the updated profile.
  - Body isn't a JSON object, or has no `email` → 400 `{"error": "validation_error", ...}`
  - Invalid email → 400 `validation_error`.
  - Email already used by another user → 409 `{"error": "validation_error", "message": "email already taken"}`

## Trail endpoints (owner-scoped)

All require `Authorization: Bearer <token>` and operate only on the current user's trails.

### `POST /trails`
Creates a trail owned by the current user. Returns 201 with the trail JSON: id, name, location, distance_miles, difficulty, notes, priority and created_at.

### `GET /trails` (paginated)
Returns the current user's trails, ordered by id ascending.

Query params:
- `page`: positive integer, default 1
- `per_page`: positive integer, default 10, maximum 50
- Invalid values (non-numeric, zero, negative, or `per_page` over 50) → 400 `{"error": "bad_request", "message": ...}`. Values over the maximum are rejected, not clamped.
- A page past the last one → 200 with an empty `items` list.

Response (200):
```json
{
  "items": [],
  "page": 1,
  "per_page": 10,
  "total": 25,
  "pages": 3
}
```

### `GET /trails/<id>`
- Owned trail → 200 with the trail JSON.
- Missing or another user's trail → 404 `{"error": "not_found", "message": "trail not found"}`
- Non-numeric id (for example `/trails/abc`) → 404 `{"error": "not_found", "message": "resource not found"}`

### `PATCH /trails/<id>`
Partially updates an owned trail. Send a JSON object with any of: `name`, `location`, `distance_miles`, `difficulty`, `notes`, `priority`. Fields you don't send are unchanged, and unknown fields are ignored.

- Success → 200 with the updated trail JSON.
- Missing or another user's trail → 404 `{"error": "not_found", "message": "trail not found"}`
- Body isn't a JSON object, or contains no updatable fields → 400 `{"error": "validation_error", ...}`
- Invalid values → 400 `validation_error`: `name` must be a non-empty string, `distance_miles` a non-negative number, `difficulty` one of `easy`, `moderate`, `hard`, and `priority` true or false. `location`, `distance_miles`, `difficulty` and `notes` may be `null`.

### `DELETE /trails/<id>`
Deletes an owned trail. Returns 204 on success, or 404 as above.