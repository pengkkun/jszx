@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
echo 请先关闭标题软件。将使用 E 盘西柚词库，缺少有效缓存时会查询英国裤子 4 页，可能消耗额度。
if exist ".venv\Scripts\python.exe" goto venv
py -3 -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
if not errorlevel 1 goto launcher
python -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
if not errorlevel 1 goto system
echo 请先安装 Python 3.11 或更高版本，推荐 3.12。
set "result=1"
goto done
:venv
".venv\Scripts\python.exe" -X utf8 -m app.sync_uk
goto finish
:launcher
py -3 -X utf8 -m app.sync_uk
goto finish
:system
python -X utf8 -m app.sync_uk
:finish
set "result=%errorlevel%"
:done
popd
pause
exit /b %result%
