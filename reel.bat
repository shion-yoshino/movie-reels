@echo off
chcp 65001 > nul
cd /d "%~dp0"
if "%~1"=="" (
  echo 使い方:
  echo   reel.bat check                        環境チェック
  echo   reel.bat preview --title "映画名"      1本だけ試作
  echo   reel.bat build --mode weekday         キューからリール生成
  echo   reel.bat build --mode saturday
  echo   reel.bat publish --video-url URL      生成済みを投稿
  echo.
  pause
  exit /b 0
)
python -m src.main %*
echo.
pause
