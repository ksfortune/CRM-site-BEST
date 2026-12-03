"""Пароли и токены. Пароль хранится только как хеш (PBKDF2), токен — JWT."""
import hashlib
import hmac
import os
import secrets
import time

import jwt

ITERATIONS = 200_000
TOKEN_TTL_SECONDS = int(os.getenv('TOKEN_TTL_SECONDS', 12 * 3600))
# В .env должен лежать постоянный SECRET_KEY. Без него ключ случайный: после перезапуска
# сервера все войдут заново (для разработки это нормально).
SECRET_KEY = os.getenv('SECRET_KEY') or secrets.token_hex(32)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, ITERATIONS)
    return f'pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}'


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt, digest = stored.split('$')
        actual = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(actual.hex(), digest)
    except (ValueError, TypeError):
        return False


# Хеш для «пустой» проверки: вход с несуществующим email занимает столько же времени, что и с настоящим
DUMMY_HASH = hash_password(secrets.token_hex(8))


def create_token(user_id: str) -> str:
    now = int(time.time())
    return jwt.encode({'sub': user_id, 'iat': now, 'exp': now + TOKEN_TTL_SECONDS}, SECRET_KEY, algorithm='HS256')


def read_token(token: str) -> str | None:
    """id пользователя из токена или None, если токен подделан или просрочен."""
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=['HS256'])['sub']
    except (jwt.PyJWTError, KeyError):
        return None
