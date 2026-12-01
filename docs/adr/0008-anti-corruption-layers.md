# 0008 · Anti-corruption layers

- **Status:** accepted
- **Date:** 2026-12-01

## Context
Two model mismatches show up during the migration:
1. The monolith thinks in NUMERIC dollars and ORM objects, while the new catalog speaks integer cents over HTTP.
2. LegacyPay speaks form fields and two-character result codes (`"00"`, `"51"`), and we cannot change it.

## Decision
Put a translation layer at each boundary and let nothing else know the foreign model:

| ACL | Lives in | Translates |
|---|---|---|
| `catalog_acl.py` | monolith (phases 1–3) | catalog JSON in cents → the monolith's legacy decimal `CatalogProduct`; outages → `CatalogUnavailable` (503) |
| `payment_events.py` | monolith (phase 3) | LegacyPay codes → `PaymentCaptured` / `PaymentDeclined(insufficient_funds …)` |
| `app/acl/legacypay.py` | payments service (phase 4) | the same, plus the wire format; the saga only sees `ChargeOutcome` |

## Consequences
- No published event or service schema contains a provider code (a test asserts `"51"` never appears).
- Changing payment provider means rewriting one module.
- The monolith's ACLs are temporary and are deleted with the monolith.
