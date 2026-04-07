# OpenRouter Proxy API

Minimal async Django backend that proxies Android app requests to OpenRouter,
secured with Google Play Integrity verification.

For a deep technical guide (nonce internals, Render end-to-end testing, and Jetpack Compose integration/tests), see `README_E2E_ANDROID.md`.

## Quick Start

```bash
# 1. Install
pip install -r requirements.txt

# 2. Configure
cp .env.example .env
# Edit .env → add your OPENROUTER_API_KEY

# 3. Run (development)
DEBUG=true uvicorn proxy.asgi:application --host 0.0.0.0 --port 8000

# 4. Run (production — 4 workers, async)
gunicorn proxy.asgi:application \
  -k uvicorn.workers.UvicornWorker \
  -w 4 \
  --bind 0.0.0.0:8000 \
  --timeout 30
```

## Endpoints

| Method | Path          | Purpose                     |
|--------|---------------|-----------------------------|
| GET    | /api/health/  | Liveness check              |
| GET    | /api/nonce/   | Get a one-time nonce        |
| POST   | /api/chat/    | Proxy chat completion       |
| POST   | /api/image/   | Proxy image generation      |

## Testing with curl (DEBUG=true)

### Health check
```bash
curl http://localhost:8000/api/health/
```

### Get nonce
```bash
NONCE=$(curl -s http://localhost:8000/api/nonce/ | python3 -c "import sys,json; print(json.load(sys.stdin)['nonce'])")
echo $NONCE
```

### Chat
```bash
curl -X POST http://localhost:8000/api/chat/ \
  -H "Content-Type: application/json" \
  -d "{
    \"message\": \"What is the capital of France?\",
    \"integrity_token\": \"debug-token\",
    \"nonce\": \"$NONCE\"
  }"
```

### Image (get a new nonce first — nonces are single-use)
```bash
NONCE=$(curl -s http://localhost:8000/api/nonce/ | python3 -c "import sys,json; print(json.load(sys.stdin)['nonce'])")

curl -X POST http://localhost:8000/api/image/ \
  -H "Content-Type: application/json" \
  -d "{
    \"prompt\": \"A futuristic city at sunset, cyberpunk style\",
    \"integrity_token\": \"debug-token\",
    \"nonce\": \"$NONCE\"
  }"
```

### Override model
```bash
NONCE=$(curl -s http://localhost:8000/api/nonce/ | python3 -c "import sys,json; print(json.load(sys.stdin)['nonce'])")

curl -X POST http://localhost:8000/api/chat/ \
  -H "Content-Type: application/json" \
  -d "{
    \"message\": \"Hello\",
    \"model\": \"anthropic/claude-sonnet-4\",
    \"integrity_token\": \"debug-token\",
    \"nonce\": \"$NONCE\"
  }"
```

## Request Flow

```
Android App                    Django Backend                OpenRouter
    │                              │                             │
    ├── GET /api/nonce/ ──────────►│                             │
    │◄── { nonce } ───────────────┤                             │
    │                              │                             │
    ├── POST /api/chat/ ─────────►│                             │
    │   { message,                 │                             │
    │     integrity_token,         │── Verify Play Integrity ──►│ Google API
    │     nonce }                  │◄── OK ────────────────────┤
    │                              │                             │
    │                              │── POST /chat/completions ─►│
    │                              │◄── { response } ──────────┤
    │◄── { reply } ───────────────┤                             │
```

## Android Integration

```kotlin
// 1. Get nonce from your backend
val nonceResp = api.getNonce()  // GET /api/nonce/

// 2. Request Play Integrity token using that nonce
val integrityManager = IntegrityManagerFactory.create(context)
val tokenRequest = IntegrityTokenRequest.builder()
    .setNonce(nonceResp.nonce)
    .build()
val tokenResponse = integrityManager.requestIntegrityToken(tokenRequest).await()

// 3. Send request with integrity token
val chatResp = api.chat(ChatRequest(
    message = "Hello",
    integrity_token = tokenResponse.token(),
    nonce = nonceResp.nonce
))
```

## Production Checklist

- [ ] Set `DEBUG=false`
- [ ] Set a strong `SECRET_KEY`
- [ ] Set `ALLOWED_HOSTS` to your domain
- [ ] Configure `GOOGLE_SERVICE_ACCOUNT_JSON` (Play Integrity)
- [ ] Set `ANDROID_PACKAGE_NAME`
- [ ] Put behind nginx/Cloudflare for TLS + DDoS protection
- [ ] For multi-instance: swap in-memory rate limiter for Redis
- [ ] Monitor with structured logging

## Architecture Decisions

- **No DB** — stateless proxy, nonces in memory
- **httpx.AsyncClient** — connection pooling, async, 10s timeout
- **In-memory rate limiter** — per-worker; good enough for single instance
- **Nonce store** — prevents replay attacks, auto-expires after 5 min
- **DEBUG bypass** — integrity check skipped in dev mode for easy testing
