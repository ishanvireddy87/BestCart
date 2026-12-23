# BestCart | Price Comparison Agent

> An agent that ranks Indian food-delivery and quick-commerce apps by the total you would actually
> pay (items plus delivery, platform and packaging fees, minus coupons, bank offers and membership
> perks) and explains the ranking. Built with Python, LangGraph, FastAPI and React.
> **All prices are synthetic demo data.**

**&#128188; [LinkedIn](https://www.linkedin.com/in/ishanvi-reddy-b39b30417/)** ·
**&#128025; [GitHub](https://github.com/ishanvireddy87)** ·
**&#128214; [Architecture](docs/architecture.md)** ·
**&#127916; [Demo script](docs/demo.md)**

---

## What this is

An end-to-end project that compares the same grocery basket across five apps (Swiggy, Zomato,
Zepto, Instamart and Toing). Features:

1. **True landed cost.** A deterministic engine adds fees and subtracts offers in integer paise.
   No floats, and the language model never does arithmetic.
2. **Plain-language agent.** A LangGraph pipeline (parse, search, match, clarify, price, rank,
   explain). Every amount in the explanation is checked against the engine before it is shown.
3. **Shop and compare.** Sign in, browse eight grocery aisles, compare a product on every app
   before adding it, and keep a list that shows the app for each item.
4. **List check.** "Check my list" prices the whole list on every app with your saved card and
   memberships, and warns **Add items from the same platform** when the items are split.
5. **Measured, not claimed.** Matching, fine-tuning, offer retrieval and request parsing are each
   evaluated with a command you can re-run. Negative results are included.

**About the data:** every platform and catalog price is synthetic and labelled so wherever it
appears. There is no scraping and no login automation.

---
## Stack

| Layer       | Tools                                                                  |
|-------------|------------------------------------------------------------------------|
| Backend     | Python 3.11, FastAPI, Pydantic v2                                      |
| Agent       | LangGraph, LangChain, Gemini (free tier) or Claude                     |
| ML          | PyTorch, sentence-transformers (MiniLM), Chroma, MLflow                |
| Data        | SQLAlchemy 2, Alembic                                                  |
| Integration | An MCP server                                                          |
| Frontend    | React 18, TypeScript, Vite, vitest (API types generated from OpenAPI)  |
| Quality     | pytest, ruff, pre-commit, GitHub Actions                               |
| Deploy      | Docker (one container serves the API and the web app)                  |

---

## Run locally

Requirements: Python 3.11 and Node.js. Commands are for Windows PowerShell.

```powershell
# 1. Clone the repo and set up
git clone https://github.com/ishanvireddy87/BestCart.git
cd BestCart
.\tasks.ps1 setup            # virtual environment, dependencies, hooks, creates .env
.\.venv\Scripts\Activate.ps1

# 2. Create the database and start the API
alembic upgrade head
uvicorn bestcart.api.app:create_app --factory --port 8000

# 3. In a second terminal, start the web app
cd web
npm install
npm run dev
```

Open http://localhost:5173. Aisles, the list and the list check need no API key. Typed-request
comparison needs a model key (see Configuration).

Run the checks:

```powershell
.\tasks.ps1 check            # ruff, Python tests, coverage gate
cd web; npm test             # web tests
```

---
## Measured results

Each result has a command. Details, tables and caveats are in
[docs/engineering-notes.md](docs/engineering-notes.md). All data is synthetic and author-written.

| What | Result | Command |
|------|--------|---------|
| Tests | 1026 Python, 82 web, all passing | `.\tasks.ps1 test` and `npm test` in `web/` |
| Request parsing | 40 of 40 parsed exactly (a ceiling on author-written requests, one run) | `python evals\parse_live.py` |
| Offer retrieval | Dense MiniLM MRR 0.572 vs BM25 0.301 on 75 test queries | `python evals\offers_baselines.py` |
| Offers end to end | Totals equal ground truth in 150 of 150 situations | `python evals\offers_end_to_end.py` |
| Fine-tuning | Did not beat the pretrained model: macro F1 0.858 vs 0.917, both with rules | `python evals\finetune_cv.py` |

---

## Deployment

The Dockerfile builds the web app in a Node stage and serves it from the FastAPI container.
GitHub Actions runs lint, the Python and web tests, a Docker build, and a job that re-runs the
measured results on every push.

```powershell
docker build -t bestcart .
```

---

## Repository structure

---
## Configuration

- **Model:** copy `.env.example` to `.env` and add a key for your provider. `BESTCART_PROVIDER`
  chooses `gemini` (free tier) or `anthropic`. Never commit `.env`.
- **Database:** run `alembic upgrade head` once. Without it the API still compares prices, but
  accounts, history and lists are off.
- **Web build:** `npm run build` in `web/` makes `web/dist`, which the API serves.

---

## Limitations

- Every price, fee and offer is synthetic, so no total is a real saving.
- Test sets are small and written by the author; there are no confidence intervals.
- A request cannot say "this is not my first order", so a saved first-order flag only turns
  those offers on.
- Sign-in has no email verification or password reset.
- Real-data connectors are only partly built; screenshot capture is not.

---

## Author

**Marri Ishanvi Reddy**: B.Tech, Artificial Intelligence & Data Science,
KL University, Hyderabad (Expected 2028)

GitHub: [ishanvireddy87](https://github.com/ishanvireddy87) ·
LinkedIn: [ishanvi-reddy](https://www.linkedin.com/in/ishanvi-reddy-b39b30417/) ·
Email: ishanvireddy87@gmail.com
