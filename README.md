# BestCart

Price-comparison agent for Indian food-delivery and quick-commerce apps. Given an item, it finds the
same product across platforms and ranks them by **true landed cost**: item price + delivery fee +
platform fee + packaging + taxes/surge - coupons - bank offers - membership perks.

> Status: early development. Built step by step; each step adds something measurable.

## Design principles

- Pricing math is deterministic code, never LLM-calculated. LLMs only parse, match and explain.
- Allowed data sources: official MCP/APIs, user-assisted capture (your own screenshots), and clearly
  labeled synthetic fixtures. No scraping that violates platform terms.
- Only metrics we actually measured are reported. Limitations are flagged.
- Credentials live in `.env` (git-ignored). Copy `.env.example` to get started.

## Quick start (Windows PowerShell)

```powershell
.\tasks.ps1 setup     # venv, install deps, pre-commit hooks, creates .env
.\.venv\Scripts\Activate.ps1
.\tasks.ps1 check     # ruff + pytest with the coverage gate
```

Other tasks: `.\tasks.ps1 lint`, `.\tasks.ps1 fmt`, `.\tasks.ps1 test`. A `Makefile` mirrors these.

## How landed cost is calculated (Step 1)

`landed_cost(quote, cart)` is a pure function: the same inputs always give the same result.

- **Money** is integer paise and rates are basis points. No floats. Percentages round half up.
- **Fees** come from the platform quote. A fee with a free-above threshold is waived once the
  items subtotal reaches it (checked before discounts).
- **Eligibility** of an offer: validity window (inclusive), minimum order, bank, first order,
  membership. Every skipped offer is returned with its reason.
- **Discounts** are a percent or flat amount of the items subtotal, capped per offer, and never
  exceed the items subtotal. Fees are never discounted.
- **Stacking:** stackable offers combine; a non-stackable offer applies alone. The valid
  combination with the lowest landed cost wins, and ties go to the stackable group.
- **Perks:** an offer can waive whole fee kinds (for example free delivery for members).

```python
from datetime import date

from bestcart.models import Cart, Fee, FeeKind, Item, Offer, OfferKind, PlatformQuote
from bestcart.money import format_inr
from bestcart.pricing import landed_cost

quote = PlatformQuote(
    platform="Swiggy",
    items=[Item(name="Nerds Gelato 100ml", unit_price_paise=24_900)],
    fees=[
        Fee(kind=FeeKind.DELIVERY, amount_paise=4_900, free_above_paise=29_900),
        Fee(kind=FeeKind.PLATFORM, amount_paise=500),
    ],
    offers=[Offer(code="SAVE50", kind=OfferKind.COUPON, flat_paise=5_000)],
    synthetic=True,  # example data, not a real quote
)
result = landed_cost(quote, Cart(as_of=date(2026, 12, 3)))
print(format_inr(result.total_paise))  # ₹253.00
```

## Repo layout

| Path | Purpose |
|------|---------|
| `src/bestcart/money.py` | Exact money helpers (paise, basis points, INR formatting) |
| `src/bestcart/models.py` | Pydantic models: `Item`, `Fee`, `Offer`, `PlatformQuote`, `Cart` |
| `src/bestcart/pricing.py` | The landed-cost calculator and its breakdown models |
| `tests/` | pytest suite, including seeded randomized invariant tests |
| `data/` | Fixtures (all synthetic data is labeled as such) |
| `docs/` | Design notes and diagrams |
| `evals/` | Evaluation sets and scripts |

## Measured so far

| What | Result |
|------|--------|
| Automated tests | 113 passing (`.\tasks.ps1 test`) |
| Coverage gate | 90% minimum, enforced locally and in CI |
| Randomized invariant checks | 300 seeded baskets, 5 invariants (never negative, never above sticker price, discounts within items, order-independent, adding an offer never raises the price) |

## Known limitations (pricing engine)

- Discounts apply to the items subtotal only. Some real bank offers apply to the whole bill.
- `stackable` is one yes/no flag; there are no exclusion groups and no usage limits ("once per user").
- Taxes are the amounts a platform shows (`FeeKind.TAX`); GST is not computed here.
- Fee waivers are whole-fee only (no partial delivery discounts).
- Membership is matched by platform name (for example `{"swiggy"}`), not by plan.
- A free-above threshold counts as met at the exact amount and ignores discounts. Each platform
  may differ, so fixtures must encode each app's rule as shown.

## Roadmap and progress

- [x] **Step 0** Scaffold: pyproject, ruff, pre-commit, pytest, `.env.example`, GitHub Actions CI
- [x] **Step 1** Domain models + deterministic pricing engine
- [ ] Step 2 Platform adapter interface + synthetic fixtures
- [ ] Step 3 Product matching baseline
- [ ] Step 4 Fine-tuned matcher (PyTorch)
- [ ] Step 5 Offers RAG
- [ ] Step 6 LangGraph orchestration
- [ ] Step 7 Real-data adapters (MCP, screenshot capture)
- [ ] Step 8 Own MCP server
- [ ] Step 9 API + UI
- [ ] Step 10 Observability + eval dashboard
- [ ] Step 11 Ship (Docker, diagram, demo)

