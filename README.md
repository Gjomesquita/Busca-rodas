# docker-multi-app/README.md

# Docker Multi-App Project

This project contains a Python scraper and a Nest web interface, both of which can be run using Docker. Below are the instructions for setting up and running the applications.

## Project Structure

```
docker-multi-app
├── scraper
│   ├── main.py
│   ├── requirements.txt
│   └── README.md
├── web-interface
│   ├── src
│   │   ├── main.ts
│   │   └── app.module.ts
│   ├── package.json
│   ├── tsconfig.json
│   └── README.md
├── docker-compose.yml
├── Dockerfile.scraper
├── Dockerfile.web
└── README.md
```

## Prerequisites

- Docker
- Docker Compose

## Setup

1. Clone the repository:
   ```
   git clone <repository-url>
   cd docker-multi-app
   ```

2. Build the Docker images:
   ```
   docker-compose build
   ```

## Running the Applications

To run both the scraper and the web interface, use the following command:
```
docker-compose up
```

This will start both services as defined in the `docker-compose.yml` file.

## Accessing the Web Interface

Once the services are running, you can access the web interface at `http://localhost:3000`.

## Stopping the Applications

To stop the applications, press `CTRL+C` in the terminal where the Docker Compose command is running, or run:
```
docker-compose down
```

## Additional Information

- For details on the scraper, refer to the `scraper/README.md`.
- For details on the web interface, refer to the `web-interface/README.md`.