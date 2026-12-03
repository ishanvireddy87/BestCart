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
.\tasks.ps1 check     # ruff + pytest
```

Other tasks: `.\tasks.ps1 lint`, `.\tasks.ps1 fmt`, `.\tasks.ps1 test`. A `Makefile` mirrors these.

## Repo layout

| Path | Purpose |
|------|---------|
| `src/bestcart/` | Library code |
| `tests/` | pytest suite |
| `data/` | Fixtures (all synthetic data is labeled as such) |
| `docs/` | Design notes and diagrams |
| `evals/` | Evaluation sets and scripts |

## Roadmap and progress

- [x] **Step 0** Scaffold: pyproject, ruff, pre-commit, pytest, `.env.example`, GitHub Actions CI
- [ ] Step 1 Domain models + pricing engine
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
