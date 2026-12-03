import sys
from pathlib import Path

# чтобы работали импорты "app.…" и "db.…", как при запуске uvicorn из backend/src
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
