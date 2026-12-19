# SmartTransit BD

An IoT and computer vision based intelligent public transport platform for Bangladesh.

## Project status

This repository establishes the monorepo layout and architecture plan from scratch. Application features, service implementations, dependency manifests, and deployment configurations are not included yet. The technology choices below are targets, not installed dependencies.

## Repository structure

```text
SmartTransit-BD/
├── frontend/             # Passenger and operations web interfaces
├── backend/              # APIs, real-time delivery, and background workers
├── firmware/             # ESP32 device firmware and modem/GNSS integration
├── vision/               # Raspberry Pi camera and seat detection pipeline
├── docs/
│   └── ARCHITECTURE.md   # Planned components, boundaries, and development phases
├── docker-compose.yml    # Empty local orchestration scaffold
├── .gitignore
└── README.md
```

Component directories are placeholders; `.gitkeep` files retain empty directories in Git.

## Planned technology stack

| Area | Technologies |
| --- | --- |
| Frontend | Next.js, TypeScript, Tailwind CSS, shadcn/ui, Lucide React, Framer Motion |
| Client data and state | TanStack Query, Zustand, Zod |
| Maps and charts | MapLibre GL JS or Leaflet (selection pending), OpenStreetMap data, Recharts |
| Backend | Django, Django REST Framework, Django Channels, GeoDjango, SimpleJWT |
| Data and background processing | PostgreSQL with PostGIS, Redis, Celery |
| IoT | ESP32, A7670E 4G modem, GNSS/GPS |
| Computer vision | Raspberry Pi, camera, YOLO-based seat detection |

## Planned architecture

The frontend will consume versioned backend APIs and receive live updates through Django Channels. ESP32 devices will send authenticated telemetry over cellular connections. Raspberry Pi nodes will process camera frames locally and report derived seat occupancy. Django will validate incoming data, persist spatial and operational records in PostgreSQL/PostGIS, and publish appropriate updates. Redis will support Channels and Celery; Celery workers will handle asynchronous processing.

See [the architecture plan](docs/ARCHITECTURE.md) for component responsibilities, data flows, operational concerns, and unresolved decisions.

## Development phases

1. **Foundation:** agree on domain vocabulary, component contracts, deployment assumptions, and toolchain versions.
2. **Platform setup:** initialize frontend and backend projects, local infrastructure, CI, and environment configuration.
3. **IoT connectivity:** validate hardware, modem/GNSS operation, telemetry contracts, and reconnect behavior.
4. **Vision validation:** collect consented data, define seat occupancy labels, and benchmark edge inference.
5. **End-to-end integration:** connect validated telemetry and occupancy pipelines to APIs and web interfaces.
6. **Production readiness:** complete security, privacy, observability, load testing, recovery, and a limited pilot.

Each phase has acceptance criteria in the architecture document. No application features are implemented in this scaffold.

## Local development

There are no runnable application services or installation steps yet. `docker-compose.yml` deliberately contains no services. Runtime versions, dependency lockfiles, environment templates, and development commands will be introduced during platform setup.

Do not commit secrets, real device credentials, passenger data, camera recordings, or model training datasets. Future environment examples must contain placeholders only.

## Documentation

- [Architecture and development phases](docs/ARCHITECTURE.md)

## Contribution approach

Keep each component within its directory and document cross-component contracts in `docs/`. Record major decisions before implementing integrations. Future changes should include validation appropriate to their component and keep setup documentation current.

## License

A license has not been selected. Add an explicit license before external distribution.
# SmartTransit-BD
