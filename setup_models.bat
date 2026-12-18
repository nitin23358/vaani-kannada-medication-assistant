@echo off
rem Downloads IndicTrans2 (200M distilled, ~1.1 GB) to D:\CM-models and writes local.env.
rem First, signed in to huggingface.co, click "Agree and access" at:
rem   https://huggingface.co/ai4bharat/indictrans2-en-indic-dist-200M
rem Optional Parler voice later:  setup_models.bat --only parler
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
if "%~1"=="" (
  "%~dp0.venv\Scripts\python.exe" "%~dp0backend\tools\setup_models.py" --root D:\CM-models --only indictrans2
) else (
  "%~dp0.venv\Scripts\python.exe" "%~dp0backend\tools\setup_models.py" --root D:\CM-models %*
)
pause
