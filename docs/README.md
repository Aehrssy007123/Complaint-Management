# Shoption Complaint Portal Documentation

Welcome to the engineering and operations documentation for the **Shoption Complaint Management Portal**.

## Sections

- **Architecture**
  - [System Overview](architecture/overview.md) (components, data flow, and async pipeline diagrams)
  - [Security Architecture](architecture/security.md) (encryption at rest, MultiFernet rotation, Argon2id, JWT cookies)
  - Architecture Decision Records (ADRs):
    - [ADR 0001: Monorepo and Layered Backend Architecture](architecture/decisions/0001-monorepo-and-layered-architecture.md)
    - [ADR 0002: PostgreSQL 16 + pgvector and Local Multilingual Embeddings](architecture/decisions/0002-postgres-pgvector-and-local-embeddings.md)
    - [ADR 0003: Local Speech-to-Text and Encrypted Audio/PII Storage](architecture/decisions/0003-local-stt-and-encrypted-storage.md)
    - [ADR 0004: Provider Adapter Pattern and Versioned Prompts](architecture/decisions/0004-adapter-pattern-and-versioned-prompts.md)
- **AI & ML Features**
  - [AI Documentation Standard & Index](ai/README.md)
- **API**
  - [API Overview & Conventions](api/README.md)
  - [OpenAPI Specification](api/openapi.json)
- **Guides**
  - [Environment Configuration Reference](guides/environment.md) _(generated from `.env.example`)_
  - [VPS Deployment Guide (Docker Compose + Caddy)](guides/deployment.md)
