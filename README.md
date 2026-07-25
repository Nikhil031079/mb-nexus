# MB Nexus

Open Source AI Business Operating System

## Overview

MB Nexus is an open, AI-powered Business Operating System designed to help businesses manage operations through modular services, automation, and local AI. It is self-hostable, plugin-based, and community-driven.

## Project Structure

```
mb-nexus/
├── apps/
│   └── api/                    # FastAPI backend
│       ├── app/                # Application source code
│       │   ├── core/           # Kernel, health, versioning
│       │   ├── api/            # Route handlers
│       │   ├── config/         # Configuration management
│       │   ├── events/         # Event system (future)
│       │   ├── models/         # Data models (future)
│       │   ├── schemas/        # API schemas (future)
│       │   ├── services/       # Business services (future)
│       │   ├── utils/          # Shared utilities (future)
│       │   └── main.py         # Application entry point
│       ├── pyproject.toml      # Project configuration
│       ├── requirements.txt    # Production dependencies
│       └── requirements-dev.txt # Development dependencies
├── context/                    # Project context documents
├── docker/                     # Docker configuration
│   ├── Dockerfile.api          # API container image
│   └── docker-compose.yml      # Container orchestration
├── docs/                       # Documentation
│   └── ENGINEERING_BIBLE/      # Engineering standards
├── packages/                   # Shared packages (future)
├── plugins/                    # Plugin system (future)
├── prompts/                    # AI prompt templates
│   ├── chatgpt/
│   ├── claude/
│   ├── copilot/
│   ├── cursor/
│   └── gemini/
├── scripts/                    # Development scripts
│   ├── bootstrap.ps1           # Setup environment
│   ├── clean.ps1               # Remove caches
│   ├── doctor.ps1              # Check environment
│   ├── initialize-workspace.ps1 # Create workspace
│   ├── update.ps1              # Update dependencies
│   └── verify.ps1              # Run all checks
├── tests/                      # Test suite
├── .editorconfig               # Editor configuration
├── .env.example                # Environment template
├── .gitignore                  # Git ignore rules
├── bootstrap.ps1               # Root bootstrap (delegates to scripts/)
├── LICENSE                     # MIT License
└── README.md                   # This file
```

## Tech Stack

- **Backend:** Python 3.11+, FastAPI, Uvicorn
- **Database:** PostgreSQL (planned)
- **Cache:** Redis (planned)
- **AI:** Ollama, Local Models (planned)
- **Containers:** Docker
- **Frontend:** React, Next.js, TypeScript (planned)

## Prerequisites

- Python 3.11 or higher
- Git
- Docker (optional, for containerized deployment)

## Quick Start

### 1. Clone the repository

```bash
git clone https://github.com/your-org/mb-nexus.git
cd mb-nexus
```

### 2. Bootstrap the environment

```powershell
.\bootstrap.ps1
```

This will:
- Create a Python virtual environment
- Install all dependencies
- Copy `.env.example` to `.env`

### 3. Activate the virtual environment

```powershell
.\apps\api\.venv\Scripts\Activate.ps1
```

### 4. Start the API server

```powershell
uvicorn app.main:app --reload --app-dir apps\api
```

The API will be available at `http://localhost:8000`.

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Service info and version |
| GET | `/health` | Health check |
| GET | `/routes` | List all registered routes |
| GET | `/docs` | Swagger UI documentation |
| GET | `/redoc` | ReDoc documentation |

## Running with Docker

### Build and start

```powershell
cd docker
docker compose up --build
```

### Stop

```powershell
docker compose down
```

The API will be available at `http://localhost:8000`.

## Running Tests

```powershell
cd apps\api
python -m pytest ..\..\tests -v
```

Or use the verification script:

```powershell
.\scripts\verify.ps1
```

## Development Scripts

| Script | Purpose |
|--------|---------|
| `bootstrap.ps1` | Set up the development environment |
| `scripts\doctor.ps1` | Verify tools and project structure |
| `scripts\verify.ps1` | Run linting, tests, and API health check |
| `scripts\clean.ps1` | Remove caches and build artifacts |
| `scripts\update.ps1` | Update dependencies |
| `scripts\initialize-workspace.ps1` | Create workspace directory structure |

## Code Quality

Linting is configured via `ruff` in `apps/api/pyproject.toml`.

```powershell
cd apps\api
ruff check app
ruff format app
```

Editor configuration is in `.editorconfig` for consistent formatting across IDEs.

## Environment Variables

Copy `.env.example` to `.env` and configure:

```env
ENVIRONMENT=development
DEBUG=true
LOG_LEVEL=info
API_HOST=0.0.0.0
API_PORT=8000
```

## License

MIT License - see [LICENSE](LICENSE) for details.
