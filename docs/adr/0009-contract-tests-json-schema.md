# 0009 · Contract tests with JSON Schema in the repository

- **Status:** accepted (supersedes the initial plan to use Pact)
- **Date:** 2026-12-01

## Context
Services must be deployable on their own, so a producer must not break its consumers by accident. Nearly
all service-to-service contracts here are **asynchronous events**. The one synchronous call (orders →
catalog) reuses the public product API, which the smoke tests already pin.

## Decision
- Every event has a **JSON Schema** (draft 2020-12, `additionalProperties: false`) and a canonical example in
  [`contracts/events`](../../contracts/events).
- **Producers** validate the events they actually build against the schema in unit tests
  (`internal/saga/contract_test.go`, `assert_matches_contract`).
- **Consumers** prove they can process the canonical example.
- Each service's CI runs on changes to `contracts/**`, so a schema change runs every affected producer and
  consumer before anything merges.

## Consequences
- No broker or extra infrastructure, and the same check works in Go and Python.
- Contracts live in one repo next to the code. In a multi-repo setup they would move to a schema
  registry with compatibility rules.

## Alternatives considered
- **Pact (consumer-driven, message pacts):** the planned choice. Rejected for now because message-pact
  provider verification needs the Pact FFI native library in both the Go and Python toolchains. That
  adds setup to every CI job for little gain while all contracts live in one repository. It is
  worth revisiting when services split into separate repos.
- **Schema registry (Avro/Protobuf):** the production answer at scale ([production notes](../production.md)).
