@echo off
rem Il comando "calam" da terminale (PowerShell, cmd, Claude Code, Codex...): l'installer mette questa cartella nel PATH.
rem Usa l'ambiente che Calam.exe prepara al primo avvio, con ffmpeg nel PATH come per la finestra.
setlocal
set "CALAM_PROGRAMMA=%~dp0.."
if not exist "%CALAM_PROGRAMMA%\ambiente\calam-pronto.txt" (
  echo Calam non e' ancora pronto: aprilo una volta dal menu Start, poi riprova. 1>&2
  echo Calam is not ready yet: open it once from the Start menu, then try again. 1>&2
  exit /b 1
)
set "PATH=%CALAM_PROGRAMMA%\ffmpeg;%PATH%"
set "PYTHONUTF8=1"
"%CALAM_PROGRAMMA%\ambiente\Scripts\calam.exe" %*
exit /b %ERRORLEVEL%
