# MediTrack — Mfumo wa Stoo ya Dawa / Medicine Inventory (Web)

Bilingual **Kiswahili / English** · TZS · `Africa/Dar_es_Salaam` · FEFO · RBAC · Audit logs

```
meditrack/
├── backend/            FastAPI + SQLAlchemy (PostgreSQL in prod, SQLite locally)
│   ├── app/main.py     API: auth, stock, GRN, FEFO sales, returns, void, recalls, reports
│   ├── app/models.py   DB schema
│   ├── app/seed.py     Default users + demo medicines
│   ├── tests_smoke.py  End-to-end smoke test
│   ├── requirements.txt
│   └── render.yaml     Render blueprint
└── frontend/           React + TypeScript + Tailwind (Vite)
    └── src/App.tsx     All screens, role-based navigation
    └── src/i18n.tsx    SW/EN dictionary (fallback to EN)
```

## Run locally

Backend:
```bash
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
python tests_smoke.py                                  # optional
```

Frontend:
```bash
cd frontend
cp .env.example .env
npm install
npm run dev                                            # http://localhost:5173
```

Default demo logins (CHANGE THEM IN PRODUCTION via env vars before first run):

| Role | Username | Password |
|---|---|---|
| Admin | admin | admin123 |
| Pharmacist | pharmacist | pharm123 |
| Storekeeper | stock | stock123 |
| Dispenser | dispenser | disp123 |

## Environment variables

| Variable | Where | Example |
|---|---|---|
| `DATABASE_URL` | backend | `postgresql://user:pass@host/db` (Neon / Supabase) |
| `JWT_SECRET` | backend | long random string (`openssl rand -hex 32`) |
| `CORS_ORIGINS` | backend | `https://your-app.vercel.app` |
| `ADMIN_PASSWORD`, `PHARMACIST_PASSWORD`, `STOCK_PASSWORD`, `DISPENSER_PASSWORD` | backend (first run) | set real passwords |
| `DEMO_DATA` | backend | `0` in production |
| `VITE_API_URL` | frontend build | `https://meditrack-api.onrender.com` |

## Deploy (free tier)

1. Push to GitHub.
2. **Neon/Supabase:** create a PostgreSQL DB, copy the connection string to `DATABASE_URL`.
3. **Render:** New → Blueprint → select the repo (it reads `backend/render.yaml`), set the env vars, deploy.
4. **Vercel / Cloudflare Pages:** import repo, root directory `frontend`, build `npm run build`, output `dist`, env `VITE_API_URL` = Render URL.
5. Set `CORS_ORIGINS` on Render to the frontend URL and redeploy.
6. Test: login → GRN → POS (FEFO) → recall → reports Daily/Monthly/Yearly.

Note: Render free tier sleeps when idle (first request can take ~30s). Keep daily DB backups for real pharmacies.

## Business rules enforced

- FEFO: stock is taken from the earliest `expiry_date` first; `EXPIRED`, `QUARANTINED` and `RECALLED` batches are never sold.
- Expired batches are auto-locked and their remaining stock is written off (`EXPIRED_WRITEOFF`) and counted as expired loss.
- `POST /api/v1/sales` requires an `Idempotency-Key` header: a retry returns the same receipt and never deducts stock twice.
- Prescription and controlled medicines require a prescriber name.
- Returns can go to `SALEABLE` (only if the batch is still active and unexpired) or `QUARANTINE`; over-returns are blocked.
- Recall immediately blocks a batch and returns the receipts/customers who received it.
- Every create/update/void/override is written to `audit_logs`.
