set BASEPATH=X:\xxx
set DBENV=xxx
set DBNAME=xxxxx
set NOTIFY=xxxx@xxx.xxx.xxx
set NOTIFYFROM=xxxx@xxx.xxx.xxx
set SMTPFROM=xxxx.xxxx
set MYSCHEMA=xxxx
set QASCHEMA=xxxx
set QAVERSION=XXXX.xxxxxx
set SDEFILE=%BASEPATH%\connections\oracle19c\%DBENV%\CSCL-%DBNAME%\%MYSCHEMA%.sde
set TARGETLOGDIR=%BASEPATH%\geodatabase-scripts\logs\cscl_qa
set TOILER=%BASEPATH%\geodatabase-toiler\
set CSCL=%BASEPATH%\geodatabase-cscl\
set PYTHONPATH=%TOILER%\src\py;%BUILDINGS%
set PYTHON1=C:\Progra~1\ArcGIS\Pro\bin\Python\envs\arcgispro-py3\python.exe
set PYTHON2=C:\Users\%USERNAME%\AppData\Local\Programs\ArcGIS\Pro\bin\Python\envs\arcgispro-py3\python.exe
if exist "%PYTHON1%" (
    set PROPY=%PYTHON1%
) else if exist "%PYTHON2%" (
    set PROPY=%PYTHON2%
) 
set BATLOG=%TARGETLOGDIR%\cscl_qa.log
echo starting QA of %QASCHEMA% version %QAVERSION% using %MYSCHEMA% on %date% at %time% > "%BATLOG%"
"%PROPY%" "%CSCL%run_qa.py" "%QASCHEMA%" "%QAVERSION%"
if errorlevel 1 exit /b 1
"%PROPY%" "%CSCL%notify.py" "QA of %QASCHEMA% version %QAVERSION%" "%NOTIFY%" "qa-%QASCHEMA%-%QAVERSION%-" >> "%BATLOG%" 2>&1
if errorlevel 1 (
    echo Notification failed. >> "%BATLOG%"
    exit /b 1
)
echo completed QA of %QASCHEMA% version %QAVERSION% using %MYSCHEMA% on %date% at %time% >> "%BATLOG%"
