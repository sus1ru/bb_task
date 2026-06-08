# BB Task FastAPI Backend

A FastAPI backend service with JWT authentication, protected customer and order APIs, asynchronous PostgreSQL database access, and bulk customer upload support through CSV/Excel files.

The project follows a standard backend structure with separate layers for API routes, schemas, models, services, security helpers, database sessions, and error handling.

## Features

- User registration, login, refresh, and logout
- JWT access and refresh token authentication
- Protected customer and order APIs
- Async SQLAlchemy database sessions
- PostgreSQL database support through Docker Compose
- Customer CSV/XLSX upload template endpoint
- Background customer upload processing
- Duplicate customer validation by email
- Upload metrics for total, successful, and failed records
- Error reporting for invalid upload rows
- Centralized validation and database error handling

## Tech Stack

- Python 3.12
- FastAPI
- SQLAlchemy Async ORM
- AsyncPG
- PostgreSQL / PostGIS Docker image
- Pydantic
- python-jose for JWT
- Passlib for password hashing
- OpenPyXL for Excel processing
- Docker and Docker Compose

## Project Structure

```text
app/
├── api/
│   ├── deps.py
│   └── v1/
│       ├── router.py
│       └── endpoints/
│           ├── auth.py
│           ├── customers.py
│           ├── orders.py
│           └── uploads.py
├── core/
│   ├── config.py
│   ├── exceptions.py
│   └── security.py
├── db/
│   ├── base.py
│   └── session.py
├── models/
│   ├── customer.py
│   ├── order.py
│   ├── upload_job.py
│   └── user.py
├── schemas/
│   ├── auth.py
│   ├── customer.py
│   ├── order.py
│   └── upload.py
├── services/
│   └── uploads.py
└── main.py
```

## Environment Setup

Create a `.env` file:

```bash
cp .env.example .env
```

For Docker Compose, use the database service name `bb_task_db` as the database host:

```env
APP_NAME=BB Task API
ENVIRONMENT=local
SECRET_KEY=change-me-to-a-long-random-secret
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7

POSTGRES_DB=bb_task_db
POSTGRES_HOST=bb_task_db
POSTGRES_USER=db_user
POSTGRES_PASSWORD=db_password
POSTGRES_PORT=5432
DATABASE_URL=postgresql+asyncpg://db_user:db_password@bb_task_db:5432/bb_task_db

UPLOAD_BATCH_SIZE=500
UPLOAD_MAX_CONCURRENCY=4
```

## Run With Docker Compose

Build and start the backend and database:

```bash
docker compose up --build
```

Run in the background:

```bash
docker compose up --build -d
```

The backend will be available at:

```text
http://127.0.0.1:8000
```

Open API docs:

```text
http://127.0.0.1:8000/docs
```

Health check:

```text
http://127.0.0.1:8000/health
```

View running containers:

```bash
docker compose ps
```

View backend logs:

```bash
docker compose logs -f backend
```

View database logs:

```bash
docker compose logs -f bb_task_db
```

Stop the project:

```bash
docker compose down
```

Stop the project and remove database volume data:

```bash
docker compose down -v
```

## Run Locally Without Docker Backend

You can run only the database through Docker and run FastAPI directly on your machine.

Start the database service:

```bash
docker compose up -d bb_task_db
```

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

For local development, point `DATABASE_URL` to the database port exposed on your host machine:

```env
DATABASE_URL=postgresql+asyncpg://db_user:db_password@localhost:5482/bb_task_db
```

Start the API:

```bash
uvicorn app.main:app --reload
```

The API will be available at:

```text
http://127.0.0.1:8000
```

## Main API Endpoints

### Authentication

- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/logout`

### Customers

- `POST /api/v1/customers`
- `GET /api/v1/customers`

### Orders

- `POST /api/v1/orders`
- `GET /api/v1/orders`

### Customer Uploads

- `GET /api/v1/uploads/customers/template`
- `POST /api/v1/uploads/customers`
- `GET /api/v1/uploads/customers/{job_id}`

## Authentication Flow

1. Register a user.
2. Login with username/email and password.
3. Copy the returned `access_token`.
4. Use the token as a bearer token for protected endpoints:

```http
Authorization: Bearer <access_token>
```

5. Use the refresh token to generate a new token pair.
6. Logout invalidates existing tokens by incrementing the user token version.

## Customer Upload Format

Supported file types:

- `.csv`
- `.xlsx`
- `.xlsm`

Required columns:

```text
first_name,last_name,email
```

Optional columns:

```text
phone,address
```

Example CSV:

```csv
first_name,last_name,email,phone,address
Ada,Lovelace,ada@example.com,+1-555-0101,London
```

## Bulk Upload Behavior

When a customer upload file is submitted:

1. The API validates the file type.
2. An upload job is created in the database.
3. The API immediately returns `202 Accepted`.
4. The file is processed in the background.
5. Each row is validated.
6. Duplicate emails are counted as errors.
7. Valid customers are inserted into the database.
8. Upload metrics are updated on the upload job.
9. Error details are stored in the job error report.

This keeps upload requests fast and avoids blocking the API during larger imports.

## Database Tables

Tables are created automatically during FastAPI startup:

- `users`
- `customers`
- `orders`
- `upload_jobs`

## Useful Commands

Rebuild containers:

```bash
docker compose build
```

Restart backend:

```bash
docker compose restart backend
```

Enter backend container:

```bash
docker compose exec backend sh
```

Enter database shell:

```bash
docker compose exec bb_task_db psql -U db_user -d bb_task_db
```

Run a syntax check:

```bash
python3 -m compileall app
```

## Notes

- The Docker database service is named `bb_task_db`.
- Inside Docker, use `bb_task_db:5432` in `DATABASE_URL`.
- From the host machine, use `localhost:5482` in `DATABASE_URL`.
- Replace `SECRET_KEY` with a strong random value before deploying.
- For production, Alembic migrations are recommended instead of automatic table creation on startup.
- For larger upload workloads, the current background task flow can be extended to Celery, Redis Queue, or another message queue.
