# FINtelligent — AI-Powered Personal & Family Financial Management Platform

FINtelligent is a full-stack fintech web application designed for Indian individuals and households (currency in INR `₹`, Indian number formatting `1,00,000`, April–March Indian financial year, and local bill/EMI conventions).

---

## 1. Core Modules

1. **Smart Salary Planner:** Monthly salary allocation across 6 buckets (*Essential Expenses*, *Household Expenses*, *Savings*, *Investments & Financial Goals*, *Emergency Fund*, *Personal Expenses*) with live 100% validation, rupee breakdown, Chart.js doughnut chart, suggested 50/30/20-style starting point, financial goals tracking, and planned-vs-actual spending mapped from Budget categories.
2. **Family Budget Manager:** Manual income & expense entries, 9 default household categories + user-defined categories, monthly category budgets, 80% warning / 100%+ overspending alerts, Chart.js comparison & share charts, search/filter/sort history, and confirmation dialogs before deletion.
3. **Smart Bill & EMI Reminder:** Utility bills, recurring bills (monthly, quarterly, yearly, custom), and loan EMI tracking with automatic `Overdue` computation from due dates, 3-day/7-day urgent badges, monthly calendar view, mark-as-paid recurrence advancement, optional linked expense creation (avoiding double counting), and in-app notification bell.
4. **Government Benefits Finder:** Rule-based eligibility assessment (`Potentially Eligible`, `Not Eligible` with failing criterion, `Insufficient Information` with missing fields) against verified `.gov.in` central welfare schemes with document checklists, `source_url`, and `last_verified` dates.
5. **Financial Fraud Guardian (Existing ML Integration):** Integrates the user's pre-trained `ml/fraud_model.pkl` + `ml/fraud_guardian.py` behind `backend/app/services/fraud_service.py`, clearly separating **(a) Model Classification & Probability** from **(b) Rule-Based Red Flags**, with pattern highlighting, cybercrime reporting guidance (`cybercrime.gov.in` / `1930`), opt-in message storage (hash-only by default), and explicit dataset limitation notices.

---

## 2. Repository Structure

```text
Fintelligent/
├── backend/
│   ├── app/
│   │   ├── blueprints/      # auth, dashboard, salary, budget, obligations, schemes, fraud
│   │   ├── models/          # SQLAlchemy ORM models (DECIMAL(12,2), user isolation)
│   │   ├── services/        # Single-source-of-truth calculations, schemes engine, fraud adapter, seeder
│   │   ├── utils/           # Argon2 hashing, CSRF, Indian FY/date helpers, response envelopes
│   │   ├── __init__.py      # Flask app factory, security headers, error handlers, static page routes
│   │   ├── config.py        # Dev / Testing / Production configs
│   │   └── extensions.py    # SQLAlchemy, Flask-Migrate, Flask-Limiter, Flask-CORS
│   ├── tests/               # pytest suite (auth, IDOR, CRUD, edge cases, ML parity, security)
│   └── run.py               # Entry point (dev & WSGI)
├── frontend/                # Responsive HTML5, CSS3 design tokens, vanilla ES6 modules + Chart.js
├── ml/                      # Supplied fraud_model.pkl, fraud_guardian.py, requirements.txt
├── database/
│   ├── schema.sql           # Normalised MySQL 8.x InnoDB utf8mb4 schema
│   └── seeds/               # categories.sql & verified schemes.json
├── docs/
│   ├── model_inspection.md  # ML model inspection report (Section 9 Step 1)
│   └── openapi.yaml         # OpenAPI 3.0 specification for /api/v1
├── .env.example
├── .gitignore
└── requirements.txt         # Pinned dependencies (including scikit-learn==1.6.1, joblib==1.6.0)
```

---

## 3. Database & ER Overview (MySQL 8.x, InnoDB, utf8mb4)

