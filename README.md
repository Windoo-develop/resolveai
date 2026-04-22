# ResolveAI

ResolveAI is a production-oriented autonomous customer support agent built with Python 3.11, LangGraph, FastAPI, PostgreSQL, Redis, aiogram 3.x, and the Anthropic API. It is designed to resolve operational support issues by taking structured actions such as checking orders, processing low-risk refunds, opening internal tickets, notifying Slack, and escalating to human operators when confidence is too low.

The codebase is intentionally organized around action-oriented support workflows rather than a generic chat abstraction. The agent classifies intent, plans tool usage, executes one tool at a time, validates the outcome, and responds in Russian by default.

## Architecture

```text
                        +----------------------+
                        |  Telegram / Webhook  |
                        +----------+-----------+
                                   |
                                   v
                    +--------------+--------------+
                    |        FastAPI Routes       |
                    | /webhook /tickets /dashboard|
                    +--------------+--------------+
                                   |
                                   v
                        +----------+-----------+
                        |  LangGraph StateGraph |
                        +----------+-----------+
                                   |
       +---------------------------+----------------------------+
       |                           |                            |
       v                           v                            v
+------+--------+         +--------+------+           +---------+--------+
|   classifier   | -----> |    planner    | ----->   |     executor     |
+------+--------+         +--------+------+           +---------+--------+
       |                           |                            |
       |                           v                            |
       |                  +--------+------+                     |
       |                  |   validator    | <------------------+
       |                  +---+--------+---+
       |                      |        |
       v                      v        v
+------+--------+      +------+--+   +-+---------------+
| escalate_node |      | confirm |   |    responder    |
+------+--------+      +---------+   +------------------+
       |
       v
+------+--------+
| human operator |
+---------------+

Persistence:
- PostgreSQL stores tickets, action logs, and long-term customer memories.
- Redis stores short-term session state and confirmation context.
- LangGraph MemorySaver keeps session checkpoints for repeated thread execution.
```

## Key Capabilities

- Intent routing for `ORDER_STATUS`, `REFUND`, `BILLING`, `TECHNICAL`, `ACCOUNT`, and `OTHER`.
- Tool execution with structured mocks for CRM, orders, billing, tickets, and notifications.
- Confidence-based decisioning:
  - high confidence -> autonomous resolution
  - medium confidence -> ask for confirmation
  - low confidence -> escalate to a human
- Russian customer-facing responses by default.
- Telegram webhook mode with inline confirmation buttons.
- Dashboard and ticket inspection endpoints for operational monitoring.

## Project Layout

```text
resolveai/
├── agent/
├── api/
├── bot/
├── db/
├── memory/
├── config.py
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
└── README.md
```

## Local Setup

### 1. Prepare environment

```bash
cd resolveai
cp .env.example .env
```

Fill in at least:

- `ANTHROPIC_API_KEY`
- `TELEGRAM_BOT_TOKEN` if you want Telegram delivery
- `TELEGRAM_WEBHOOK_URL` if Telegram is exposed publicly

### 2. Start the stack

```bash
docker-compose up --build
```

After startup:

- API health check: `GET http://localhost:8000/health`
- Generic inbound webhook: `POST http://localhost:8000/webhook/message`
- Telegram webhook endpoint: `POST http://localhost:8000/webhook/telegram`

### 3. Test the generic webhook

```bash
curl -X POST http://localhost:8000/webhook/message \
  -H "Content-Type: application/json" \
  -d '{
    "customer_id": "C001",
    "channel": "web",
    "message": "Где мой заказ O002?",
    "session_id": "session-web-001"
  }'
```

## Railway Deployment

ResolveAI ships with a Dockerfile-based deployment flow, so Railway can deploy it without extra build scripts.

### Recommended Railway setup

1. Create a Railway project.
2. Add a PostgreSQL service.
3. Add a Redis service.
4. Add the app service from this repository.
5. Configure environment variables from `.env.example`.
6. Set the health check path to `/health`.
7. If Telegram is enabled, set `TELEGRAM_WEBHOOK_URL` to your Railway public URL plus `/webhook/telegram`.

### Railway notes

