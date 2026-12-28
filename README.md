# Dermatology Clinic Website — Multi-doctor starter

This is a working FastAPI starter with:
- Public clinic homepage and published doctor profiles
- Appointment request form with doctor selection
- One administrator login
- Admin-only doctor management: add, edit, publish/unpublish, activate/deactivate
- Per-doctor weekly availability and consultation fee
- Admin settings for clinic name, contact details, address, timings and intro
- SQLite for local testing; persistent disk configuration for Render

## Run locally
1. Install Python 3.11+
2. `python -m venv .venv`
3. Activate the environment
4. `pip install -r requirements.txt`
5. Set environment variables from `.env.example` (or use defaults for local testing)
6. `uvicorn app.main:app --reload`
7. Open http://127.0.0.1:8000

Default local login: `admin` / `ChangeMe123!`
Change these immediately before deployment.

## Deploy
Push this folder to a GitHub repository and create a Render Web Service using the included `render.yaml`.
Set `ADMIN_USERNAME`, `ADMIN_PASSWORD`, and a strong `SESSION_SECRET` in Render.
The included disk keeps SQLite data between deploys on Render.

## Important before real patient use
This is a starter, not a certified production medical-record system. Before public launch:
- Use PostgreSQL for a growing clinic and configure automated backups.
- Add HTTPS (Render provides it), strong unique admin credentials, CSRF protection, rate limiting, audit logs and secure password hashing.
- Add privacy notice, consent, retention and cancellation policies.
- Do not collect detailed medical histories or sensitive documents in this basic booking form.
- Appointment requests are **not confirmed** until clinic staff confirm them.
- Razorpay is not enabled in this version. Payment must be added with server-side order creation, signature verification and webhook verification; never expose secret keys in browser code.
