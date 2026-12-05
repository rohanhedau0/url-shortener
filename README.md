Save the content below as `README.md` in your `D:\Dev\url-shortener` root directory.

```markdown
# High-Throughput URL Shortener with Analytics & Caching

An asynchronous, containerized URL shortening service built with **FastAPI**, **Redis**, and **PostgreSQL**, complete with a single-page web dashboard for link creation and real-time click analytics.

Designed around read-heavy system design patterns—including collision-free Base62 ID encoding, Redis cache-aside with TTL synchronization, negative caching, and non-blocking click telemetry.

---

## Architecture & Request Flow

```mermaid
flowchart LR
    Client([Browser / Client])
    UI[Web Dashboard<br/>GET /]
    API[FastAPI Service]
    Redis[(Redis Cache)]
    PG[(PostgreSQL DB)]
    BG[Background Task<br/>Analytics Worker]

    Client -->|1. Create Link| API
    API -->|Insert & Get Sequence ID| PG
    API -->|Encode ID to Base62| API
    API -->|Write-Through Cache| Redis

    Client -->|2. GET /:short_code| API
    API -->|Check Cache| Redis
    Redis -.->|Cache Hit| API
    Redis -.->|Cache Miss| PG
    API -->|307 Temporary Redirect| Client
    API -.->|Async Fire-and-Forget| BG
    BG -->|Log Device, Referrer, Timestamp| PG

```

---

## Key Engineering Decisions

* **Collision-Free Base62 Encoding:** Instead of generating random strings and retrying on database collisions, PostgreSQL assigns an auto-incrementing `BIGINT` sequence ID (starting at `100,000,000` so codes start at 5+ characters), which is encoded into Base62 (`0-9a-zA-Z`) in $O(1)$ time.
* **Cache-Aside & Write-Through Optimization:** Newly shortened URLs immediately populate Redis with a matching TTL. Redirect requests check Redis first; on a cache miss, PostgreSQL is queried and Redis is populated with the link's remaining lifetime (capped at 24 hours for permanent links).
* **Negative Caching (Cache Penetration Protection):** Requests for non-existent or expired slugs are cached in Redis as `__NOT_FOUND__` for 60 seconds so repeated invalid lookups do not hit PostgreSQL.
* **Non-Blocking Analytics (`307` Redirects):** Redirects return HTTP `307 Temporary Redirect` rather than `301` so browsers do not permanently cache the destination and bypass analytics on repeat visits. User-Agent parsing and database writes execute in FastAPI `BackgroundTasks` after the redirect response is dispatched.

---

## Tech Stack

* **Backend:** Python 3.11, FastAPI, Uvicorn, Async SQLAlchemy (`asyncpg`), Pydantic
* **Caching:** Redis 7 (`redis.asyncio`)
* **Database:** PostgreSQL 16
* **Frontend:** Vanilla HTML/JS, Tailwind CSS, Chart.js
* **Infrastructure:** Docker & Docker Compose

---

## Project Structure

```text
url-shortener/
├── docker-compose.yml       # Multi-container orchestration (API, Postgres, Redis)
├── Dockerfile               # Python slim container image
├── requirements.txt         # Python dependencies
├── static/
│   └── index.html           # Interactive web dashboard & analytics UI
└── app/
    ├── __init__.py
    ├── main.py              # API routes, cache-aside logic, background tasks
    ├── database.py          # Async DB engine & Redis client setup
    ├── models.py            # SQLAlchemy ORM models (URLs & Clicks)
    ├── schemas.py           # Pydantic request/response schemas
    └── utils.py             # Base62 encoder & User-Agent device classifier

```

---

## Quickstart

### Prerequisites

* [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running

### Run the Application

1. Clone the repository and navigate into the project directory:
```bash
git clone [https://github.com/](https://github.com/)rohanhedau0/url-shortener.git
cd url-shortener

```


2. Build and start the API, PostgreSQL, and Redis containers:
```bash
docker compose up --build

```


3. Open your browser:
* **Web Dashboard:** `http://localhost:8000`
* **Interactive Swagger API Docs:** `http://localhost:8000/docs`



---

## API Reference

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/` | Serves the interactive web dashboard (`static/index.html`) |
| `POST` | `/shorten` | Creates a shortened URL with optional `custom_alias` and `ttl_seconds` |
| `GET` | `/{short_code}` | Redirects (`307`) to the original URL and logs click metrics asynchronously |
| `GET` | `/analytics/{short_code}` | Returns total clicks, device breakdown, referrers, and hourly click counts |

### Example Requests

**Create a short link (expires in 1 hour):**

```bash
curl -X POST http://localhost:8000/shorten \
  -H "Content-Type: application/json" \
  -d '{"original_url": "[https://github.com/tiangolo/fastapi](https://github.com/tiangolo/fastapi)", "ttl_seconds": 3600}'

```

**Fetch click analytics:**

```bash
curl http://localhost:8000/analytics/6LAze

```

---

## Future Improvements

* **Redis Stream / Worker Queue:** Replace in-process `BackgroundTasks` with a Redis Stream consumer that batch-inserts click events into PostgreSQL under high concurrency.
* **Rate Limiting:** Add a Redis sliding-window rate limiter on `POST /shorten` to prevent abuse.
* **Load Benchmarking:** Benchmark cache-hit vs. cache-miss p99 latency using `k6` or `Locust`.

