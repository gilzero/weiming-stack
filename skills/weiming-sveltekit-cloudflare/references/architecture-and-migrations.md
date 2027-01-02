# SvelteKit + Hono + Cloudflare Workers architecture and migrations

## Canonical `wrangler.jsonc` (Workers with Static Assets)

```jsonc
{
  "$schema": "./node_modules/wrangler/config-schema.json",
  "name": "example-app",
  "main": ".svelte-kit/cloudflare/_worker.js",
  "compatibility_date": "2026-08-04",
  "compatibility_flags": ["nodejs_compat"],
  "assets": {
    "binding": "ASSETS",
    "directory": ".svelte-kit/cloudflare"
  },
  "observability": {
    "enabled": true
  },
  "d1_databases": [
    {
      "binding": "DB",
      "database_name": "example-db",
      "database_id": "<D1_DATABASE_ID>",
      "migrations_dir": "migrations"
    }
  ],
  "r2_buckets": [
    {
      "binding": "BUCKET",
      "bucket_name": "example-bucket"
    }
  ]
}
```

Generate ambient binding types with `bunx wrangler types` (`worker-configuration.d.ts`) and wire `App.Platform.env: Env` in `src/app.d.ts`.

## Dual-mode D1 and R2 storage pattern

Keep storage adapters testable from local Bun CLIs while using native zero-hop bindings in Workers:

1. Check for native `platform?.env?.DB` / `c.env?.DB` (or `import { env } from 'cloudflare:workers'`) first.
2. When running outside Workers (e.g. a local Bun script or test runner), fall back to:
   - **D1 REST API:** requires `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_D1_DATABASE_ID`.
   - **R2 S3-compatible API:** requires `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_R2_ACCESS_KEY_ID`, `CLOUDFLARE_R2_SECRET_ACCESS_KEY`, `CLOUDFLARE_R2_BUCKET_NAME`.
3. Never silently substitute an empty local SQLite file when remote D1 credentials are missing—fail fast with a typed configuration error so data never silently diverges.

## Safe Wrangler D1 migration workflow

```sh
# 1. Inspect pending migrations against remote without writing
bun run wrangler d1 migrations list <db-name> --remote

# 2. If "table already exists" appears, inspect schema and history read-only first
bun run wrangler d1 execute <db-name> --remote --command "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;"
bun run wrangler d1 execute <db-name> --remote --command "SELECT id, name, applied_at FROM d1_migrations ORDER BY id;"

# 3. Apply reviewed SQL migrations only when authorized
bun run wrangler d1 migrations apply <db-name> --remote
```

Never use `drizzle-kit push` against remote D1; generate versioned SQL migration files instead and review every DDL statement before applying.

## Cloudflare AI Gateway (Unified Billing & BYOK)

Route LLM requests through Cloudflare AI Gateway rather than hardcoding vendor URLs:

- **Unified Chat Completions REST endpoint:**
  `POST https://api.cloudflare.com/client/v4/accounts/${CLOUDFLARE_ACCOUNT_ID}/ai/v1/chat/completions`
- **Headers:** `Authorization: Bearer ${CLOUDFLARE_API_TOKEN}`, `cf-aig-gateway-id: ${CLOUDFLARE_AI_GATEWAY_ID}`, `Content-Type: application/json`
- **Payload:** Use provider-prefixed model IDs (e.g. `google-ai-studio/<model>`, `openai/<model>`, `anthropic/<model>`, `workers-ai/@cf/...`). Unified Billing deducts pass-through token costs from a single Cloudflare balance; BYOK uses keys stored inside the gateway.

## Secrets without leakage

```sh
# Pipe secret via stdin without printing it to terminal history or logs
printf '%s' "$SECRET_VALUE" | wrangler secret put MY_SECRET --name <worker-name>
unset SECRET_VALUE
```
