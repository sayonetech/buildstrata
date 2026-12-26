# Which variable names the generated `.env.example` uses for each answer
Date: 2026-12-26   Needs: issue #55 (D17). A `.env.example` that lists, besides what the starter reads, the variables the project's answers imply (database, cache, queue, search, auth, storage, payments, email, push, model provider, tracing, APM, analytics, flags), with names a developer recognises from the provider's own docs, safe local values, and no secret. One name per service across every stack where the stack allows it; the framework's own name where the framework reads one (Spring, Rails).

Method: one researcher read each provider's SDK source or README on GitHub, or its official docs page, on 2026-12-26, and grepped for the variable names. Nothing was installed. "Read by": **SDK reads** means the official SDK or framework picks the variable up with no code from us; **Docs convention** means the provider's docs or samples use the name but the code passes it in; **Our convention** means no primary source names it.

## Options

| Option | Facts that matter | Licence | Maintained? |
|---|---|---|---|
| A. Only what the starter reads (the first version of #69) | Accurate but says nothing about the services the team picked; the review found it too thin | n/a | n/a |
| B. Starter's lines, then a block from the answers, from a data file (chosen) | One table, `data/env-vars.yaml`, keyed by conditions on the answers; provider names below; dedupes names shared by several services (AWS, Azure, Google credentials) | n/a | ours |
| C. A typed config module per stack that reads every variable at startup | What D17's option text promises in full, but it is code in nine stacks for services none of them use yet; it belongs with each service's code | n/a | n/a |

## Findings

### Cross-cutting facts

| Topic | Fact | Source |
|---|---|---|
| AWS SDK credentials and region | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`, `AWS_REGION` (also `AWS_DEFAULT_REGION`) are read by all current AWS SDKs. | https://docs.aws.amazon.com/sdkref/latest/guide/feature-static-credentials.html , https://docs.aws.amazon.com/sdkref/latest/guide/feature-region.html |
| AWS local endpoint | **Verified.** `AWS_ENDPOINT_URL` (all services) and `AWS_ENDPOINT_URL_<SERVICE>` (one service; it overrides the global one) are read by AWS CLI v2, Go v2, Java 2.x, JS v3, Kotlin, .NET 3.x/4.x, PHP 3, boto3, Ruby 3, Rust, Swift, C++. **Not** read by Go V1, Java 1.x or JS v2. `AWS_IGNORE_CONFIGURED_ENDPOINT_URLS` turns them off. The service ids we need, from the identifiers table: `AWS_ENDPOINT_URL_S3`, `_SQS`, `_SNS`, `_SES`, `_SESV2`, `_DYNAMODB`, `_COGNITO_IDENTITY_PROVIDER`, `_BEDROCK_RUNTIME`. | https://docs.aws.amazon.com/sdkref/latest/guide/feature-ss-endpoints.html , https://docs.aws.amazon.com/sdkref/latest/guide/ss-endpoints-table.html |
| Google credentials | `GOOGLE_APPLICATION_CREDENTIALS` (path to a key file) is read by Application Default Credentials, so by every Google Cloud and Firebase Admin SDK. Firebase Admin also reads `FIREBASE_CONFIG`. | https://cloud.google.com/docs/authentication/application-default-credentials , https://firebase.google.com/docs/admin/setup |
| Azure credentials | `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_CLIENT_SECRET` (also `AZURE_CLIENT_CERTIFICATE_PATH`) are read by azure-identity `EnvironmentCredential` / `DefaultAzureCredential`. | https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/identity/azure-identity/azure/identity/_constants.py |
| Next.js browser variables | Only variables with the `NEXT_PUBLIC_` prefix reach the browser bundle (they are inlined at build time). | https://github.com/vercel/next.js/blob/canary/docs/01-app/02-guides/environment-variables.mdx |
| Vite browser variables | Only variables with the `VITE_` prefix (`envPrefix`) are exposed on `import.meta.env`. | https://github.com/vitejs/vite/blob/main/docs/guide/env-and-mode.md |
| Spring Boot relaxed binding | Environment variables bind to properties: replace `.` with `_`, remove `-`, upper-case. For example `spring.main.log-startup-info` becomes `SPRING_MAIN_LOGSTARTUPINFO`, so `spring.datasource.url` becomes `SPRING_DATASOURCE_URL`. Spring reads no bare `DATABASE_URL`. | https://github.com/spring-projects/spring-boot/blob/main/documentation/spring-boot-docs/src/docs/antora/modules/reference/pages/features/external-config.adoc (line ~1144) |
| OpenTelemetry | See the last table. | |

### D3 Primary database

| Option | Variables | Example value | Read by | Source, seen 2026-12-26 |
|---|---|---|---|---|
| PostgreSQL | `DATABASE_URL` | `postgres://app:app@localhost:5432/app` | **Rails reads** `ENV["DATABASE_URL"]` natively (it merges with `database.yml`). **Prisma**: the schema reads `env("DATABASE_URL")` (the name lives in the generated schema, so it is a Prisma convention we control). **sqlx (Rust)**: the `query!` macros and sqlx-cli read `DATABASE_URL` at build time. **Django**: not read; Django settings docs never mention it. The third-party `dj-database-url` reads it. **Spring**: not read; use `SPRING_DATASOURCE_URL` (JDBC form, `jdbc:postgresql://localhost:5432/app`) plus `SPRING_DATASOURCE_USERNAME` / `_PASSWORD`. **Go pgx**: reads libpq variables `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `PGSSLMODE` (and more). It reads `DATABASE_URL` only if our code passes it in. | rails/rails guides/source/configuring.md; prisma.io/docs/orm/reference/connection-urls; launchbadge/sqlx README; django docs/ref/settings.txt (0 hits); jazzband/dj-database-url README; jackc/pgx pgconn/config.go |
| MySQL | `DATABASE_URL` | `mysql://app:app@localhost:3306/app` | Same framework facts as PostgreSQL (Rails maps `mysql://` to the adapter, as its guide shows). Spring: `SPRING_DATASOURCE_URL=jdbc:mysql://localhost:3306/app`. No Go MySQL driver reads env (not verified). | rails configuring.md line ~2217 |
| MongoDB | `MONGODB_URI` | `mongodb://localhost:27017/app` | **Docs convention** (no MongoDB driver reads env). Spring Boot: `spring.data.mongodb.uri` gives `SPRING_DATA_MONGODB_URI` by relaxed binding (derived, not seen). | mongodb/node-mongodb-native README shows `mongodb://localhost:27017`; I did not confirm the `MONGODB_URI` name in a primary source |
| DynamoDB | `AWS_REGION`, `AWS_ENDPOINT_URL_DYNAMODB` (+ the AWS credential vars) | `us-east-1`, `http://localhost:8000` | **SDK reads** (current AWS SDKs). Port 8000 is DynamoDB Local's default (standard, not re-verified today). DynamoDB Local accepts any credentials, so dummy values are needed locally. | AWS sdkref feature-ss-endpoints (its own example is `AWS_ENDPOINT_URL_DYNAMODB`) |
| Firestore | `FIRESTORE_EMULATOR_HOST`, `GOOGLE_CLOUD_PROJECT` | `127.0.0.1:8080`, `demo-app` | **SDK reads** `FIRESTORE_EMULATOR_HOST` (Cloud and Firebase Admin SDKs; host:port, no scheme). Firebase docs show `127.0.0.1:8080`. `GOOGLE_CLOUD_PROJECT` is read by google-genai and ADC tooling; whether every Firestore SDK reads it is not verified. A `demo-` prefix is Firebase's offline project convention (not verified today). | https://firebase.google.com/docs/emulator-suite/connect_firestore , https://cloud.google.com/firestore/native/docs/emulator |
| SQL Server | `DATABASE_URL` | `sqlserver://localhost:1433;database=app;user=sa;password=` | Prisma's SQL Server URL form. Spring: `SPRING_DATASOURCE_URL=jdbc:sqlserver://localhost:1433;databaseName=app`. Rails needs the third-party activerecord-sqlserver-adapter. Port 1433 is standard (not re-verified). | Not verified in detail |

### D5 Cache

| Option | Variables | Example value | Read by | Source, seen 2026-12-26 |
|---|---|---|---|---|
| Redis / Valkey | `REDIS_URL` | `redis://localhost:6379/0` | **redis-rb reads** `ENV["REDIS_URL"]` when no URL option is given (lib/redis.rb). The Rails app generator's `cable.yml` uses `ENV.fetch("REDIS_URL")`, and the Rails caching guide passes `ENV["REDIS_URL"]` to `redis_cache_store`. Sidekiq uses `REDIS_URL` (and `REDIS_PROVIDER` for indirection). redis-py, ioredis and go-redis do **not** read env (docs convention). Spring Boot: `SPRING_DATA_REDIS_URL` (derived from `spring.data.redis.url`). | redis/redis-rb lib/redis.rb lines 80-81; rails cable.yml.tt; rails guides caching_with_rails.md; sidekiq lib/sidekiq/redis_connection.rb |
| Memcached | `MEMCACHE_SERVERS` | `localhost:11211` | **Dalli (Ruby) reads** `MEMCACHE_SERVERS`. For other stacks this is our convention. Port 11211 is standard. | petergoldstein/dalli lib/dalli/servers_arg_normalizer.rb |

### B5 Async messaging

| Option | Variables | Example value | Read by | Source, seen 2026-12-26 |
|---|---|---|---|---|
| AWS SQS/SNS | AWS credential vars, `AWS_REGION`, `AWS_ENDPOINT_URL` (or `AWS_ENDPOINT_URL_SQS` / `_SNS`), plus queue/topic ids | `http://localhost:4566` (LocalStack); `SQS_QUEUE_URL=` | Endpoint and credentials: **SDK reads**. `SQS_QUEUE_URL` / `SNS_TOPIC_ARN`: **our convention**. LocalStack port 4566 not re-verified today. | AWS sdkref |
| Kafka | `KAFKA_BROKERS` (Spring: `SPRING_KAFKA_BOOTSTRAP_SERVERS`) | `localhost:9092` | **Our convention**; no Kafka client reads env. The Spring name is derived from `spring.kafka.bootstrap-servers`. | Not verified in a primary source |
| RabbitMQ | `RABBITMQ_URL` (Spring: `SPRING_RABBITMQ_HOST`, `_PORT`, `_USERNAME`, `_PASSWORD`) | `amqp://guest:guest@localhost:5672` | **Our convention**; no RabbitMQ client verified to read env. | Not verified |
| GCP Pub/Sub | `PUBSUB_EMULATOR_HOST`, `PUBSUB_PROJECT_ID` | `localhost:8085`, `app-local` | **SDK reads** `PUBSUB_EMULATOR_HOST`. `PUBSUB_PROJECT_ID` is set by `gcloud beta emulators pubsub env-init`; that the client libraries read it is not verified. The docs say the emulator listens on port 8085 (IPv6 `::1` by default). | https://cloud.google.com/pubsub/docs/emulator |
| Azure Service Bus | `SERVICEBUS_FULLY_QUALIFIED_NAMESPACE` (with `AZURE_CLIENT_ID` / `AZURE_TENANT_ID` / `AZURE_CLIENT_SECRET`), or a connection string | empty | **Docs convention**: the azure-servicebus Python README samples use `SERVICEBUS_FULLY_QUALIFIED_NAMESPACE` and `SERVICE_BUS_QUEUE_NAME`. The SDK does not read them itself. No connection-string name was verified. | Azure/azure-sdk-for-python sdk/servicebus/azure-servicebus/README.md |
| Redis Streams | `REDIS_URL` | `redis://localhost:6379/0` | Same as D5 Redis. | as D5 |

### D6 Search

| Option | Variables | Example value | Read by | Source, seen 2026-12-26 |
|---|---|---|---|---|
| OpenSearch / Elasticsearch | `OPENSEARCH_URL` or `ELASTICSEARCH_URL` | `http://localhost:9200` | **Our convention.** No env read was found in the opensearch-py user guide. Port 9200 is standard. | Not verified |
| Algolia | `ALGOLIA_APPLICATION_ID`, `ALGOLIA_API_KEY` | empty | **Docs convention**: Algolia's SDK install page uses these names many times. In Next.js/Vite the search-only key must be public, for example `NEXT_PUBLIC_ALGOLIA_APPLICATION_ID` and `NEXT_PUBLIC_ALGOLIA_SEARCH_KEY` (our naming). | https://www.algolia.com/doc/libraries/sdk/install |
| Vector DB: Qdrant | `QDRANT_URL`, `QDRANT_API_KEY` | `http://localhost:6333`, empty | **Our convention**: the qdrant-client README shows `localhost:6333` but no env var. Qdrant docs give 6333 (HTTP) and 6334 (gRPC). | https://qdrant.tech/documentation/quickstart/ ; qdrant/qdrant-client README |
| Vector DB: pgvector | `DATABASE_URL` | as PostgreSQL | Uses the primary Postgres connection. | |

### D7 Auth

| Option | Variables | Example value | Read by | Source, seen 2026-12-26 |
|---|---|---|---|---|
| AWS Cognito | `COGNITO_USER_POOL_ID`, `COGNITO_CLIENT_ID`, `AWS_REGION` | empty, empty, `us-east-1` | Region: **SDK reads**. Pool and client ids: **our convention** (no SDK reads them). | AWS sdkref (region) |
| Auth0 | `AUTH0_DOMAIN`, `AUTH0_CLIENT_ID`, `AUTH0_CLIENT_SECRET`, `AUTH0_SECRET`, `APP_BASE_URL` | empty ×4, `http://localhost:3000` | **SDK reads** (`@auth0/nextjs-auth0` v4 README). Backends that only validate JWTs need just the domain and audience (`AUTH0_AUDIENCE` is our convention, not verified). | auth0/nextjs-auth0 README |
| Firebase Auth | `GOOGLE_APPLICATION_CREDENTIALS`, `FIREBASE_AUTH_EMULATOR_HOST` | empty, `127.0.0.1:9099` | **SDK reads** (Firebase Admin). Docs show `127.0.0.1:9099`. The web client needs public config (`NEXT_PUBLIC_FIREBASE_API_KEY` and others: our naming). | https://firebase.google.com/docs/emulator-suite/connect_auth |
| Clerk | `CLERK_SECRET_KEY`, `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | empty | **SDK reads** (`@clerk/nextjs` server constants and env merge). For Vite apps, `VITE_CLERK_PUBLISHABLE_KEY` (not verified in source). | clerk/javascript packages/nextjs/src/server/constants.ts , utils/mergeNextClerkPropsWithEnv.ts |
| Keycloak | `KEYCLOAK_URL`, `KEYCLOAK_REALM`, `KEYCLOAK_CLIENT_ID`, `KEYCLOAK_CLIENT_SECRET` (Spring: `SPRING_SECURITY_OAUTH2_RESOURCESERVER_JWT_ISSUERURI`) | `http://localhost:8080`, `app`, `app`, empty | **Our convention.** The Spring name is derived from `spring.security.oauth2.resourceserver.jwt.issuer-uri`. Port 8080 not re-verified. | Not verified |
| Entra ID | `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET` | empty | **SDK reads** (azure-identity). For user sign-in with MSAL, the names are our convention. Auth.js reads `AUTH_MICROSOFT_ENTRA_ID_*` (pattern only, not verified). | azure-identity _constants.py |
| Framework's own auth (sessions/JWT) | Rails: `SECRET_KEY_BASE`. Auth.js (Next.js): `AUTH_SECRET` (plus `AUTH_URL`, `AUTH_TRUST_HOST`). Django: `SECRET_KEY` is a setting, **not** read from env; reading `DJANGO_SECRET_KEY` is a common pattern only. Other stacks: **no standard**. Proposal: `SESSION_SECRET` (cookie sessions) or `JWT_SECRET` (signed tokens), example empty, with a comment on how to generate one (for example `openssl rand -hex 32`). | Rails and Auth.js **read** theirs; the rest are our convention | rails railties/lib/rails/application.rb line ~509; nextauthjs/next-auth packages/core/src/lib/utils/env.ts |

### D10 File storage

| Option | Variables | Example value | Read by | Source, seen 2026-12-26 |
|---|---|---|---|---|
| S3 | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION`, `AWS_ENDPOINT_URL_S3`, `S3_BUCKET` | empty, empty, `us-east-1`, `http://localhost:4566` (LocalStack) or `http://localhost:9000` (MinIO), `app-uploads` | Credentials, region and endpoint: **SDK reads** (verified, see the cross-cutting table; current SDKs only). `S3_BUCKET`: **our convention**. MinIO and other local S3 servers usually also need path-style addressing; `AWS_S3_FORCE_PATH_STYLE` is not a cross-SDK variable (not verified), so set it in code. | AWS sdkref feature-ss-endpoints |
| GCS | `GOOGLE_APPLICATION_CREDENTIALS`, `GCS_BUCKET`, `STORAGE_EMULATOR_HOST` | empty, `app-uploads`, `http://localhost:4443` | Credentials: **SDK reads**. `STORAGE_EMULATOR_HOST`: **read by** python-storage and nodejs-storage. The Python source notes that despite the name it includes the scheme. Port 4443 (fake-gcs-server) not verified. Bucket: our convention. | googleapis/python-storage google/cloud/storage/_helpers.py line 36; googleapis/nodejs-storage src/storage.ts |
| Azure Blob | `AZURE_STORAGE_CONNECTION_STRING` (or `AZURE_STORAGE_ACCOUNT` + `AZURE_STORAGE_KEY`), `AZURE_STORAGE_CONTAINER` | `UseDevelopmentStorage=true` (Azurite, Blob on `127.0.0.1:10000`) | **Azure CLI reads** `AZURE_STORAGE_CONNECTION_STRING`, `AZURE_STORAGE_ACCOUNT`, `AZURE_STORAGE_KEY`, `AZURE_STORAGE_SAS_TOKEN`. The SDKs take the connection string as a parameter (docs convention). Azurite port 10000 was seen. The `UseDevelopmentStorage=true` shortcut was **not** re-verified. The container name is our convention. | https://learn.microsoft.com/en-us/cli/azure/storage/blob ; https://learn.microsoft.com/en-us/azure/storage/common/storage-use-azurite |

### D11 Payments

| Option | Variables | Example value | Read by | Source, seen 2026-12-26 |
|---|---|---|---|---|
| Stripe | `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY` / `VITE_STRIPE_PUBLISHABLE_KEY` | empty | **Docs convention**: the stripe-node README passes `process.env.STRIPE_SECRET_KEY`; the SDK does not read it. The webhook and publishable names were not verified today. | stripe/stripe-node README lines 77, 93 |
| Razorpay | `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` | empty | **Our convention.** Docs name the credentials `key_id` / `key_secret` and say to "store the secret in your server's environment variables" but give no variable name. The SDK README uses `YOUR_KEY_ID` placeholders. | https://razorpay.com/docs/payments/dashboard/account-settings/api-key-secrets ; razorpay/razorpay-node README |
| Cashfree | `CASHFREE_CLIENT_ID`, `CASHFREE_CLIENT_SECRET`, `CASHFREE_ENV` (`sandbox`/`production`) | empty, empty, `sandbox` | **Our convention.** Docs and SDK use the `x-client-id` / `x-client-secret` headers (`XClientId` / `XClientSecret` in the SDK). | https://www.cashfree.com/docs/api-reference/authentication ; cashfree/cashfree-pg README |
| PayU | `PAYU_MERCHANT_KEY`, `PAYU_MERCHANT_SALT` | empty | **Our convention.** Docs call them "Merchant Key and Salt". | https://docs.payu.in/docs/generate-test-merchant-key-and-salt |

### D12 Email

| Option | Variables | Example value | Read by | Source, seen 2026-12-26 |
|---|---|---|---|---|
| AWS SES | AWS credential vars, `AWS_REGION`, optional `AWS_ENDPOINT_URL_SESV2` / `_SES`, `EMAIL_FROM` | empty, `us-east-1` | **SDK reads** (except `EMAIL_FROM`, our convention). | AWS sdkref |
| SendGrid | `SENDGRID_API_KEY` | empty | **Docs convention** (`@sendgrid/mail` README). | sendgrid/sendgrid-nodejs packages/mail/README.md |
| Postmark | `POSTMARK_SERVER_TOKEN` | empty | **Our convention.** The postmark.js README had no env var. Postmark calls the credential the "Server API token". | Not verified |
| Mailgun | `MAILGUN_API_KEY`, `MAILGUN_DOMAIN` | empty | `MAILGUN_API_KEY`: **docs convention** (mailgun.js README, `process.env.MAILGUN_API_KEY`). `MAILGUN_DOMAIN`: our convention. | mailgun/mailgun.js README line 56 |
| Resend | `RESEND_API_KEY` (optional `RESEND_BASE_URL`) | empty | **SDK reads** (resend-node `src/resend.ts`; the error message says to set `RESEND_API_KEY`). | resend/resend-node src/resend.ts lines 37, 106 |
| Local SMTP (Mailpit) | `SMTP_HOST`, `SMTP_PORT` (or `SMTP_URL`) | `localhost`, `1025` (web UI on 8025) | Mailpit defaults: SMTP `0.0.0.0:1025`, UI `0.0.0.0:8025` (verified). The variable names are **our convention**. Spring Boot: `SPRING_MAIL_HOST` / `SPRING_MAIL_PORT` (derived). Django: `EMAIL_HOST` / `EMAIL_PORT` are settings, not env. | https://mailpit.axllent.org/docs/configuration/runtime-options/ |

### E6 Push

| Option | Variables | Example value | Read by | Source, seen 2026-12-26 |
|---|---|---|---|---|
| FCM | `GOOGLE_APPLICATION_CREDENTIALS` (optional `FIREBASE_CONFIG`) | empty | **SDK reads** (Firebase Admin setup docs). | https://firebase.google.com/docs/admin/setup |
| OneSignal | `ONESIGNAL_APP_ID`, `ONESIGNAL_REST_API_KEY` | empty | **Our convention.** Docs name "App ID" and "REST API Key" (server-only). The node SDK README had no env var. | https://documentation.onesignal.com/docs/en/keys-and-ids |

### AI2 LLM

| Option | Variables | Example value | Read by | Source, seen 2026-12-26 |
|---|---|---|---|---|
| Claude (Anthropic API) | `ANTHROPIC_API_KEY` (optional `ANTHROPIC_BASE_URL`) | empty | **SDK reads** (anthropic-sdk-python `_client.py`). It also reads `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_PROFILE`, `ANTHROPIC_WEBHOOK_SIGNING_KEY`, `ANTHROPIC_CUSTOM_HEADERS`. | anthropics/anthropic-sdk-python src/anthropic/_client.py lines 88-211 |
| OpenAI | `OPENAI_API_KEY` (optional `OPENAI_BASE_URL`, `OPENAI_ORG_ID`, `OPENAI_PROJECT_ID`) | empty | **SDK reads** (openai-python docstring; the README documents `OPENAI_BASE_URL`). | openai/openai-python src/openai/_client.py line 318; README |
| Google Gemini | `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) | empty | **SDK reads** both; if both are set, `GOOGLE_API_KEY` wins (docs). For Vertex AI: `GOOGLE_GENAI_USE_VERTEXAI`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`. | https://ai.google.dev/gemini-api/docs/api-key ; googleapis/python-genai _api_client.py |
| AWS Bedrock | AWS credential vars + `AWS_REGION`, or `AWS_BEARER_TOKEN_BEDROCK` (Bedrock API key) | empty, `us-east-1` | **SDK reads.** Bedrock docs: "The Amazon Bedrock service recognizes the environment variable `AWS_BEARER_TOKEN_BEDROCK`". | https://docs.aws.amazon.com/bedrock/latest/userguide/api-keys-use.html |
| Azure OpenAI / Foundry | v1 API: `OPENAI_BASE_URL` (`https://<resource>.openai.azure.com/openai/v1/`) + `OPENAI_API_KEY`. Legacy `AzureOpenAI` client: `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_ENDPOINT`, `OPENAI_API_VERSION` (or `AZURE_OPENAI_AD_TOKEN`) | empty | **SDK reads** (openai-python `lib/azure.py`). Microsoft's v1 docs use the plain OpenAI client with `OPENAI_BASE_URL` / `OPENAI_API_KEY`. | openai/openai-python src/openai/lib/azure.py lines 117-345; https://learn.microsoft.com/en-us/azure/foundry/openai/api-version-lifecycle |
| Self-hosted (Ollama) | `OLLAMA_HOST` | `http://localhost:11434` | **SDK reads** (ollama-python `_client.py`; the default is `http://127.0.0.1:11434`). | ollama/ollama-python ollama/_client.py line 119 |

### AI8 LLM tracing

| Option | Variables | Example value | Read by | Source, seen 2026-12-26 |
|---|---|---|---|---|
| LangSmith | `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_ENDPOINT`, `LANGSMITH_PROJECT` | `false`, empty, empty, `app` | **SDK reads** (langsmith-sdk python README). Older `LANGCHAIN_*` names still appear in utils.py. | langchain-ai/langsmith-sdk python/README.md |
| Langfuse | `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` (older: `LANGFUSE_HOST`) | empty, empty, `http://localhost:3000` if self-hosted | **SDK reads** (langfuse-python environment_variables.py lists `LANGFUSE_BASE_URL` and `LANGFUSE_HOST`). Port 3000 for self-hosted not verified. | langfuse/langfuse-python langfuse/_client/environment_variables.py |
| Arize Phoenix | `PHOENIX_COLLECTOR_ENDPOINT`, `PHOENIX_API_KEY`, `PHOENIX_PROJECT_NAME` | `http://localhost:6006`, empty, `app` | **SDK reads** (phoenix-otel settings.py; it also honours `OTEL_EXPORTER_OTLP_ENDPOINT` / `_HEADERS`). Docs: HTTP port 6006, gRPC 4317. | Arize-ai/phoenix packages/phoenix-otel/src/phoenix/otel/settings.py; https://arize.com/docs/phoenix/self-hosting/configuration |
| Helicone | `HELICONE_API_KEY` | empty | **Docs convention.** The quick start uses `HELICONE_API_KEY` with the gateway `https://ai-gateway.helicone.ai`. It is passed as a header or key, not read by an SDK. | https://docs.helicone.ai/getting-started/quick-start |

### L2 APM

| Option | Variables | Example value | Read by | Source, seen 2026-12-26 |
|---|---|---|---|---|
| Sentry | `SENTRY_DSN`, `SENTRY_ENVIRONMENT`, `SENTRY_RELEASE` (JS also `SENTRY_TRACES_SAMPLE_RATE`) | empty, `development`, empty | **SDK reads** (sentry-python client.py/utils.py; sentry-javascript node `sdk/index.ts` reads DSN, ENVIRONMENT, TRACES_SAMPLE_RATE). Browser apps need the DSN as `NEXT_PUBLIC_SENTRY_DSN` / `VITE_SENTRY_DSN` (the prefix rule; the exact names come from Sentry wizards and were not verified). | getsentry/sentry-python sentry_sdk/client.py; getsentry/sentry-javascript packages/node/src/sdk/index.ts |
| New Relic | `NEW_RELIC_LICENSE_KEY`, `NEW_RELIC_APP_NAME` | empty, `app` | **Agent reads** (Node and Python agent configuration docs). | https://docs.newrelic.com/docs/apm/agents/nodejs-agent/installation-configuration/nodejs-agent-configuration/ ; …/python-agent-configuration/ |
| Datadog APM | `DD_SERVICE`, `DD_ENV`, `DD_VERSION` (+ `DD_AGENT_HOST` for the tracer; `DD_API_KEY` on the Agent, not the app) | `app`, `development`, empty | **SDK reads** `DD_ENV/SERVICE/VERSION` (unified service tagging docs). `DD_AGENT_HOST` and port 8126 were not verified today (the page did not load). | https://docs.datadoghq.com/getting_started/tagging/unified_service_tagging/ |
| Elastic APM | `ELASTIC_APM_SERVER_URL`, `ELASTIC_APM_SERVICE_NAME`, `ELASTIC_APM_SECRET_TOKEN`, `ELASTIC_APM_ENVIRONMENT` | `http://localhost:8200`, `app`, empty, `development` | **Agent reads** (the Python agent builds env keys as `"ELASTIC_APM_" + key`; `SERVER_URL` defaults to `http://127.0.0.1:8200`). | elastic/apm-agent-python elasticapm/conf/__init__.py lines 132, 596-607 |

### L4 Analytics

| Option | Variables | Example value | Read by | Browser-side? | Source, seen 2026-12-26 |
|---|---|---|---|---|---|
| GA4 | `NEXT_PUBLIC_GA_MEASUREMENT_ID` / `VITE_GA_MEASUREMENT_ID` | empty | **Our convention** (gtag and `@next/third-parties` take the id as a prop). | Yes | Not verified |
| Mixpanel | `NEXT_PUBLIC_MIXPANEL_TOKEN` / `VITE_MIXPANEL_TOKEN`; server `MIXPANEL_TOKEN` | empty | **Our convention.** | Browser and server | Not verified |
| PostHog | Next.js: `NEXT_PUBLIC_POSTHOG_PROJECT_TOKEN`, `NEXT_PUBLIC_POSTHOG_HOST`. React/Vite: `VITE_POSTHOG_PROJECT_TOKEN`, `VITE_POSTHOG_HOST`. Server: `POSTHOG_PROJECT_TOKEN`, `POSTHOG_HOST` (our naming) | empty, `https://us.i.posthog.com` | **Docs convention.** The current PostHog docs use `…_PROJECT_TOKEN`, not the older `…_POSTHOG_KEY`. | Browser and server | https://posthog.com/docs/libraries/next-js ; https://posthog.com/docs/libraries/react |
| Amplitude | `NEXT_PUBLIC_AMPLITUDE_API_KEY` / `VITE_AMPLITUDE_API_KEY` | empty | **Our convention.** | Yes (key is public) | Not verified |

### N9 Feature flags

| Option | Variables | Example value | Read by | Source, seen 2026-12-26 |
|---|---|---|---|---|
| Unleash | `UNLEASH_URL`, `UNLEASH_API_TOKEN`, `UNLEASH_APP_NAME` | `http://localhost:4242/api`, empty, `app` | **Our convention.** No env var was found in the Node SDK docs or READMEs I could fetch. Port 4242 not verified today. | Not verified |
| LaunchDarkly | `LAUNCHDARKLY_SDK_KEY` (client-side: `NEXT_PUBLIC_LAUNCHDARKLY_CLIENT_ID`, our naming) | empty | **Docs convention** (LaunchDarkly's official hello-node-server example). The SDK does not read it. | launchdarkly/hello-node-server README |
| PostHog flags | same as L4 PostHog (server-side flag evaluation may also need a personal or feature-flags secure key; name not verified) | | | posthog docs |

### OpenTelemetry (general)

| Variable | Example value | Read by | Source, seen 2026-12-26 |
|---|---|---|---|
| `OTEL_SERVICE_NAME` | `app` | **Spec**: SDKs read it | open-telemetry/opentelemetry-specification specification/configuration/sdk-environment-variables.md |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | `http://localhost:4318` (OTLP/HTTP) or `http://localhost:4317` (gRPC) | **Spec**: the defaults are exactly these. For HTTP, signal paths `/v1/traces` etc. are appended to the base URL. | specification/protocol/exporter.md lines 26-33, 117-140 |
| `OTEL_EXPORTER_OTLP_PROTOCOL` | `http/protobuf` | Spec | exporter.md line 86 |
| `OTEL_EXPORTER_OTLP_HEADERS` | empty | Spec | exporter.md line 58 |
| `OTEL_RESOURCE_ATTRIBUTES`, `OTEL_TRACES_EXPORTER` | `deployment.environment.name=development`, `otlp` | Spec | sdk-environment-variables.md |

## Not verified

- **Standard ports quoted from memory**, not re-checked today: PostgreSQL 5432, MySQL 3306, SQL Server 1433, MongoDB 27017 (seen in the driver README), Redis 6379, Memcached 11211, Kafka 9092, RabbitMQ 5672, OpenSearch/Elasticsearch 9200, DynamoDB Local 8000, LocalStack 4566, MinIO 9000, fake-gcs-server 4443, Keycloak 8080, Unleash 4242, Langfuse 3000, Datadog Agent 8126.
- **MongoDB**: the `MONGODB_URI` name was not seen in a primary source.
- **Pub/Sub**: whether the client libraries read `PUBSUB_PROJECT_ID`.
- **Firestore**: whether every SDK reads `GOOGLE_CLOUD_PROJECT`.
- **Azure**: the Azurite `UseDevelopmentStorage=true` string; any Service Bus connection-string variable name.
- **Stripe**: `STRIPE_WEBHOOK_SECRET` and the publishable-key names.
- **Datadog**: `DD_AGENT_HOST` / `DD_TRACE_AGENT_URL` (the tracer config page did not load).
- **Unleash**: any official env var names.
- **Names marked "Our convention"**: Kafka, RabbitMQ, OpenSearch, Qdrant, Cognito ids, Keycloak, Razorpay, Cashfree, PayU, Postmark, OneSignal, GA4, Mixpanel, Amplitude. These are proposals with no primary source.
- **Clerk for Vite**: `VITE_CLERK_PUBLISHABLE_KEY`.
- **Sentry public DSN**: the `NEXT_PUBLIC_` / `VITE_` names.
- **Auth.js Entra ID**: `AUTH_MICROSOFT_ENTRA_ID_*`.
- **Go and Rust drivers** other than pgx and sqlx: no other driver was checked for env reads.
- **Django**: there is no `DATABASE_URL` in Django core (0 hits in docs/ref/settings.txt). That `SECRET_KEY` is never read from env is from the docs' design, not a dedicated check.

## Recommendation
Option B. Use the name the SDK or framework reads where there is one (AWS, Google, Azure credentials and endpoints, Anthropic, OpenAI, Gemini, Bedrock, Resend, Sentry, New Relic, Datadog, Elastic, LangSmith, Langfuse, Phoenix, OpenTelemetry, Clerk, Auth0 for Next.js, Firebase emulators, Pub/Sub emulator), then the provider's docs name, then our own, which the generated comment marks as "our proposal". Spring Boot gets `SPRING_DATASOURCE_*` instead of `DATABASE_URL`, since it reads no `DATABASE_URL`. Browser-side names get the bundler's prefix (`NEXT_PUBLIC_`, `VITE_`) and only values that are public by design. Local endpoints for LocalStack, the Firebase emulators and Mailpit appear only when F12 picks that stand-in. Runner-up: option C, which lost because it writes unused code into every stack; it stays the D17 TODO in the README.

Not covered by this research: Pinecone, Weaviate and Chroma (AI5) names are our proposals, not checked against their SDKs.
