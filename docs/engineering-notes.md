# BestCart: engineering notes and measured results

The detailed notes behind the [README](../README.md): how each step was built and measured.

Price-comparison agent for Indian food-delivery and quick-commerce apps. Given an item, it finds the
same product across platforms and ranks them by **true landed cost**: item price + delivery fee +
platform fee + packaging + taxes/surge - coupons - bank offers - membership perks.

> Status: works end to end on **synthetic** data. Built step by step; each step adds something
> measurable. See [Roadmap and progress](#roadmap-and-progress), [docs/architecture.md](architecture.md)
> and [docs/demo.md](demo.md).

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
| `src/bestcart/adapters`, `matching`, `offers` | Platform adapters, same-product matching, offer text to structured terms |
| `src/bestcart/agent` | The LangGraph pipeline, explanation checks, local tracing |
| `src/bestcart/catalog`, `checkout` | Synthetic grocery catalog; pricing a saved list on every app |
| `src/bestcart/accounts`, `db` | Sign-in and sessions; SQLAlchemy storage for history, users and lists |
| `src/bestcart/api` | FastAPI service (also serves the built web app) |
| `src/bestcart/mcp_server`, `mcp_client`, `realdata` | Own MCP server and the real-data connectors |
| `web/` | React + TypeScript app; API types generated from the OpenAPI file |
| `migrations/` | Alembic migrations |
| `traces/` | Local JSONL traces (not committed) |

## Measured so far

| What | Result |
|------|--------|
| Automated tests | 1026 Python (`.\tasks.ps1 test`) and 82 web (`npm test` in `web/`) |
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
- [x] **Step 2** Platform adapter interface + synthetic fixtures
- [x] **Step 3** Product matching baseline
- [x] **Step 4** Fine-tuned matcher (PyTorch), a negative result reported as such
- [x] **Step 5** Offers from free text (retrieval, extraction, eligibility)
- [x] **Step 6** LangGraph orchestration
- [ ] Step 7 Real-data adapters (MCP, screenshot capture): partly built; screenshot capture is not
- [x] **Step 8** Own MCP server
- [x] **Step 9** API + UI (accounts, catalog, saved list, list check; see below)
- [x] **Step 10** Observability: local JSONL tracing (no hosted service)
- [x] **Step 11** Ship: Docker image, CI, [architecture](architecture.md) and [demo](demo.md)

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

## Fine-tuning and evaluation (Step 4)

Does fine-tuning a sentence-embedding model on this project's own pairs improve product matching? On this data, **no**, and the evaluation shows why.

- **PyTorch training loop** (`matching/train.py`): MiniLM-L6 with mean pooling, trained with AdamW using a contrastive loss or a triplet loss on cosine distance. Hard negatives (look-alikes) are always included and easy negatives are resampled each epoch. A parity test checks that the PyTorch wrapper reproduces the sentence-transformers embeddings.
- **No leakage by construction:** the 11 product families are grouped into 3 folds and a fold is held out whole. For each held-out fold, a matcher is trained on one remaining fold, its match threshold is tuned on the other, and it is tested on the held-out fold, both ways round. Tests enforce that train, calibration and test never share a family. An earlier run that tuned the threshold on the training pairs gave misleadingly low recall for the fine-tuned model, because the model memorises those pairs; that is why calibration uses a separate fold.
- **Tracking:** every run is logged to MLflow (parameters, per-epoch loss, test metrics). View with `mlflow ui --backend-store-uri sqlite:///mlflow.db`.
- **Metrics:** precision, recall and F1 at the calibrated threshold, plus ROC-AUC and average precision, which need no threshold.

Reproduce (needs the `ml` and `track` extras): `python evals\finetune_cv.py` and `python evals\error_analysis.py`. Results are saved in `evals/results/`.

### Results (macro average over the 3 held-out folds)

| matcher | precision | recall | F1 | ROC-AUC | AP |
|---|---|---|---|---|---|
| string_only | 0.966 | 0.871 | 0.914 | 0.995 | 0.977 |
| string_plus_rules | 0.907 | 0.926 | 0.905 | 1.000 | 1.000 |
| minilm | 0.787 | 0.791 | 0.739 | 0.987 | 0.948 |
| minilm_plus_rules | 0.956 | 0.899 | 0.917 | 0.999 | 0.998 |
| finetuned_contrastive | 0.819 | 0.795 | 0.765 | 0.987 | 0.944 |
| finetuned_contrastive_plus_rules | 0.935 | 0.832 | 0.858 | 0.999 | 0.998 |
| finetuned_triplet | 0.808 | 0.789 | 0.754 | 0.982 | 0.929 |
| finetuned_triplet_plus_rules | 0.941 | 0.821 | 0.852 | 0.997 | 0.991 |

`+rules` adds the attribute veto from Step 3 (brand, size, pack count). Thresholds are tuned on a single calibration fold, so these numbers are not comparable with the Step 3 tables; compare rows within this table only.

### What this shows

1. **Fine-tuning did not beat the pretrained model.** Its ROC-AUC and AP are the same or slightly lower, and with the rules it is clearly worse on F1. Training loss falls to near zero within a few epochs, so it memorises the small training set. This is a result on a handful of synthetic products per fold, not proof that fine-tuning cannot help with more data. An earlier single-fold run, trained on two folds, showed an AP gain that did not replicate when training on one fold, so the effect of less training data cannot be separated from noise.
2. **Rules plus a plain string score already rank perfectly.** `string_plus_rules` reaches ROC-AUC and AP of 1.000 on every held-out fold. The diagnostic below shows the best possible F1 on each fold is 1.000; the F1 in the table is lower because a threshold calibrated on other families does not transfer.
3. **What still goes wrong.** Easy non-matches are never confused. The errors are missed matches caused by naming variants of the same product (for example "Wonka Nerds Gelato 100ml" vs "Willy Wonka Nerds Ice Cream Cup", or "Maggi Masala Instant Noodles 70gm" vs "Maggi 2-Minute Masala Noodles"), and false matches on look-alikes such as Lay's Classic vs Magic Masala, which the attribute rules cannot see.
4. **Implication for the agent.** A single global threshold is the weak link, not the embedding model. The agent will pick the best candidate per platform and only needs a cutoff for "not sold here"; a per-query best-candidate-with-margin rule avoids threshold transfer and will be evaluated in the orchestration step. A cheap candidate improvement is to feed the extractor's normalised size and unit into the string score.

### Error analysis

#### Calibrated F1 vs the best F1 any threshold could reach (diagnostic)

| matcher | held-out families | calibrated F1 | best-possible F1 (uses test labels) |
|---|---|---|---|
| string_only | ice-cream+milk | 0.843 | 0.857 |
| string_only | chips+soft-drink+burgers+cookies | 1.000 | 1.000 |
| string_only | noodles+chocolate+rolls+dessert+juice | 0.898 | 0.962 |
| string_plus_rules | ice-cream+milk | 0.928 | 1.000 |
| string_plus_rules | chips+soft-drink+burgers+cookies | 0.838 | 1.000 |
| string_plus_rules | noodles+chocolate+rolls+dessert+juice | 0.949 | 1.000 |
| minilm | ice-cream+milk | 0.719 | 0.828 |
| minilm | chips+soft-drink+burgers+cookies | 0.806 | 0.984 |
| minilm | noodles+chocolate+rolls+dessert+juice | 0.692 | 0.923 |
| minilm_plus_rules | ice-cream+milk | 0.860 | 1.000 |
| minilm_plus_rules | chips+soft-drink+burgers+cookies | 0.890 | 0.984 |
| minilm_plus_rules | noodles+chocolate+rolls+dessert+juice | 1.000 | 1.000 |

#### Errors by kind

Summed over the 3 held-out folds and averaged over the 2 calibrations. Pairs: 100 matches, 157 hard non-matches, 261 easy non-matches.

| matcher | missed matches | false matches on hard negatives | on easy negatives |
|---|---|---|---|
| string_only | 13.5 of 100 | 4.0 of 157 | 0.0 of 261 |
| string_plus_rules | 8.0 of 100 | 12.0 of 157 | 0.0 of 261 |
| minilm | 23.0 of 100 | 31.0 of 157 | 0.0 of 261 |
| minilm_plus_rules | 12.0 of 100 | 5.5 of 157 | 0.0 of 261 |

The best-possible F1 column picks the threshold using the test fold's own labels, so it is a diagnostic, not a result.

### Limitations

The data and the labels are synthetic and written by the author (treating "gelato" and "ice cream" as the same product is a judgement call), there are 19 products in 3 folds, and the fine-tuned models train on a third of the data in this protocol. No hyperparameters were tuned. Treat these results as a demonstration of the evaluation method more than a statement about real-world accuracy.

## Step 5: Offers from free text (retrieval, extraction, eligibility)

Offers arrive as terms-and-conditions text. This step turns text into correct discounts without letting a language model touch the arithmetic:

```text
offer text -> (platform filter, dense retrieval) -> extract_offer -> Offer -> pricing engine -> landed cost
```

Retrieval narrows candidates, a deterministic extractor reads structured terms, and the Step 1 engine decides eligibility and totals.

**All data in this step is SYNTHETIC**: 198 offer documents (`data/offers/corpus.jsonl`, 18 from the fixture platforms plus a seeded generator) and 150 shopper queries (`data/offers/queries.jsonl`, 75 dev / 75 test). Query relevance is not hand-labelled: a document is relevant when `ineligibility_reason()` says that shopper is eligible (about 8 of 198 documents per query on average; tests re-derive the rules independently).

### Retrieval (test split, 75 queries)

| ranker | R@10 | R@20 | MRR | nDCG@10 |
|---|---|---|---|---|
| random (all docs) | 0.040 | 0.086 | 0.113 | 0.037 |
| BM25 (own implementation) | 0.099 | 0.155 | 0.301 | 0.104 |
| dense MiniLM | 0.264 | 0.472 | 0.572 | 0.282 |

Ablation with a platform metadata filter (RRF parameters tuned on dev only):

| pipeline | R@10 | R@20 | MRR | nDCG@10 |
|---|---|---|---|---|
| random + platform (floor) | 0.253 | 0.515 | 0.435 | 0.255 |
| BM25 + platform | 0.206 | 0.492 | 0.440 | 0.199 |
| dense + platform | 0.286 | 0.554 | 0.581 | 0.305 |
| hybrid (RRF), no filter | 0.245 | 0.409 | 0.544 | 0.251 |
| hybrid (RRF) + platform | 0.285 | 0.501 | 0.591 | 0.296 |
| hybrid + platform + cross-encoder rerank | 0.274 | 0.501 | 0.556 | 0.277 |

**Findings (negative results included):** the platform filter does most of the work. Dense retrieval is the only model that clearly beats the within-platform random floor. BM25 fusion did not beat dense alone, even on dev where it was tuned, and the general-purpose cross-encoder made results worse. Gaps of a few hundredths in nDCG are within noise at 75 queries; no confidence intervals were computed. Whether an offer applies depends on dates, minimum order and card held, which text similarity cannot judge, so eligibility is left to the deterministic engine.

### Extraction

A rule-based extractor (`offers/extract.py`) reads code, kind, percent, flat amount, cap, minimum order, validity dates, bank, first-order-only, stackability and fee waivers from four money and four date formats. Field-level accuracy is 1.000 on the corpus and on four stress variants (tight currency spacing, UPPERCASE, doubled spaces, appended distractor sentences). **Caveat:** the same author wrote the generator and the extractor, so this measures robustness to phrasings I thought of, not to real offer text. Known gap: negation and exceptions ("free delivery is not applicable on this offer") are not handled.

### End to end

Extracted offers are placed in a `PlatformQuote` with standard fees and priced by `landed_cost`; totals, fee totals and discount totals equal the ground-truth offers' in all 150 situations (tests). Negative controls (dropping the discount cap, ignoring the minimum order, failing on membership offers) each produce mismatches, so the test can fail.

Reproduce:

```powershell
python -m bestcart.offers.corpus
python -m bestcart.offers.queries
python evals\offers_baselines.py
python evals\offers_ablation.py
python evals\offers_extraction.py
python evals\offers_end_to_end.py
```

Limitations: synthetic corpus and templated queries; one author for data and extractor; no confidence intervals; real offer text (Step 7 screenshots) is the open test.

## Step 6: The agent (LangGraph)

A request in plain language goes through one graph. Code does all the pricing and ranking. The language model only reads the request and phrases the explanation.

```text
parse -> search -> match -> (clarify) -> price -> rank -> explain
```

- **Parse:** the model turns the request into a typed basket (items, quantities, sizes, bank, first order, memberships). A rejected parse is retried up to 3 times with the rejection reason fed back. A model outage is never retried.
- **Search and match:** every platform is searched, then matching anchors on one concrete listing and aligns the others to it, using the Step 3 brand, size and pack vetoes. A platform with no acceptable match is left out, never forced. A margin rule (default 0.05, untuned) also leaves a platform unmatched when two different variants near-tie, for example Amul Vanilla against Amul Chocolate.
- **Clarify:** if an item matches nowhere, the graph pauses with a question and the closest listings as options. The user can answer with a new name or `skip`. The run resumes from a checkpoint with the same thread id. The checkpointer allowlists the project's own state types, so it also works under LangGraph's strict loading.
- **Price and rank:** the Step 1 engine computes each landed cost in integer paise. A platform missing an item or failing in its adapter is reported as not priced, never ranked.
- **Explain:** the model writes from a fact sheet, and a verifier checks every amount against the engine's breakdown. An unfaithful explanation is replaced by a deterministic template, and the replacement is recorded as a warning.
- **Guards:** a router with a step limit (12) and a lookup budget (60) stops runaway runs.
- **Data labels:** every platform result carries a live or synthetic label from its adapter. A mixed ranking carries a data note, and the verifier rejects an explanation that hides the mix.
- **Models:** `BESTCART_PROVIDER` selects `gemini` (free tier) or `anthropic`. Tests use stubs and need no key.

**Measured so far**

- **Whole-run scenarios:** 7 end-to-end scenarios run the real graph with a scripted parser and fake platforms: a happy path, a missing item, a failing platform, clarify-then-answer, clarify-then-skip, a mixed live/synthetic ranking, and the step limit. Every total is checked against the pricing engine computed directly. No model is involved, and the data is synthetic.
- **Parse accuracy:** 40/40 requests parsed exactly (items, bank, first order and memberships all 40/40, 0 call errors) with `gemini-flash-lite-latest`, from `python evals\parse_live.py`; results are in `evals/results/parse_live.json`. Read this as a ceiling result, not a general accuracy: the requests were written by the project author, it is a single run, and 40/40 only rules out a true accuracy below about 91% (95% bound, calculated). A different model or messier real phrasing may score lower.

**Limitations:** the 40 requests were written by the project author. The match threshold (0.5) and margin (0.05) are defaults and have not been tuned against the labelled pairs. All platform data is synthetic unless a real adapter is switched on.

Reproduce:

```powershell
python evals\agent_runs.py
python evals\agent_match_probe.py
python evals\agent_rank_probe.py
python evals\agent_clarify_probe.py "Amul Milk"
python evals\parse_live.py
```

## The product (Steps 9 to 11)

A web app on top of the same engine: sign in, browse synthetic grocery aisles, compare one product
on every app before adding it, keep a list with the app for each item, and check the whole list.

### Run it

```powershell
alembic upgrade head
uvicorn bestcart.api.app:create_app --factory --port 8000
cd web; npm install; npm run dev        # http://localhost:5173
```

`npm run build` makes `web/dist`, which the API serves from the same address. Run
`.\tasks.ps1 check` for lint, the Python tests and the coverage gate, and `npm test` in `web/` for
the web tests. A step-by-step tour is in [docs/demo.md](demo.md).

### HTTP API

| Route | What it does |
|---|---|
| `GET /health`, `GET /platforms` | Liveness; the platforms with their synthetic or live label |
| `POST /compare`, `POST /compare/{thread}/answer` | Typed comparison; answer a clarification question |
| `GET /history`, `GET /history/{id}` | Saved comparisons (the signed-in person's own when accounts are on) |
| `POST /auth/signup`, `/auth/login`, `/auth/logout`, `GET /auth/me`, `PUT /auth/settings`, `POST /auth/delete-account` | Accounts and saved settings |
| `GET /catalog`, `GET /catalog/products/{id}/compare` | Sections and products; one product's price on every app |
| `GET /list`, `POST /list/items`, `PATCH` and `DELETE /list/items/{id}` | The saved list (signed in only) |
| `GET /list/checkout` | The list priced on every app, with the same-platform alert |

Money in every request and response is integer paise. The web types are generated from the API's
OpenAPI file: `python -c "from bestcart.api.contract import write_openapi; write_openapi()"`, then
`npm run types` in `web/`.

### Accounts

Own email and password sign-in, with no third party. Passwords use scrypt; session tokens are
stored hashed; the cookie is HttpOnly and SameSite=Lax; repeated failures lock the account for a
while. Guests can compare prices but nothing is saved for them. If the server has no accounts set
up, the API behaves as it did before accounts existed.

### Catalog, list and the check

The catalog is generated (59 products in 8 sections, priced on the 5 fixture platforms) and the
loader refuses data that is not labelled synthetic. Adding an item merges the quantity if it is
already on the list (up to 20 per item, 50 items). **Check my list** prices the whole list on
every app with `landed_cost`, using the platform's own fee schedule and offers and the person's saved
card, memberships and first-order setting. An app missing any item is shown as not priced. When the
items sit on different apps the page says **Add items from the same platform** and shows each
app's estimate and the best single app.

### Saved settings

For a signed-in person, saved settings fill only what a typed request leaves out: a bank,
memberships, or first-order offers. What the request says wins. A request cannot say "this is not
my first order", so a saved first-order flag can only turn those offers on. The response names the
saved settings it used.

### Storage, Docker and CI

SQLAlchemy 2 with Alembic migrations hold history, users, sessions and lists. The Dockerfile builds
the web app in a Node stage and serves it from the FastAPI container. GitHub Actions runs lint,
the Python tests, the web tests, a Docker build, and a job that re-runs the measured results.

### Measured (product layer)

| What | Result | Command |
|---|---|---|
| Python tests | 1026 passing | `.\tasks.ps1 test` |
| Web tests | 82 passing (9 files) | `npm test` in `web/` |
| Catalog | 59 products, 8 sections, 5 platforms, all synthetic | `GET /catalog` |

### Limitations (product layer)

- Every price, fee and offer is synthetic. No total is a real saving.
- The catalog prices and the typed-request fixtures are separate data sets, so the same product
  can cost different amounts on the two paths.
- A request cannot express "not my first order".
- Sign-in has no email verification or password reset.
- The compare dialog does not trap keyboard focus.
- A guest who reloads the page returns to the sign-in screen.