- Railway injects `PORT`; the Dockerfile respects it through supervisord.
- The app container runs both FastAPI and the bot helper process.
- PostgreSQL extension creation happens at runtime via app startup (`CREATE EXTENSION IF NOT EXISTS vector`).

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | Yes | Anthropic API key for classification and response generation. |
| `MODEL_NAME` | No | Anthropic model name. Default: `claude-3-5-sonnet-20241022`. |
| `MAX_TOKENS` | No | Max response tokens for Anthropic calls. |
| `DATABASE_URL` | Yes | Async SQLAlchemy DSN using `postgresql+asyncpg://...`. |
| `REDIS_URL` | Yes | Redis connection string for short-term session memory. |
| `TELEGRAM_BOT_TOKEN` | Yes for Telegram | Telegram bot token. |
| `TELEGRAM_WEBHOOK_URL` | No | Public Telegram webhook URL. |
| `TELEGRAM_WEBHOOK_SECRET` | No | Optional Telegram webhook secret token. |
| `CONFIDENCE_AUTONOMOUS_THRESHOLD` | No | Score for autonomous execution. |
| `CONFIDENCE_CONFIRM_THRESHOLD` | No | Score for confirmation flow. |
| `MAX_REFUND_AUTONOMOUS` | No | Max autonomous refund amount in USD. |
| `SESSION_TTL_SECONDS` | No | Redis session TTL. |
| `API_HOST` | No | FastAPI bind host. |
| `API_PORT` | No | FastAPI bind port. |
| `DEBUG` | No | FastAPI debug toggle. |
| `RESOLVEAI_INTERNAL_API_KEY` | No | Protects `/tickets` and `/dashboard`. |
| `PORT` | No | Runtime port override for PaaS environments. |

## Request Lifecycle

1. A message enters through `/webhook/message` or Telegram.
2. `classifier` detects intent and extracts entities.
3. `planner` builds an intent-specific tool plan.
4. `executor` runs one tool at a time.
5. `validator` computes confidence and chooses:
   - resolve autonomously
   - ask for confirmation
   - escalate to a human
6. `responder`, `confirm_node`, or `escalate_node` produces the final Russian response.
7. PostgreSQL stores the ticket and action logs.
8. Redis stores the session for follow-up actions.

## Mock Tooling Data

The mock system includes:

- 5 fake customers: `C001` to `C005`
- 10 fake orders: `O001` to `O010`
- consistent payment history, subscription records, and seeded tickets

This makes local testing deterministic and keeps tools internally consistent.

## Important Note About Embeddings

The long-term memory layer is wired for pgvector and exposes a single `generate_embedding()` method. Anthropic's official documentation currently states that the platform does not provide a native embedding model, so this project uses a deterministic 1536-d placeholder embedding adapter to keep similarity search operational. The abstraction boundary is intentionally narrow, so you can swap in a provider-backed embedder later without changing the memory API.

## How To Add a New Tool

1. Create or update a tool module inside `agent/tools/`.
2. Import `tool` from `resolveai.agent.tools.registry`.
3. Decorate the async function with `@tool`.
4. Return a structured dictionary with at least `success` and relevant fields.
5. Add realistic mock data if the tool depends on new entities.
6. Update `ToolExecutorNode._build_tool_input()` so the executor can assemble inputs.
7. If needed, update `ResponderNode` fallback text for better summaries.
8. Add the tool name to an intent plan in `ActionPlannerNode`.

Example:

```python
from resolveai.agent.tools.registry import mock_delay, tool

@tool
async def get_shipping_policy(country_code: str) -> dict:
    await mock_delay()
    return {"success": True, "country_code": country_code, "policy": "Standard 5-7 business days"}
```

## How To Add a New Intent

1. Extend the intent enum in `agent/nodes/classifier.py`.
2. Update heuristic keyword mapping in the classifier fallback.
3. Add a new plan to `ActionPlannerNode.PLAN_LIBRARY`.
4. Add any executor input-building rules in `ToolExecutorNode`.
5. Add critical tool expectations in `ValidatorNode.CRITICAL_TOOLS`.
6. Update `ResponderNode` fallback phrasing if the new intent needs custom customer language.
7. If analytics should group it differently, update dashboard logic as needed.

## Dashboard API Examples

### List all tickets

```bash
curl http://localhost:8000/tickets
```

### List only escalated tickets

```bash
curl "http://localhost:8000/tickets?escalated=true"
```

### Get one ticket with action logs

```bash
curl http://localhost:8000/tickets/<ticket_id>
```

### Mark a ticket as resolved

```bash
curl -X PATCH http://localhost:8000/tickets/<ticket_id>/resolve
```

### Fetch dashboard stats

```bash
curl "http://localhost:8000/dashboard/stats"
```

### Fetch dashboard stats for a date range

```bash
curl "http://localhost:8000/dashboard/stats?date_from=2026-04-20T00:00:00Z&date_to=2026-04-22T23:59:59Z"
```

## Operational Notes

- Tool failures are captured and normalized into structured error payloads.
- High-risk actions such as refunds and subscription changes can be deferred for explicit confirmation.
- Customer-facing replies never mention internal frameworks, AI systems, or model providers.
- `/tickets` and `/dashboard` can be protected with `RESOLVEAI_INTERNAL_API_KEY`.

## Next Extensions

- Replace mock tool backends with real CRM, OMS, billing, and ticketing integrations.
- Swap deterministic embeddings with a production embedding provider.
- Add human operator assignment sync with your real support platform.
- Expand analytics with SLA buckets and per-channel trends.
