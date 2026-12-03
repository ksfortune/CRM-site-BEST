"""Общие зависимости: подключение к БД, текущий пользователь, проверка роли."""
import os
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from .security import read_token

_bearer = HTTPBearer(auto_error=False)
_db = None

ERRORS = {
    401: {'description': 'Пользователь не вошёл или сессия недействительна'},
    403: {'description': 'Недостаточно прав'},
}


def get_db():
    """Одно подключение к БД на всё приложение. Параметры берём из .env."""
    global _db
    if _db is None:
        from db.database import Database   # импорт здесь, чтобы тесты схем не требовали PostgreSQL
        _db = Database(db_name=os.getenv('DB_NAME', 'crm'), user=os.environ['DB_USER'],
                       password=os.environ['DB_PASSWORD'], host=os.getenv('DB_HOST', 'localhost'),
                       port=int(os.getenv('DB_PORT', 5432)))
    return _db


class CurrentUser(BaseModel):
    id: str
    full_name: str
    role: str


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db=Depends(get_db),
) -> CurrentUser:
    """401 — нет токена, он подделан или просрочен, пользователя больше нет.
    403 — пользователь есть, но заблокирован или регистрация не подтверждена."""
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, 'Требуется вход',
                                 headers={'WWW-Authenticate': 'Bearer'})
    if credentials is None:
        raise unauthorized
    user_id = read_token(credentials.credentials)
    user = db.get_user(user_id) if user_id else None
    if user is None:
        raise unauthorized
    if user['is_blocked']:
        raise HTTPException(status.HTTP_403_FORBIDDEN, 'Аккаунт заблокирован')
    if not user['is_approved']:
        raise HTTPException(status.HTTP_403_FORBIDDEN, 'Регистрация не подтверждена администратором')
    return CurrentUser(id=user['id'], full_name=user['full_name'], role=user['role'])


def require_admin(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
    if user.role != 'admin':
        raise HTTPException(status.HTTP_403_FORBIDDEN, 'Только для администратора')
    return user
