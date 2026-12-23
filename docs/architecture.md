# Architecture

BestCart ranks food-delivery and quick-commerce apps by the total a shopper would actually pay.
Every price in this repository is **synthetic** unless a result is explicitly labelled live.

## The one idea

Language models read and explain. Code decides every number.

- The model turns a sentence into a typed basket, and phrases an explanation.
- `landed_cost(quote, cart)` in `src/bestcart/pricing.py` is a pure function that computes every
  total, in integer paise, with no floats.
- A verifier checks each amount in an explanation against the engine's breakdown. An unfaithful
  explanation is replaced by a template and the replacement is shown as a warning.

## Request flow: typed comparison

```mermaid
flowchart LR
  A[Typed request] --> B[parse<br/>LLM]
  B --> C[search<br/>adapters]
  C --> D[match<br/>embeddings + rules]
  D -->|nothing found| E[clarify<br/>pause and ask]
  E --> D
  D --> F[price<br/>landed_cost]
  F --> G[rank]
  G --> H[explain<br/>LLM + verifier]
```

Saved account settings (card, memberships, first order) enter at **price**, and only where the
request is silent. What the request says always wins.

## Request flow: browse, list, check

```mermaid
flowchart LR
  A[Aisle] --> B[Compare one product<br/>on every app]
  B --> C[Add on one app]
  C --> D[(Saved list)]
  D --> E[Check my list<br/>price on every app]
  E --> F{All items on<br/>one app?}
  F -->|yes| G[Estimated total]
  F -->|no| H[Alert: add items from the same platform<br/>+ estimate per app + best single app]
```

An app that lacks any item on the list is shown as not priced. It never gets a total with a hole in it.

## Layers

Dependencies point inward. `tests/test_import_boundaries.py` fails the build if an inner layer
imports an outer one.

| Layer | Packages | Job |
|---|---|---|
| Core | `money`, `models`, `pricing` | Integer-paise money, domain models, the landed-cost engine |
| Data sources | `adapters`, `realdata`, `mcp_client` | One `PlatformAdapter` interface; fixtures are labelled synthetic |
| Understanding | `matching`, `offers` | Same-product matching; offer text to structured terms |
| Orchestration | `agent` | The LangGraph pipeline, clarification, explanation checks, tracing |
| Product | `catalog`, `checkout`, `accounts`, `db` | Synthetic catalog, list pricing, sign-in, storage |
| Delivery | `api`, `mcp_server`, `web/` | HTTP API, MCP server, React app |

## Decisions and why

| Decision | Why |
|---|---|
| Money is integer paise everywhere, including API schemas and the database | No float can reach a price |
| The model never calculates | Arithmetic is testable and reproducible; a model's is neither |
| Explanations are verified | A fluent wrong number is worse than a plain right one |
| Incomplete platforms never get totals | A total that ignores a missing item would look cheaper than it is |
| Request text beats saved settings | The person's words in this request are the most specific signal |
| Own email and password sign-in | Free, no third party; scrypt hashes, hashed session tokens in the database, an HttpOnly SameSite=Lax cookie, lockout after repeated failures |
| Guests can compare, nothing is saved for them | Lowest barrier, no data kept without an account |
| The catalog loader refuses non-synthetic data | Keeps invented prices from being mistaken for real ones |
| Tracing goes to a local JSONL sink | Free, private, and it records counts and labels, never request text or prices |
| Web types are generated from the API's OpenAPI file | The UI cannot drift from the server |

## Storage

SQLAlchemy 2 with Alembic migrations (SQLite in tests): comparison history, users and sessions,
and the saved list (one row per user and product; re-adding merges the quantity, capped at 20 per
item and 50 items).

## What is not built

No payments, no live price feeds, no login automation or scraping. Real data would come only
through official MCP servers and APIs, or a person's own screenshots. See the README for limits.
