@echo off
setlocal
pushd "%~dp0"
if errorlevel 1 exit /b 1

set "PYTHON1=C:\Progra~1\ArcGIS\Pro\bin\Python\envs\arcgispro-py3\python.exe"
set "PYTHON2=C:\Users\%USERNAME%\AppData\Local\Programs\ArcGIS\Pro\bin\Python\envs\arcgispro-py3\python.exe"

if exist "%PYTHON1%" (
    set "PROPY=%PYTHON1%"
) else if exist "%PYTHON2%" (
    set "PROPY=%PYTHON2%"
) else (
    echo ArcGIS Pro Python not found.
    popd
    exit /b 1
)

"%PROPY%" -m unittest discover -s test -v
set "TEST_RESULT=%ERRORLEVEL%"
popd
exit /b %TEST_RESULT%
