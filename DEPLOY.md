# Deploying Vaani

The app runs as one Docker container (frontend + backend + models). The
recommended free host is **Hugging Face Spaces** (Docker SDK, free CPU tier with
16 GB RAM), which is large enough for PyTorch, IndicTrans2 and the Kannada voice.

## Hugging Face Spaces

1. Sign in at https://huggingface.co and open https://huggingface.co/new-space.
2. Name it (for example `vaani`), choose **Docker → Blank**, hardware **CPU basic (free)**.
3. Optional, for IndicTrans2: open https://huggingface.co/ai4bharat/indictrans2-en-indic-dist-200M
   and accept the terms, then in the Space go to **Settings → Variables and secrets**
   and add a secret named `HF_TOKEN` with a *read* token. Without it the app uses
   its verified template translator.
4. In this folder run (replace with your Hugging Face username and Space name):

   ```
   powershell -ExecutionPolicy Bypass -File deploy_space.ps1 -Space <your-hf-username>/vaani
   ```

   When git asks for a password, paste a Hugging Face token with *write* access
   (https://huggingface.co/settings/tokens). The script pushes the last commit,
   with images stored through Git LFS as Hugging Face requires. Add `-DryRun`
   to prepare the snapshot without pushing.
5. **Keep accounts and prescriptions (recommended).** The free Space disk is wiped
   on every restart, so store data in a free hosted PostgreSQL database:
   - Create a free project at https://neon.tech (or Supabase) and copy its
     connection string, e.g. `postgresql://user:password@host/dbname?sslmode=require`.
   - In the Space go to **Settings → Variables and secrets → New secret**, name it
     `CM_DATABASE_URL` and paste the connection string.
   - Restart the Space. Tables are created automatically on first start.
   Without `CM_DATABASE_URL` the app uses a local SQLite file, which is fine on a
   laptop but resets on a free Space.
6. The first build takes about 10–15 minutes. Open the app at
   `https://<your-hf-username>-vaani.hf.space` (the direct URL; sign-in cookies
   are not sent inside the huggingface.co page frame).

## Notes

- **Data:** with `CM_DATABASE_URL` set, accounts, prescription history and study
  answers persist across restarts. Generated audio is re-created on demand.
  Prescriptions are health data: keep the Space private, or use demo data only
  on a public deployment.
- **Speed:** the free CPU is slower than a laptop; the first request after a
  restart also loads the models.
- **Licences:** the Kannada MMS voice is CC-BY-NC 4.0 (non-commercial use only).
- **Other hosts:** any Docker host with at least 4 GB RAM works:
  `docker build -t vaani . && docker run -p 7860:7860 vaani`.

## Render

Measured memory use: about **1.1 GB** peak without IndicTrans2, about **1.8 GB**
with it. Render's Free and Starter plans have 512 MB and will run out of memory,
so use **Standard (2 GB)**, or **Pro (4 GB)** for IndicTrans2.

1. Sign in at https://render.com with GitHub and allow access to the
   `vaani-kannada-medication-assistant` repository.
2. **New → Blueprint**, pick the repository. Render reads `render.yaml`
   (Docker, Standard plan, Singapore region).
3. When asked for `CM_DATABASE_URL`, paste a PostgreSQL connection string:
   - Neon (https://neon.tech): free and does not expire, or
   - Render Postgres: **New → Postgres**, same region, then copy its
     *Internal Database URL*. Render's free database is deleted after 30 days,
     so use a paid one for anything longer.
4. Optional, IndicTrans2: accept the model terms at
   https://huggingface.co/ai4bharat/indictrans2-en-indic-dist-200M, then in the
   service open **Environment → Secret Files**, add a file named `HF_TOKEN`
   containing a Hugging Face *read* token, switch the plan to Pro, and redeploy.
5. The first build takes about 10–15 minutes. The app is then at
   `https://vaani.onrender.com` (or the name Render shows).

Every push to `main` on GitHub redeploys automatically. Render serves HTTPS, so
the secure sign-in cookie works with no extra settings.
