# 0001 · Strangler fig instead of a big-bang rewrite

- **Status:** accepted
- **Date:** 2026-12-01

## Context
Northwind's monolith works and earns money. Its problems (coupled releases, a checkout that holds row
locks during a slow card call, catalog reads that cannot scale on their own) hurt, but none of them
justify stopping feature work for a rewrite. Big-bang rewrites tend to run late, chase a moving target
and switch everything over on one high-risk day.

## Decision
Migrate with the **strangler-fig pattern**:
1. Put a routing facade (the gateway) in front of the monolith before anything moves.
2. Extract one capability at a time into a service that owns its code and data.
3. Shift its traffic at the facade, with a rollback path, and freeze the old code path.
4. Retire the monolith only when no route reaches it.

Each step is a git tag (`phase-0-monolith` … `phase-4-services`) that deploys and passes the same
end-to-end smoke tests.

## Consequences
- The system is releasable after every step; the business never waits for "the end".
- For a while two code paths coexist (e.g. the monolith's catalog endpoints, backed by the ACL, until
  phase 4). That is deliberate rollback capacity, not dead code.
- Temporary glue (backfill jobs, anti-corruption layers inside the monolith) is written and later deleted.
  It is the cost of migrating safely.

## Alternatives considered
- **Big-bang rewrite:** rejected for the reasons above.
- **Branch by abstraction only, no facade:** works inside one codebase, but cannot move traffic between
  deployables.