## Platform adapters (Step 2)

Every platform sits behind one interface, `PlatformAdapter` (`search`, `get_quote`, `get_offers`), so the pricing engine and the later agent never know where data comes from.

- **Fixture engine:** `FixtureAdapter` loads a JSON file validated by a Pydantic schema. The file must declare `"synthetic": true` and carry a note, or loading fails.
- **Auto-discovery:** `discover_adapters()` scans the `bestcart.adapters` package. Adding a platform costs one JSON file in `data/fixtures/` and one three-line class. Toing was added this way with no other code changes.
- **Contract tests:** `tests/test_adapter_contract.py` runs the same checks against every discovered adapter: search behaviour, quote correctness, error types, and offers consistency. A real adapter in Step 7 must pass the same suite.
- **Platforms (all SYNTHETIC data):** Swiggy, Zomato, Zepto, Instamart, Toing. Brand and product names are real-world names used for realism. Every price, fee, offer and stock status is invented.
- **Hard cases by design:** the same product named differently per platform, size inside or outside the name, look-alike non-matches (Magic Masala vs Classic, 500 ml vs 1 L, 4-pack vs single), different fee rules, expired offers and out-of-stock items.
- **Golden tests:** landed-cost totals for fixed baskets, worked out by hand. One example: a single packet of chips costs Rs 54 on Zepto but Rs 85 on Zomato at the same sticker price, because fees dominate small baskets.

**Measured:** 261 tests passing, 5 platforms discovered and contract-tested.

**Limitations:** fees are one static snapshot per platform and do not scale with basket size. GST is not modelled in the fixtures. None of the data is real platform data.

## Product matching baselines (Step 3)

Deciding that two differently-named listings are the same product.

- **Attribute extractor** (`matching/attributes.py`): brand (11-brand lexicon), size normalised to integer ml or g, and pack count. Missing values are `None`, never guessed.
- **Labeled pairs** (`data/matching/`): hand-written SYNTHETIC ground truth over the five invented catalogs, expanded into 300+ pairs (positives, hard look-alike negatives, sampled easy negatives). The split is **by product family**, so no family appears in both train and test.
- **Matchers:** Jaccard token similarity, the same with attribute rules as a veto, MiniLM-L6 embeddings (CPU), and MiniLM with the rules. Every matcher's threshold is tuned on the train split only; a test checks that flipping the test labels cannot change it.
- **Retrieval:** Chroma index of listing vectors, queried for the same product on other platforms.

Reproduce: `python evals\match_eval.py` and `python evals\embed_eval.py`. Results are saved in `evals/results/`.

### Pair classification (match / no match)

| matcher | split | threshold | precision | recall | F1 |
|---|---|---|---|---|---|
| string_only | train | 0.625 | 0.957 | 0.833 | 0.891 |
| string_only | test | 0.625 | 1.000 | 0.891 | 0.943 |
| string_plus_rules | train | 0.400 | 1.000 | 1.000 | 1.000 |
| string_plus_rules | test | 0.400 | 0.793 | 1.000 | 0.885 |
| minilm | train | 0.765 | 0.800 | 0.889 | 0.842 |
| minilm | test | 0.765 | 0.657 | 1.000 | 0.793 |
| minilm_plus_rules | train | 0.671 | 1.000 | 1.000 | 1.000 |
| minilm_plus_rules | test | 0.671 | 0.807 | 1.000 | 0.893 |

### Top-k retrieval (query = a listing, target = same product on another platform)

| retriever | query split | queries | hit@1 | hit@3 | hit@5 | MRR@5 |
|---|---|---|---|---|---|---|
| token_jaccard | train | 33 | 0.970 | 0.970 | 1.000 | 0.976 |
| token_jaccard | test | 24 | 1.000 | 1.000 | 1.000 | 1.000 |
| minilm_chroma | train | 33 | 0.970 | 1.000 | 1.000 | 0.980 |
| minilm_chroma | test | 24 | 1.000 | 1.000 | 1.000 | 1.000 |

### What this shows

- Pretrained MiniLM, used as is, did not beat the plain string baseline on held-out families. It finds every true match but cannot separate look-alikes such as a single pack from a 4-pack.
- The attribute rules help the embedding matcher and hurt the string matcher. The remaining errors are flavour variants (Lay's Classic vs Magic Masala), which no current matcher can read.
- Retrieval is saturated at this catalog size, so verification, not candidate search, is the bottleneck. Step 4 targets it.

### Limitations

The data is synthetic and was written by the author, the test split has about 130 pairs and a single flavour family drives most errors, so the numbers show the pipeline's behaviour, not real-world accuracy. Train scores of 1.000 for the rule-based matchers reflect that the training families contain only size-based traps.
