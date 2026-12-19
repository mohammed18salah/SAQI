@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "SAQI_BROWSER_ARG=--open-browser"
if defined SAQI_NO_BROWSER set "SAQI_BROWSER_ARG="
where py.exe >nul 2>nul
if errorlevel 1 (
  python -m saqi standalone --port 0 %SAQI_BROWSER_ARG% %*
) else (
  py -3 -m saqi standalone --port 0 %SAQI_BROWSER_ARG% %*
)
set "SAQI_STATUS=%errorlevel%"
popd
if not "%SAQI_STATUS%"=="0" if not defined SAQI_NO_BROWSER pause
exit /b %SAQI_STATUS%
