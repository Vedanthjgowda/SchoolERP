@echo off
cd /d "%~dp0"
set DJANGO_DEBUG=1
echo Open http://localhost:8000/ (press Ctrl+C to stop)
python manage.py runserver
pause
