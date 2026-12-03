"""Запуск: из папки backend/src выполнить  uvicorn start_app:app --reload
Документация со всеми маршрутами: http://localhost:8000/docs"""
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

from app.auth_routes import auth_router, me_router   # noqa: E402  (после load_dotenv, чтобы .env уже был прочитан)
from app.company_routes import industries_router, router as company_router   # noqa: E402
from app.department_routes import router as department_router   # noqa: E402
from app.deps import get_db   # noqa: E402
from app.security import hash_password   # noqa: E402


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Если в БД ещё нет ни одного пользователя, создаём первого админа из .env."""
    db = get_db()
    email, password = os.getenv('ADMIN_EMAIL'), os.getenv('ADMIN_PASSWORD')
    if db.count_users() == 0 and email and password:
        db.add_user(email, hash_password(password), 'Администратор', role='admin', is_approved=True)
    yield


app = FastAPI(title='CRM BEST', lifespan=lifespan)

# Без этого браузер не пропустит запросы фронтенда (localhost:3000) к API (localhost:8000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv('CORS_ORIGINS', 'http://localhost:3000').split(','),
    allow_methods=['*'],
    allow_headers=['*'],
)

for router in (auth_router, me_router, company_router, industries_router, department_router):
    app.include_router(router)
