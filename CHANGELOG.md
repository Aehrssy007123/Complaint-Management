# Changelog

All notable changes to the **Shoption AI-Powered Complaint Management Portal** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Phase 1 monorepo scaffold (`apps/api`, `apps/web`, `catalog`, `docs`, `.github`).
- Root `.env.example`, `docker-compose.yml` (postgres+pgvector, redis, api, worker, web), and `Makefile`.
- Strict `pydantic-settings` root `.env` loader (`apps/api/app/core/config.py`) with fail-fast validation.
- Versioned health endpoint (`GET /api/v1/health`) with CORS and security headers.
- Next.js App Router TypeScript scaffold (`apps/web`) with typed `lib/api-client.ts`.
- Documentation skeleton, Mermaid architecture overview, initial ADRs (`0001`–`0004`), and auto-generated `docs/guides/environment.md`.
- GitHub Actions CI skeleton and PR template with `docs/ai/` enforcement check.
