# 0012 · Go for read- and concurrency-heavy services, Python for workflow services; copy plumbing, don't share it

- **Status:** accepted
- **Date:** 2026-12-01

## Context
Independent deployability is easier to believe when services are not all built the same way. More than two
stacks, though, is a zoo that one team cannot maintain.

## Decision
- **Go** for **catalog** (hot read path, small static binary, distroless image) and **inventory**
  (concurrent reservations, row-level locking, a long-running consumer).
- **Python/FastAPI** for **orders** and **payments**: workflow logic where readability matters more than
  raw throughput, and it is the monolith's stack, so moving code is cheap.
- Shared plumbing (outbox, relay, consumer, telemetry) is **copied per service**, not published as a library.
  It is small, and a shared library would re-couple release cycles, the problem this migration removes.

## Consequences
- A fix to the outbox has to be applied in several places (currently three Python copies and one Go copy).
  Acceptable at this size. Past that, publish an internal package with semantic versioning.
- Two toolchains in CI, handled by one reusable workflow (`_service-ci.yml`) with a `language` input.
