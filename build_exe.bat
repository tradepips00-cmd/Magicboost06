@echo off
title Build GameLoop Magic Booster EXE
python -m pip install --upgrade pip
pip install -r requirements.txt
pyinstaller --onefile --noconsole --name GameLoopMagicBooster gameloop_magic_booster.py
echo.
echo Klaar. Je EXE staat in dist\GameLoopMagicBooster.exe
pause
