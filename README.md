# Buscador de Veículos

This project contains a Python scraper API and a React (Vite) web interface, both of which can be run using Docker.

## Project Structure

```
Buscador de Veiculos
├── Scraper
│   ├── main.py
│   ├── api.py
│   ├── requirements.txt
│   └── Dockerfile.scraper
├── web-interface
│   ├── src
│   ├── package.json
│   └── Dockerfile.web
├── docker-compose.yml
└── README.md
```

## Prerequisites

- Docker Desktop (installed **and running**)
- Docker Compose v2 (`docker compose`)

## Running the Applications

1. Start Docker Desktop and wait until it is running.

2. From the project root, build and start both services:
   ```
   docker compose up --build
   ```
   Add `-d` to run in the background:
   ```
   docker compose up --build -d
   ```

This starts:

| Service | URL | Description |
|---|---|---|
| scraper | http://localhost:8000 | Python scraper API (FastAPI/uvicorn) |
| web | http://localhost:5173 | React + Vite dev server |

- The web interface consumes the scraper API at `http://localhost:8000` (configured via the `VITE_SCRAPER_API` env var).

## Hot Reload

Both services mount the source code as volumes, so code changes show up without rebuilding:

- `./Scraper` → `/app` (scraper container)
- `./web-interface` → `/usr/src/app` (web container)

A rebuild (`docker compose up --build`) is only needed when `requirements.txt` or `package.json` change.

## Stopping the Applications

Press `CTRL+C` in the terminal where Docker Compose is running (foreground mode), or run:
```
docker compose down
```

## Useful Commands

```
docker compose ps                 # service status
docker compose logs -f scraper    # follow scraper logs
docker compose logs -f web        # follow web logs
```

## Additional Information

- For details on the scraper, refer to `Scraper/README.txt`.
- Scheduler pacing (env vars `SCRAPER_JITTER_SEGUNDOS`, `SCRAPER_JANELA_DIURNA`): see "Agenda humanizada" in `docs/DESENHO_MONITORAMENTOS.md`.
- Notification setup: see `NOTIFICATIONS_README.md`.
