# Videoflix – Backend (Christian Noack)

Django REST API for **Videoflix**, a Netflix-like video streaming platform.
Users register with email confirmation, log in via JWT stored in HTTP-only cookies
and stream videos via **HLS** in 480p, 720p and 1080p.
Uploaded videos are converted with **FFmpeg** in the background (**Django RQ**),
**Redis** is used as cache and job queue, **PostgreSQL** as database.
The project runs completely in Docker, based on the official
[Videoflix Docker setup](https://github.com/Developer-Akademie-Backendkurs/material.videoflix-docker-files)
of the Developer Akademie (`docker-compose.yml`, `backend.Dockerfile`, `backend.entrypoint.sh` and
`nginx.conf` are used unchanged).

The frontend was provided by the Developer Akademie and is **not** part of this repository.

## Tech stack

- Python 3.12, Django 5.2, Django REST Framework
- JWT authentication with HTTP-only cookies (`djangorestframework-simplejwt`, token blacklist)
- PostgreSQL, Redis (`django-redis` cache, `django-rq` job queue)
- FFmpeg (HLS conversion and thumbnails)
- Gunicorn, WhiteNoise, nginx
- Docker / Docker Compose

## Requirements

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (includes Docker Compose)
- git
- The Videoflix frontend from the Developer Akademie, served e.g. with VS Code Live Server

FFmpeg, PostgreSQL and Redis run inside the containers and do not need to be installed locally.

## Quick start

```bash
git clone https://github.com/ChrisNo86/videoflix-main.git
cd videoflix-main

cp .env.template .env        # Windows (PowerShell): copy .env.template .env
# edit .env: replace the placeholder values (database, superuser, email, SECRET_KEY)

docker compose up --build    # or: docker-compose up --build
```

On start, `backend.entrypoint.sh` runs `collectstatic`, `makemigrations` and `migrate`,
creates the superuser from `DJANGO_SUPERUSER_*`, starts the RQ worker
(`python manage.py rqworker default`) and Gunicorn. nginx serves the app on port 8000.

| URL | Description |
| --- | --- |
| `http://127.0.0.1:8000/api/` | REST API |
| `http://127.0.0.1:8000/admin/` | Django admin (upload videos here) |
| `http://127.0.0.1:8000/django-rq/` | RQ dashboard (queue and jobs, staff only) |

Stop with `Ctrl+C` or `docker compose down` (`docker compose down -v` also deletes database and media volumes).

### Containers

| Service | Description |
| --- | --- |
| `db` | PostgreSQL |
| `redis` | Redis (cache + RQ queue) |
| `backend` | Django / Gunicorn and the RQ worker (HLS conversion, email sending) |
| `web` | nginx on port 8000, proxies to `backend` and serves static and media files |

## Frontend

Serve the frontend on **`http://127.0.0.1:5500`** (VS Code Live Server: open the frontend folder,
then `index.html`). Use `127.0.0.1`, not `localhost`, so frontend and backend share the same host and
the auth cookies are sent. Allowed origins come from `CSRF_TRUSTED_ORIGINS` (also used for CORS);
links in emails point to `FRONTEND_URL`.

## Environment variables

All variables are listed in `.env.template` (variables of the Akademie setup plus `FRONTEND_URL`).

| Variable | Description |
| --- | --- |
| `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_PASSWORD`, `DJANGO_SUPERUSER_EMAIL` | Superuser created on start |
| `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS` | Django basics |
| `CSRF_TRUSTED_ORIGINS` | Frontend origins (CSRF and CORS), e.g. `http://127.0.0.1:5500` |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | PostgreSQL |
| `REDIS_LOCATION`, `REDIS_HOST`, `REDIS_PORT`, `REDIS_DB` | Redis cache and RQ queue |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`, `DEFAULT_FROM_EMAIL` | SMTP for activation and password reset emails |
| `FRONTEND_URL` | Base URL of the frontend for the links in emails (default `http://127.0.0.1:5500`) |

### Email

Activation and password reset emails are sent by the RQ worker via SMTP.
Enter the SMTP data of your mail provider in `.env` (Gmail: `EMAIL_HOST=smtp.gmail.com`,
`EMAIL_PORT=587`, `EMAIL_USE_TLS=True` and an app password).

For local testing without SMTP, leave `EMAIL_HOST` empty: the complete email
(including the activation / reset link) is then printed to the backend log:

```bash
docker compose logs -f backend
```

## Uploading videos

1. Log in to `http://127.0.0.1:8000/admin/` with the superuser.
2. **Videos → Add**: title, description, category (genre) and the video file.
   A thumbnail is optional – if empty, a frame of the video is used.
3. After saving, the worker converts the video to HLS (480p, 720p, 1080p) and creates the
   thumbnail. When finished, `is_converted` is set and the video appears in the frontend.

Deleting a video removes the original file, the thumbnail and all HLS files.

## API endpoints

### Authentication

| Method | Endpoint | Description |
| --- | --- | --- |
| POST | `/api/register/` | Register (`email`, `password`, `confirmed_password`); account stays inactive, activation email is sent |
| GET | `/api/activate/<uidb64>/<token>/` | Activate the account (link from the email, opened via the frontend) |
| POST | `/api/login/` | Login (`email`, `password`); sets `access_token` and `refresh_token` HTTP-only cookies |
| POST | `/api/logout/` | Blacklists the refresh token and deletes both cookies |
| POST | `/api/token/refresh/` | New `access_token` cookie from the `refresh_token` cookie |
| POST | `/api/password_reset/` | Sends a reset email (same response whether the account exists or not) |
| POST | `/api/password_confirm/<uidb64>/<token>/` | Sets the new password (`new_password`, `confirm_password`) |

Error messages for registration and login are intentionally generic
("Please check your input and try again.").

### Videos (JWT cookie required)

| Method | Endpoint | Description |
| --- | --- | --- |
| GET | `/api/video/` | All converted videos, newest first (cached in Redis) |
| GET | `/api/video/<movie_id>/<resolution>/index.m3u8` | HLS playlist (`480p`, `720p`, `1080p`) |
| GET | `/api/video/<movie_id>/<resolution>/<segment>/` | HLS segment (`000.ts`, …) |

## Project structure

```
core/                Settings, root URLs
auth_app/
  api/               Serializers, views, URLs (auth endpoints)
  authentication.py  Cookie based JWT authentication
  tokens.py          Single-use activation token
  tasks.py           RQ jobs: activation and password reset emails
  utils.py           Cookie, token and link helpers
  templates/emails/  HTML + text email templates
  assets/logo.png    Logo embedded in the emails
video_app/
  api/               Serializers, views, URLs (video list, HLS files)
  models.py          Video model
  signals.py         Starts the conversion, deletes files, clears the cache
  tasks.py           RQ job: HLS conversion and thumbnail
  utils.py           FFmpeg commands, file paths, cache helpers
```

## Tests

```bash
docker compose exec backend python manage.py test
```

The tests use PostgreSQL, Redis and FFmpeg inside the container and run the RQ jobs
synchronously (including a real HLS conversion of a generated test video).

## Notes

- The frontend used with this backend was provided by the Developer Akademie.
- `backend.entrypoint.sh` must keep LF line endings; `.gitattributes` enforces this on checkout.
