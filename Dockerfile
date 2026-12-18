# Vaani: one container serving the React workspace and the FastAPI backend.
# Built for Hugging Face Spaces (Docker SDK, port 7860), and runs anywhere Docker runs.

# ---- 1. Build the frontend -------------------------------------------------
FROM node:20-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- 2. Backend with models ------------------------------------------------
FROM python:3.12-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 user
WORKDIR /app

COPY backend/requirements.txt backend/requirements-voice.txt backend/
RUN pip install --no-cache-dir "torch>=2.6,<3" --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r backend/requirements.txt -r backend/requirements-voice.txt \
      sacremoses sentencepiece huggingface_hub

COPY backend/ backend/
COPY data/ data/
COPY --from=web /web/dist frontend/dist

# Kannada MMS voice (public model, checksum-verified download).
RUN python backend/tools/install_voice.py

# IndicTrans2 is gated on Hugging Face. When the Space has an HF_TOKEN secret
# (from an account that accepted the model terms) it is baked into the image;
# without it the app uses its verified template translator instead.
RUN --mount=type=secret,id=HF_TOKEN,mode=0444,required=false \
    if [ -f /run/secrets/HF_TOKEN ]; then \
      HF_TOKEN="$(cat /run/secrets/HF_TOKEN)" python -c "from huggingface_hub import snapshot_download; snapshot_download('ai4bharat/indictrans2-en-indic-dist-200M', local_dir='/app/models/indictrans2', allow_patterns=['*.json','*.py','model.SRC','model.TGT','model.safetensors'])"; \
    else echo 'No HF_TOKEN secret: IndicTrans2 skipped, template translator will be used.'; fi

RUN mkdir -p /app/backend/runtime && chown -R user:user /app
USER user

ENV HOME=/home/user \
    PYTHONUNBUFFERED=1 \
    CM_NO_LOCAL_ENV=1 \
    CM_SECURE_COOKIE=1 \
    CM_TTS_VOICE=mms \
    INDICTRANS2_MODEL_DIR=/app/models/indictrans2 \
    HF_HUB_OFFLINE=1

WORKDIR /app/backend
EXPOSE 7860
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
