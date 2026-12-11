@echo off
setlocal
pushd "%~dp0"
if errorlevel 1 exit /b 1

python -m unittest discover -s test -v
set "TEST_RESULT=%ERRORLEVEL%"
popd
exit /b %TEST_RESULT%
