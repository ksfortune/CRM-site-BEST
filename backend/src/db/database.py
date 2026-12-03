import psycopg2
from psycopg2 import sql
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

from .api_methods import ApiMethods
from .models import Base


class Database(ApiMethods):
    """Подключение к PostgreSQL. Все методы, которые нужны API, лежат в ApiMethods (api_methods.py)."""

    def __init__(self, db_name, user, password, host='localhost', port=5432):
        # Временное подключение к служебной БД postgres, чтобы создать нашу, если её ещё нет
        connection = psycopg2.connect(user=user, password=password, host=host, port=port, dbname='postgres')
        connection.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)  # CREATE DATABASE нельзя внутри транзакции
        cursor = connection.cursor()
        try:
            cursor.execute(sql.SQL('create database {}').format(sql.Identifier(db_name)))
        except psycopg2.errors.DuplicateDatabase:
            pass
        finally:
            cursor.close()
            connection.close()

        # URL.create сам экранирует спецсимволы в пароле
        url = URL.create('postgresql+psycopg2', username=user, password=password,
                         host=host, port=port, database=db_name)
        self.engine = create_engine(url, pool_pre_ping=True)

        # Таблицы создаются по моделям из models.py
        Base.metadata.create_all(self.engine)
