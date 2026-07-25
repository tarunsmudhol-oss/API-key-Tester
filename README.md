# OpenRouter Free Key Bench

A small tool to validate an OpenRouter API key, list the free models, and stream a
test prompt through one — all via a Flask backend proxy so there's no browser CORS
wall and the key is never stored.

```
bench/
├── backend/
│   ├── app.py            # Flask app: routes, CORS, rate limit, streaming, errors
│   ├── openrouter.py     # OpenRouter client, normalized errors
│   ├── config.py         # env config
│   ├── requirements.txt
│   └── .env.example
└── frontend/
    └── index.html        # single-file UI, talks to the backend
```

## Run it

**1. Backend**

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # optional
pip install -r requirements.txt
cp .env.example .env        # edit if you want (all fields are optional)
python app.py               # dev server on http://localhost:5000
```

**2. Frontend** — serve it from a real origin (not `file://`):

```bash
cd frontend
python -m http.server 8000
```

Open `http://localhost:8000`, paste your key, hit **Connect**.
The default `ALLOWED_ORIGINS` in `.env.example` already permits `localhost:8000`.

## Key handling (read this)

- **BYOK (default):** the browser sends `Authorization: Bearer <key>` to the backend,
  which forwards it to OpenRouter. The key is **never stored or logged** — only the
  method, path, and status code are logged.
- **Server key (optional):** set `OPENROUTER_API_KEY` in `.env` and it's used only
  when the client sends no key. Handy for a private demo powered by your own key.
- In BYOK mode the backend sees keys in transit. Fine for personal/self-hosted use;
  **do not expose this publicly without auth** or you become a middleman for other
  people's keys and an open proxy for your own quota.

## Endpoints

| Method | Path              | Purpose                                   |
|--------|-------------------|-------------------------------------------|
| GET    | `/api/health`     | liveness + whether a server key is set    |
| GET    | `/api/key`        | validate key, return limits/usage         |
| GET    | `/api/models`     | free models only (filtered server-side)   |
| POST   | `/api/chat`       | non-streaming chat completion             |
| POST   | `/api/chat/stream`| streaming completion (SSE passthrough)    |

All errors return `{"error": {"message": "...", "status": N}}`.

## Deploy

Use a real WSGI server; the dev server isn't for production:

```bash
gunicorn -w 2 --threads 4 --timeout 120 app:app
```

Then set on the host:
- `ALLOWED_ORIGINS` = your frontend's exact origin (not `*`)
- optionally `OPENROUTER_API_KEY` for server-key mode

## Known limits

- The rate limiter is in-memory: it resets on restart and isn't shared across workers.
  For real multi-worker prod, point Flask-Limiter at Redis (`storage_uri`).
- Streaming needs threaded/gthread workers (the `--threads` above) — a single sync
  worker will block other requests while a stream is open.
- Free routes on OpenRouter are heavily rate-limited and globally saturated, so a
  valid key can still return 429 on a test. That's upstream, not this proxy.
