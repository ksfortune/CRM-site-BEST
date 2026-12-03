"""Вход, регистрация, свой профиль."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status

from db.errors import EmailTaken

from .deps import ERRORS, CurrentUser, get_current_user, get_db
from .schemas import (CompanyShort, LoginIn, MeUpdate, PasswordChange, RegisterIn, TokenOut, UserOut)
from .security import DUMMY_HASH, create_token, hash_password, verify_password

auth_router = APIRouter(prefix='/api/auth', tags=['auth'])
me_router = APIRouter(prefix='/api/me', tags=['me'])

Me = Annotated[CurrentUser, Depends(get_current_user)]


# ---------------------------------------------------------------- /api/auth

@auth_router.post('/login', response_model=TokenOut, summary='Вход → «Войти»',
                  responses={401: {'description': 'Неверный email или пароль'},
                             403: {'description': 'Аккаунт заблокирован или регистрация не подтверждена'}})
def login(data: LoginIn, db=Depends(get_db)):
    found = db.find_user_by_email(data.email.strip())
    user, password_hash = found if found else (None, DUMMY_HASH)
    # Пароль проверяем всегда, а ошибку даём одну и ту же: так нельзя выяснить, какие email есть в системе
    if not verify_password(data.password, password_hash) or user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, 'Неверный email или пароль')
    if user['is_blocked']:
        raise HTTPException(status.HTTP_403_FORBIDDEN, 'Аккаунт заблокирован')
    if not user['is_approved']:
        raise HTTPException(status.HTTP_403_FORBIDDEN, 'Регистрация не подтверждена администратором')
    return {'token': create_token(user['id']), 'user': user}


@auth_router.post('/register', response_model=UserOut, status_code=status.HTTP_201_CREATED,
                  summary='Регистрация (нужно подтверждение админа)',
                  responses={409: {'description': 'Email уже занят'}, 422: {'description': 'Данные не прошли проверку'}})
def register(data: RegisterIn, db=Depends(get_db)):
    try:
        return db.add_user(data.email, hash_password(data.password), data.full_name, data.best_email,
                           data.phone, role='user', is_approved=False)
    except EmailTaken:
        raise HTTPException(status.HTTP_409_CONFLICT, 'Пользователь с таким email уже существует')


@auth_router.post('/logout', status_code=status.HTTP_204_NO_CONTENT, summary='Шапка → «Выйти»',
                  responses=ERRORS)
def logout(_: Me):
    # Токен не хранится на сервере, поэтому «выйти» значит удалить его на фронте.
    # Эндпоинт нужен, чтобы запрос был единым и позже можно было добавить чёрный список токенов.
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- /api/me

@me_router.get('', response_model=UserOut, summary='Шапка → имя пользователя, профиль', responses=ERRORS)
def get_me(me: Me, db=Depends(get_db)):
    return db.get_user(me.id)


@me_router.patch('', response_model=UserOut, summary='Профиль → соцсети',
                 responses={**ERRORS, 422: {'description': 'Данные не прошли проверку'}})
def update_me(data: MeUpdate, me: Me, db=Depends(get_db)):
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    return db.update_user(me.id, changes)


@me_router.post('/password', status_code=status.HTTP_204_NO_CONTENT, summary='Профиль → «Смена пароля»',
                responses={**ERRORS, 400: {'description': 'Старый пароль указан неверно'}})
def change_password(data: PasswordChange, me: Me, db=Depends(get_db)):
    if not verify_password(data.old_password, db.get_password_hash(me.id) or ''):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Старый пароль указан неверно')
    db.set_password_hash(me.id, hash_password(data.new_password))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@me_router.get('/companies', response_model=list[CompanyShort],
               summary='Профиль → «Компании, над которыми я работаю»', responses=ERRORS)
def my_companies(me: Me, db=Depends(get_db)):
    return db.get_user_companies(me.id)
