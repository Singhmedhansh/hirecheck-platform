# Deployment guide
**Frontend (Vercel)**: project `hirecheck-platform`, root directory `frontend`, env `API_URL=https://hirecheck-api.onrender.com`. Deploy: `cd frontend && vercel deploy --prod`.
**Backend (Render)**: web service `hirecheck-api`, auto-deploys from `master`. Start runs `alembic upgrade head` then uvicorn (see `render.yaml`). Required env: `SECRET_KEY`/encryption key, `FRONTEND_ORIGIN`, `RUN_WORKER_IN_PROCESS=true`, `DATABASE_URL` (use Postgres for durability; free-tier disk is ephemeral). Optional provider keys: `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `TAVILY_API_KEY`, `BRAVE_API_KEY`, Google OAuth client for Gmail. Set secrets in the Render dashboard, never in git.
**Migrations** are forward-only additions (0003 adds four columns with defaults) and never reset data. Old rows keep their legacy verdict strings; the UI maps them.
**Local**: `cd backend && python -m venv .venv && pip install -r requirements.txt && alembic upgrade head && uvicorn app.main:app`; `cd frontend && npm i && npm run dev`.
Supabase is not used.
