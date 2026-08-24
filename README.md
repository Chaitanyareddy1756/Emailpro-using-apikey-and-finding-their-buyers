# Export Buyer Outreach — Portway

Same pipeline as before (Hunter buyer discovery → website enrichment → Hunter
email discovery → validation/dedup → Gemini classification → Gmail outreach →
reporting), now with a full React + Vite frontend on top of the original
Flask backend.

```
export-outreach-app/
├── app.py                 Flask app (original template routes, unchanged)
├── api.py                 NEW — JSON API for the React frontend (/api/*)
├── config.py               unchanged
├── data_store.py           unchanged
├── requirements.txt         + flask-cors added
├── _env.example
└── frontend/               NEW — React + Vite + Tailwind + Three.js UI
    └── src/...
```

## 1. Open in VS Code

Open the `export-outreach-app` folder (this one) as your workspace root.
You'll have two things running side by side: the Flask API on port 5000,
and the Vite dev server on port 5173.

## 2. Backend setup

```bash
cd export-outreach-app
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp _env.example .env
# fill in your real API keys in .env (Gmail, Hunter, Gemini)
python app.py
```
Backend runs at **http://localhost:5000**.

## 3. Frontend setup

Open a second terminal in VS Code (Terminal → Split Terminal):

```bash
cd export-outreach-app/frontend
npm install
cp .env.example .env             # already points to http://localhost:5000/api
npm run dev
```
Frontend runs at **http://localhost:5173** — open this in your browser.

## 4. What to demo / submit

- The landing page at `/` has the 3D globe hero, feature cards, and pipeline steps.
- Click **Open app** to reach the dashboard, which pulls live stats from Flask.
- **Upload** → runs real buyer discovery through your existing pipeline.
- **Classify** → runs Gemini classification on discovered buyers.
- **Send** → launches the Gmail campaign with your attachment.
- **Reports** → shows results and lets you download the CSV.
- **Settings** → edits sender identity, persisted via `data/settings.json`.

## 5. Submitting

Zip the whole `export-outreach-app` folder as-is (VS Code will show it as one
project). If your instructor wants a build instead of source, run
`npm run build` inside `frontend/` first — it outputs to `frontend/dist/`,
which Flask can also serve statically if required (ask before doing this,
since it changes how the two halves are deployed).

## Notes

- `app.py`'s original template routes (`/`, `/upload`, `/classify`, `/send`,
  `/report`, `/settings`) still work exactly as before — the React frontend
  is additive, not a replacement.
- Rotate any API keys that were shared during development before submitting
  or pushing to a public repo.
