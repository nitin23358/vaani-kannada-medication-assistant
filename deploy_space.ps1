# Push the committed project to a Hugging Face Space.
# Usage:  powershell -ExecutionPolicy Bypass -File deploy_space.ps1 -Space <hf-username>/<space-name> [-DryRun]
# Hugging Face only accepts binary files through Git LFS, so this pushes a fresh
# snapshot (LFS for images) instead of the GitHub history. Files are taken from the
# last commit on main; local.env, models and runtime data are never included.
param(
    [Parameter(Mandatory = $true)][string]$Space,
    [switch]$DryRun
)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$work = Join-Path $env:TEMP "vaani-space-snapshot"
if (Test-Path $work) { Remove-Item -Recurse -Force $work }

git clone --quiet --depth 1 --branch main "$root" "$work"
if ($LASTEXITCODE -ne 0) { throw "Could not copy the committed project." }
Push-Location $work
try {
    Remove-Item -Recurse -Force .git
    # Not needed inside the container (see .dockerignore).
    Get-ChildItem -File -Filter *.zip | Remove-Item -Force
    Get-ChildItem -File -Filter *.pdf | Remove-Item -Force
    git init --quiet -b main
    git lfs install --local | Out-Null
    git lfs track "*.webp" "*.png" "*.jpg" "*.jpeg" "*.gif" "*.ico" "*.wav" "*.mp3" "*.pdf" "*.zip" | Out-Null
    git add -A
    git commit --quiet -m "Deploy Vaani to Hugging Face Spaces"
    $lfs = git lfs ls-files
    Write-Host "Snapshot ready in $work"
    Write-Host "Files stored with LFS:"; $lfs | ForEach-Object { Write-Host "  $_" }
    if ($DryRun) { Write-Host "Dry run: nothing pushed."; return }
    Write-Host "Pushing to https://huggingface.co/spaces/$Space (sign in with a Hugging Face WRITE token as the password)..."
    git push --force "https://huggingface.co/spaces/$Space" main
    if ($LASTEXITCODE -ne 0) { throw "Push failed. Check the Space name and that your token has write access." }
    $url = "https://" + ($Space -replace "/", "-").ToLower().Replace("_", "-") + ".hf.space"
    Write-Host "`nPushed. The build takes about 10-15 minutes. Then open: $url"
}
finally { Pop-Location }
