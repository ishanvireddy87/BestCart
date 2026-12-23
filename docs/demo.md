# Demo script (about five minutes)

All prices are **synthetic**. The page says so wherever prices appear.

## Start it

From the repository root, with the virtual environment active:

```powershell
alembic upgrade head
uvicorn bestcart.api.app:create_app --factory --port 8000
```

In a second terminal:

```powershell
cd web
npm install
npm run dev
```

Open http://localhost:5173/.

## Walk through

1. **First page.** The sign-in page opens first, with a sample bill. "Continue as guest" skips it.
2. **Create an account**, then open **Settings** and save a bank, a membership and the first-order
   setting. These are used whenever something is priced for you.
3. **Select page.** Two big choices and the eight grocery sections.
4. **Aisles.** Open Chips. Press **Compare and add** on a product: it shows the price on every
   app, the cheapest, the gap, and any app that does not have it today.
5. **Add** the same product on one app, and a different product on another. The cart badge counts up.
6. **Your list** shows the app for each item. Press **Check my list**:
   - the alert reads **Add items from the same platform**;
   - each app is priced with your saved settings, shown as a bill with its fees and offers;
   - apps missing an item are listed as not priced, with the reason.
7. **Change app** on one item so both are on one app. The check refreshes by itself and the alert goes.
8. **Compare** a typed request, for example `one Cadbury Dairy Milk Silk 60 g`. The warnings area
   names the saved settings that were used.
9. Sign in as a guest in a private window to see that guests can compare, but cannot save a list.

## Reproduce the numbers

```powershell
.\tasks.ps1 check                  # lint, Python tests and the coverage gate
cd web; npm test                   # web tests
python evals\agent_runs.py         # whole-run agent scenarios
```

The other measured results (matching, fine-tuning, offers, parse accuracy) have their commands in
the README next to each table.
