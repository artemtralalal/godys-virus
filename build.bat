@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo === Установка зависимостей ===
python -m pip install --upgrade pip
python -m pip install pillow pygame pyinstaller

echo.
echo === Сборка EXE ===
pyinstaller --noconfirm --clean --onefile --windowed --name "FakeVirus" fake_virus.py

echo.
echo === Готово ===
echo Файл: dist\FakeVirus.exe
pause