All monetary columns use `DECIMAL(12,2)`. User-owned tables enforce `user_id` foreign keys with `ON DELETE CASCADE` for strict tenant isolation and account deletion cleanup.

- `users`: authentication credentials (Argon2id hash), preferences (`INR`, `en-IN`), default `state`, brute-force lockout counters.
- `expense_categories`: 9 default categories (`user_id IS NULL`) + user-defined categories mapped to Salary Planner buckets.
- `income_records` & `expense_records`: manually entered income/expenses (`source_payment_id` links optional bill/EMI payments to prevent double counting).
- `budget_allocations`: unique `(user_id, category_id, budget_year, budget_month)`.
- `salary_plans` & `salary_plan_items`: monthly salary header and 6 bucket rows (`percentage` + `allocated_amount`).
- `financial_goals`: savings/investment/emergency targets feeding into the Salary Planner & Dashboard.
- `bills`, `emi_records`, `payment_history`: obligations, recurrence metadata, and payment logs (`linked_expense_id`).
- `government_schemes`, `scheme_criteria`, `scheme_documents`: verified schemes, machine-evaluable rules, required document checklists.
- `eligibility_assessments` & `eligibility_assessment_results`: saved user eligibility runs.
- `fraud_analysis_history`: SHA-256 hash, optional opt-in message text, model label, probability, risk level, red flags.
- `audit_log`: security event log (register, login success/failure, lockout, password/profile changes, account deletion).

---

## 4. Setup Instructions (From Scratch)

### Prerequisites
- Python `3.11+`
- MySQL `8.x` (Server running locally or accessible over TCP)

### Step 1: Virtual Environment & Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Step 2: Place ML Model Artefacts
Ensure the following files are placed inside `ml/` (outside the web root):
- `ml/fraud_model.pkl`
- `ml/fraud_guardian.py`
- `ml/requirements.txt`

### Step 3: Environment Variables
Copy `.env.example` to `.env` and fill in strong values:
```powershell
Copy-Item .env.example .env
```
Key variables:
- `SECRET_KEY`: 64-char random hex string (required in production)
- `DATABASE_URL`: `mysql+pymysql://<user>:<password>@127.0.0.1:3306/fintelligent?charset=utf8mb4`
- `FLASK_ENV`: `development` or `production`
- `SESSION_COOKIE_SECURE`: `0` for local HTTP dev, `1` for HTTPS production
- `CORS_ORIGINS`: comma-separated allowed origins
- `FRAUD_MODEL_PATH` / `FRAUD_GUARDIAN_MODULE`: paths to `ml/fraud_model.pkl` and `ml/fraud_guardian.py`

### Step 4: MySQL Schema & Seeding
Create the database and tables using `database/schema.sql`, then seed default categories and verified government schemes:
```powershell
mysql -u root -p < database/schema.sql
mysql -u root -p fintelligent < database/seeds/categories.sql
$env:FLASK_APP = "backend/run.py"
.\.venv\Scripts\python.exe -m flask seed
```
*(Alternatively, `flask seed` idempotently seeds both default categories and `database/seeds/schemes.json` once tables exist.)*

### Step 5: Run the Application
**Development:**
```powershell
.\.venv\Scripts\python.exe backend\run.py
```
Then open `http://127.0.0.1:5000` in your browser.

**Production (Windows via Waitress):**
```powershell
.\.venv\Scripts\waitress-serve.exe --host=127.0.0.1 --port=8000 backend.run:app
```
**Production (Linux via Gunicorn):**
```bash
gunicorn --chdir backend -w 1 --threads 4 --timeout 120 -b 0.0.0.0:8000 run:app
```

### Step 6: Deploying to Render (Single Web Service + Managed PostgreSQL)
A ready-to-use Blueprint is provided in `render.yaml` along with `.python-version` (`3.11.9`).

