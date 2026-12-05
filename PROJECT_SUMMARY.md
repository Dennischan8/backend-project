# Project summary

- Domain: Hiking trails in Maryland
- Core resource: Trails on a user's personal to-hike list
- Ownership: Each trail belongs to a single user (one user -> many trails).
  The owner ID comes from the auth token (g.current_user.id), never the
  request body. Another user's trail returns 404, same as a missing one.
- Primary actions: Add a trail, update trail details, mark as high priority
  (via PATCH with priority: true)
- User story: Maryland hikers keep a clear to-hike list and see which trails
  are top priority, so they can quickly choose their next hike.

## Tech/project setup
- Flask app using an application factory: create_app(config_name) in
  backend_project/__init__.py
- Extensions (unbound db = SQLAlchemy(), migrate = Migrate()) live in
  backend_project/extensions.py and are bound inside the factory
- Config classes (Development/Testing/Production) and the config_by_name dict
  live in backend_project/config.py; the factory picks one with
  app.config.from_object(config_by_name[config_name])
- Settings come from .env (DATABASE_URL, JWT_SECRET, optional
  JWT_LIFETIME_SECONDS, default 3600); .env is gitignored, .env.example is
  committed
- Docker Compose env vars: POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB,
  JWT_SECRET, APP_ENV. Compose builds DATABASE_URL with host "db".
- Databases: Docker uses PostgreSQL 16; local non-Docker dev uses SQLite at
  instance/dev.db
- Run locally: export FLASK_APP='backend_project:create_app("development")'
  then flask run --debug (port 5000)
- Run with Docker: docker compose up --build (port 8000)
- Added psycopg[binary]==3.2.1 to requirements.txt

## Docker
- Dockerfile (repo root): python:3.12-slim, APP_ENV=production, EXPOSE 8000
- Startup command: gunicorn -w 4 -b 0.0.0.0:8000 wsgi:app
- docker-compose.yml (repo root): web + PostgreSQL 16 db with a healthcheck;
  no command override, so the Dockerfile CMD is used
- Migrations run via: manually, `docker compose exec web flask db upgrade`
  after the containers are up (documented in README.md)
- Host port mapping: 8000:8000 (host port 8000 to gunicorn's port 8000 in the
  container); Postgres published on 5432:5432
- Verified from a clean start: Postgres healthy, migrations ran, /health OK,
  register/login/trail create/list worked, data survived compose down/up

## Models (backend_project/models.py)
- User: id, email (unique, indexed), password_hash, role (String(20),
  default "user"), created_at, plus set_password() and check_password()
- Trail: id, owner_id (FK to users.id), name, location, distance_miles,
  difficulty, notes, priority, created_at
- Relationship: one user has many trails, declared with back_populates on
  both sides (User.trails, Trail.owner)

## Migrations
- a94178aec5c4 creates users, 854d2a20484a adds role, 327b7f6d8c53 creates
  trails. Applied to instance/dev.db (SQLite) and to Postgres in Compose via
  flask db upgrade.
- 327b7f6d8c53 now uses server_default=sa.text("false") for priority, because
  the old '0' default fails on Postgres boolean columns; false works on SQLite too.

## Auth
- Register: validates input (email max 255, password 8 to 128), lowercases the
  email, 409 on duplicate, stores a scrypt hash via set_password(), returns 201.
- Login: generic 401 {"error": "invalid credentials"} for a missing user or
  wrong password. Success returns an HS256 JWT with sub (str(user.id)), role,
  and exp. Secret and lifetime are read from app config.
- @token_required (auth_utils.py): reads Authorization: Bearer <token>,
  verifies it, loads the user from the database, sets g.current_user.
  Expired token gives 401 "token has expired"; any other bad token gives 401
  "missing or invalid token".
- @admin_required (auth_utils.py): runs after token_required, checks
  g.current_user.role from the database, returns 403 "admin access required"
  if not admin.
- Roles: user (default) and admin. The API never writes role; admins are
  promoted directly in the database.
- No server-side session or revocation state, so logout is just the client
  discarding its token. Expiry limits how long a stolen token is usable.
- Errors use {"error": "<code>", "message": "..."} (login's generic 401 is
  the one exception, with no message). Bad page/per_page query params use the
  code bad_request; other 400s use validation_error. Unknown URLs (such as
  /trails/banana) return a JSON 404.

## Routes and files (all in backend_project/)
- auth.py (auth_bp, /auth): POST /register, POST /login
- users.py (users_bp, /auth prefix kept so URLs didn't change): GET /auth/me,
  PATCH /auth/me (allowlist: only email), plus profile_dict and
  UPDATABLE_FIELDS
- trails.py (trails_bp, /trails), all @token_required:
  - POST /trails
  - GET /trails: paginated with page (default 1) and per_page (default 10,
    max 50), ordered by Trail.id.asc(), returns items, page, per_page, total,
    pages; a page past the end returns 200 with empty items
  - GET /trails/<id>, PATCH /trails/<id> (allowlist: name, location,
    distance_miles, difficulty, notes, priority), DELETE /trails/<id> (204)
  - Ownership: lookups filter by trail ID and g.current_user.id, so someone
    else's trail returns 404
- admin.py (admin_bp, /admin): GET /admin/ping (@token_required then
  @admin_required)
- health.py (health_bp): GET /health (public)
- main.py (main_bp): no routes
- auth_utils.py: error_response, token_required, admin_required
- 13 routes total; flask routes lists them.

## Docs
- docs/curl_commands.md: curl reference for every route, including the
  cross-user 404 cases and paginated GET /trails
- README.md: Docker setup, environment variables table, API overview
- api.http: REST Client requests (port 5000 for non-Docker; use 8000 for Compose)

## Git
- Unit 1: unit1-setup, pushed
- Unit 2: feature/unit-2-auth, pushed
- Unit 3: feature/unit-3-core-resource, pushed. No PR into main yet.
- Unit 4: feature/unit-4-docker (Dockerfile, wsgi.py, Compose), pushed. No PR
  into main yet.

## Refactor log
- Moved GET/PATCH /auth/me from auth.py into a new users.py blueprint with
  the same URLs, methods, auth behavior, and responses. Only the Flask
  endpoint names changed (auth.me -> users.me, auth.update_me ->
  users.update_me).

## Deployment
- Live on Render (Docker), database on Neon Postgres: https://backend-project-md-trails.onrender.com
- Env vars set in Render: DATABASE_URL, JWT_SECRET, APP_ENV=production
- Migrations: ran flask db upgrade manually from my Mac with DATABASE_URL pointed at Neon
