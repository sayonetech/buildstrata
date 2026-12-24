# Load rules (Step 5b)

House rules of thumb, not measurements. Each row is a valid reason to leave a starting point; name the row in the proposal.

| When | Then |
|---|---|
| A19 is "Under 50" or "50-500" **and** A22 is "A few hours a month" | F3 "VMs with Docker (EC2 + Caddy)": one VM, managed database. Name the single point of failure as a risk |
| A19 is "500-5,000" or "Over 5,000", **or** A22 is "Under 1 hour a month" or "Under 5 minutes a month" | F3 "Containers (ECS Fargate / Cloud Run / ACA)", at least 2 copies behind a load balancer; database with a standby |
| A22 is "Under 5 minutes a month" | Also zero-downtime deploys, and the K4 suggestion in house-defaults.yaml |
| A20 is "Machine traffic (webhooks, devices)" | Rate limits; accept fast, do the work in a background job (D8). B5 = the cloud's queue only above about 50 calls/s per the PRD; thousands/s: a stream (Kafka, or `Other` with the cloud's own). H7 k6 at either rate |
| A19 is "500-5,000" or "Over 5,000" **and** A20 is "Campaign or event spikes" | B5 = the cloud's queue in front of slow work; rate limits |
| Anything slow: large reports, imports, emails, AI calls (a small export can stream in the request) | A background job (D8). The job runner is enough, so B5 stays "None" unless a row above says otherwise. Nothing slow or scheduled: D8 "None" |
| A21 is "Large files or reports", or the PRD has private reports | Store in D10, serve by signed URL; the D13 CDN serves static files only |
| A19 is "500-5,000" or "Over 5,000", or A20 is spikes, or the PRD sets a response-time limit | H7 "k6" |
| Text search is a real feature | D6 "Postgres full-text" first. The AI vector store goes in AI5, not D6 |
| D3 is not PostgreSQL | AI5 "Qdrant", run like the database (say where); check D8 supports the database (River needs PostgreSQL) |
| Several servers share short-lived data, or A19 is "500-5,000"+ with "Mostly reading" | D5 "Redis / Valkey". On one server the framework cache is enough: D5 "None" unless D8 needs Redis |
| Some public pages must rank on Google | Server-rendered: by the backend (C6 SSR in a monolith, Hybrid beside an SPA) or Next.js / Nuxt / SvelteKit. Add this need to the 5a comparison |
| The PRD keeps high-volume records for a long time (readings, events, logs: tens of millions of rows a month or more) | Keep recent rows in D3 for the period queried often; move older rows to D10 in a columnar file format and query them there (say which tool). Name the retention split in an ADR |
| F3 Kubernetes | Only when B8 demands it |

## Skip defaults (Step 3)

Used when A18 is "Skip and use defaults", or when the PRD leaves one of A19-A22 unanswered. Each is saved with `assumed: true` and named as a risk.

| id | Skip default |
|---|---|
| A19 | "Under 50" if A4 is "< 1k", else "50-500" |
| A20 | "Daily peaks" |
| A21 | "Mixed" |
| A22 | "A few hours a month" |
