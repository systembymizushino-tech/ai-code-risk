@echo off
rem Uploads this project to https://github.com/systembymizushino-tech/ai-code-risk
rem First create an empty public repository named ai-code-risk on GitHub (no README, no licence).
cd /d "%~dp0"
title upload ai-code-risk
where git >nul 2>nul
if errorlevel 1 (
  echo Git is not installed or not on PATH.
  goto failed
)
if not exist .git (
  git init -b main
  if errorlevel 1 goto failed
)
git config user.name >nul || git config user.name "Krishna Prasad Dash"
git config user.email >nul || git config user.email "systembymizushino@gmail.com"
git add -A
if errorlevel 1 goto failed
git diff --cached --quiet
if not errorlevel 1 goto push
set "MSG=Update ai-code-risk"
git rev-parse --verify -q HEAD >nul 2>nul
if errorlevel 1 set "MSG=AI code risk checker: sandbox, risk model, study and web app"
git commit -m "%MSG%" -m "Co-Authored-By: Claude <noreply@anthropic.com>"
if errorlevel 1 goto failed

:push
git remote get-url origin >nul 2>nul
if errorlevel 1 git remote add origin https://github.com/systembymizushino-tech/ai-code-risk.git
git push -u origin main
if errorlevel 1 goto failed
echo.
echo Uploaded: https://github.com/systembymizushino-tech/ai-code-risk
pause
exit /b 0

:failed
echo.
echo The upload did not finish. Send the message above to Claude.
pause
exit /b 1
