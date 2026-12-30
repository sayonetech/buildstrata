# Docker

`docker-compose.yml` runs the app with live reload, for local development.

| Command | What it does | Without make (Windows) |
|---|---|---|
| `make up` | Start everything in Docker (services, then each app with live reload); Ctrl-C stops it | `docker compose up --build` |
| `make down` | Stop the containers (their data is kept) | `docker compose down` |
| `make rebuild` | Rebuild the containers from scratch and start them in the background | `docker compose down`<br>`docker compose up -d --build --wait` |
| `make ps` | Show the containers and whether they are healthy | `docker compose ps` |
| `make logs` | Follow the containers' logs | `docker compose logs -f` |
| `make reset` | Stop the containers and delete their data (database, caches), then start clean | `docker compose down -v` |

Each app's own settings come from its `.env`; in Docker, `docker-compose.yml` sets the addresses of the services (the database is `db`, not `localhost`).

## A port that is already in use

Each port on this machine has a setting. Set it in your shell or in a `.env` file beside `docker-compose.yml`, for example `HOST_WEB_PORT=3001`, then start again. An app that runs on this machine and reaches that service at `localhost` needs the new port in its own `.env` too, and an address this page or the README gives changes with it.

| Setting | Port |
|---|---|
| `HOST_WEB_PORT` | 3000 |