1. Push the repository (including `ml/fraud_model.pkl` and `ml/fraud_guardian.py`) to GitHub/GitLab. Never commit `.env` or `instance/`.
2. **Option 1 — Blueprint Deploy (Recommended):**
   - In Render Dashboard, click **New + -> Blueprint**, select your repository, and Render will automatically provision `fintelligent-db` (PostgreSQL) and the `fintelligent` Web Service from `render.yaml`.
3. **Option 2 — Manual Web Service + PostgreSQL:**
   - Create a **PostgreSQL** database on Render and copy its **Internal Database URL**.
   - Create a **Web Service** connected to your repository:
     - **Runtime:** Python 3 (`.python-version` pins `3.11.9`)
     - **Build Command:** `pip install --upgrade pip && pip install -r requirements.txt`
     - **Start Command:** `FLASK_APP=backend/run.py flask init-db && gunicorn --chdir backend run:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120`
     - **Health Check Path:** `/api/v1/health`
   - Set Environment Variables in Render:
     - `FLASK_ENV=production`
     - `FLASK_DEBUG=0`
     - `SECRET_KEY=<64-char random hex>`
     - `DATABASE_URL=<Internal PostgreSQL URL>`
     - `SESSION_COOKIE_SECURE=1`
     - `SESSION_COOKIE_SAMESITE=Lax`
     - `RATELIMIT_STORAGE_URI=memory://`
     - `FRAUD_MODEL_PATH=ml/fraud_model.pkl`
     - `FRAUD_GUARDIAN_MODULE=ml/fraud_guardian.py`
     - `FRAUD_MODEL_VERSION=sms-spam-logreg-v1`
     - *(Optional)* `CORS_ORIGINS=https://<your-app>.onrender.com` (Render's `RENDER_EXTERNAL_URL` is also auto-allowed).
4. **Persistence Note:** Render's free PostgreSQL tier expires after 30 days unless upgraded to a paid plan (`starter` or higher); avoid SQLite on Render because Web Service disks are ephemeral.

**Production Deployment Considerations:**
- Terminate TLS (HTTPS) at a reverse proxy (Nginx / Caddy / Cloudflare) and set `SESSION_COOKIE_SECURE=1` and `FLASK_ENV=production` (`FLASK_DEBUG=0`).
- Use Redis (`RATELIMIT_STORAGE_URI=redis://127.0.0.1:6379`) when running multiple worker processes.
- Schedule regular `mysqldump --single-transaction fintelligent` backups.

---

## 5. REST API Summary (`/api/v1`)

All endpoints return `{"success": true|false, "data": ..., "error": {"code", "message", "fields"} | null}`. See [docs/openapi.yaml](docs/openapi.yaml) for the complete specification.

- **Auth:** `GET /auth/csrf`, `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `PUT /auth/profile`, `PUT /auth/password`, `DELETE /auth/account`
- **Dashboard:** `GET /dashboard/summary`, `GET /dashboard/trends`
- **Salary Planner & Goals:** `GET /salary/recommended`, `GET /salary/plans`, `GET/PUT /salary/plans/{year}/{month}`, `DELETE /salary/plans/{id}`, `GET /salary/planned-vs-actual`, `GET/POST /salary/goals`, `PUT/DELETE /salary/goals/{id}`
- **Family Budget:** `GET/POST /budget/categories`, `DELETE /budget/categories/{id}`, `GET/POST /budget/income`, `PUT/DELETE /budget/income/{id}`, `GET/POST /budget/expenses`, `PUT/DELETE /budget/expenses/{id}`, `GET/PUT /budget/allocations`, `DELETE /budget/allocations/{id}`
- **Bills & EMIs:** `GET /obligations/overview`, `GET/POST /obligations/bills`, `PUT/DELETE /obligations/bills/{id}`, `POST /obligations/bills/{id}/pay`, `GET/POST /obligations/emis`, `PUT/DELETE /obligations/emis/{id}`, `POST /obligations/emis/{id}/pay`, `GET /obligations/calendar`, `GET /obligations/history`
- **Benefits Finder:** `GET /schemes`, `GET /schemes/{id}`, `POST /schemes/assess`, `GET /schemes/assessments`, `GET /schemes/assessments/{id}`
- **Fraud Guardian:** `GET /fraud/model-info`, `POST /fraud/analyze`, `GET /fraud/history`, `DELETE /fraud/history/{id}`

---

## 6. Testing & Manual QA Checklist

Run automated backend & ML parity tests:
```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -v
```

### Manual UI & Responsive QA Checklist
- [ ] Landing page (`/`) renders clearly at `375px`, `768px`, and `1280px` with working Sign Up / Log In links.
- [ ] Registration enforces password strength and shows inline validation errors.
- [ ] Dashboard totals update immediately after adding/editing/deleting income, expenses, bills, or EMIs.
- [ ] Salary Planner live-updates INR bucket amounts and prevents saving unless total equals `100.00%`.
- [ ] Budget Manager displays `warning` at 80% and `alert` at 100%+ category spend.
- [ ] Bills & EMI Reminder marks overdue items automatically, advances recurring due dates on payment, and updates the notification bell count.
- [ ] Benefits Finder shows `Potentially Eligible`, `Not Eligible`, and `Insufficient Information` with `source_url` and `last_verified` dates.
- [ ] Fraud Guardian displays separate `(A) Model Output` and `(B) Rule-Based Red Flags`, highlights matched keywords, and stores only SHA-256 hash unless opt-in is checked.

---

## 7. Security Notes & Known Limitations

- **No Banking Credentials:** FINtelligent never requests or stores bank account numbers, card numbers, CVVs, PINs, OTPs, or netbanking passwords.
- **In-App Reminders Only:** Bill & EMI reminders operate inside the web app (dashboard banners, obligations panel, notification bell). No SMS, email, or push notifications are implemented.
- **ML Model Limitation:** As documented in [docs/model_inspection.md](docs/model_inspection.md), `fraud_model.pkl` is a TF-IDF + Logistic Regression classifier trained on the SMS Spam Collection dataset. Legitimate Indian bank alerts can trigger false positives and Indian-specific scams without spam phrasing can be missed. No accuracy/precision/recall metrics are fabricated.
- **Scheme Data Verification Process:** Seeded schemes in `database/seeds/schemes.json` were verified against official `.gov.in` portals on `2026-12-18`. Scheme rules, income caps, and interest rates change periodically and must be re-verified against official portals before updates.

---

## 8. Assumptions and Decisions

1. **Same-Origin Static Serving:** Flask serves `frontend/` directly on the same origin as `/api/v1/*`, allowing `HttpOnly; SameSite=Lax` session cookies with `X-CSRF-Token` validation without exposing tokens in `localStorage`.
2. **MySQL 8 + SQLite Test Harness:** Production/development runtime targets MySQL 8 (`InnoDB`, `utf8mb4`, `DECIMAL(12,2)` via `schema.sql`), while the `pytest` suite runs against an isolated in-memory SQLite database with `PRAGMA foreign_keys=ON` so tests execute fast and deterministically without requiring external DB credentials in CI.
3. **Bucket-to-Category Mapping:** Default categories map cleanly to the 6 Salary Planner buckets (`essential_expenses`, `household_expenses`, `personal_expenses`, etc.) in `backend/app/services/finance_service.py` for planned-vs-actual comparisons.

---

## 9. Future Enhancements Roadmap (Out of Current Scope)

- Real email / SMS / WhatsApp / push reminder integrations
- Bank statement PDF/CSV upload and parsing
- Multilingual Indian UI (Hindi and regional languages)
- Dark mode theme toggle
- PDF / Excel monthly report exports
- RBI Account Aggregator (AA) integration
- Multi-user shared family household workspaces
- Admin portal for managing and re-verifying welfare schemes
- Retraining the Fraud Guardian ML model on an Indian financial scam corpus
