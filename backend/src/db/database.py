import sqlalchemy
from sqlalchemy.orm import Session
from sqlalchemy import create_engine, MetaData, Table, Column, String, Date, DateTime, Integer, Boolean, Text, ForeignKey
import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
from .models import (Users, UserSocial, Field, Company, CompanyField, Contact, ContactChannel,ActivityHistory, CompanyComment, ROLE_ADMIN, ROLE_USER, COMPANY_STATUSES,now, user_role_type, company_status_type)

class Database:
    def __init__(self, db_name, user, password):
        # Создаём временное подключение к postgres
        connection = psycopg2.connect(user=user, password=password)
        connection.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)  # без автокоммита нельзя создавать БД, т.к. открыта одна транзакция

        # Создаём БД, если ещё не создана
        cursor = connection.cursor()
        try:
            cursor.execute('create database ' + db_name)
        except psycopg2.errors.DuplicateDatabase:  # база данных уже создана
            pass
        finally:  # гарантированно закрываем временное подключение
            cursor.close()
            connection.close()

        # Создаём движок и подключение
        # дефолтные параметры: echo=False, pool_size=5, max_overflow=10, encoding='UTF-8'
        connection_link = "postgresql+psycopg2://" + user + ":" + password + "@localhost/" + db_name
        engine = create_engine(connection_link)
        metadata = MetaData()

        # Создаём таблицы здесь
        self.users_table = Table('users', metadata,
                                 Column('id', String(255), primary_key=True),
                                 Column('email', String(255), unique=True, nullable=False),
                                 Column('password_hash', Text, nullable=False),
                                 Column('first_name', String(255), nullable=False),
                                 Column('last_name', String(255), nullable=False),
                                 Column('best_email', String(255), nullable=False),
                                 Column('phone', String(255), nullable=False),
                                 Column('role', user_role_type(), nullable=False),
                                 Column('is_approved', Boolean, nullable=False),
                                 Column('is_blocked', Boolean, nullable=False),
                                 Column('created_at', DateTime(timezone=True), nullable=False))

        self.user_socials_table = Table('user_socials', metadata,
                                        Column('id', Integer, primary_key=True, autoincrement=True),
                                        Column('user_id', String(255), ForeignKey('users.id', ondelete='CASCADE'),
                                               nullable=False),
                                        Column('type', String(50), nullable=False),
                                        Column('url', Text),
                                        Column('value', Text),
                                        Column('position', Integer, nullable=False))

        self.fields_table = Table('fields', metadata,
                                  Column('field_id', Integer, primary_key=True, autoincrement=True),
                                  Column('field_name', String(255), unique=True, nullable=False))

        self.companies_table = Table('companies', metadata,
                                     Column('id', String(255), primary_key=True),
                                     Column('name', String(255), nullable=False),
                                     Column('status', company_status_type(), nullable=False),
                                     Column('occupied_by', String(255), ForeignKey('users.id', ondelete='SET NULL')),
                                     Column('created_by', String(255), ForeignKey('users.id', ondelete='SET NULL')),
                                     Column('updated_by', String(255), ForeignKey('users.id', ondelete='SET NULL')),
                                     Column('created_at', DateTime(timezone=True), nullable=False),
                                     Column('updated_at', DateTime(timezone=True), nullable=False),
                                     Column('deleted_at', DateTime(timezone=True)))

        self.company_fields_table = Table('company_fields', metadata,
                                          Column('company_id', String(255),
                                                 ForeignKey('companies.id', ondelete='CASCADE'), primary_key=True),
                                          Column('field_id', Integer, ForeignKey('fields.field_id', ondelete='CASCADE'),
                                                 primary_key=True),
                                          Column('position', Integer, nullable=False))

        self.contacts_table = Table('contacts', metadata,
                                    Column('id', String(255), primary_key=True),
                                    Column('company_id', String(255), ForeignKey('companies.id', ondelete='CASCADE'),
                                           nullable=False),
                                    Column('name', String(255), nullable=False),
                                    Column('nickname', String(255)),
                                    Column('phone', String(255)),
                                    Column('position', Integer, nullable=False))

        self.contact_channels_table = Table('contact_channels', metadata,
                                            Column('id', Integer, primary_key=True, autoincrement=True),
                                            Column('contact_id', String(255),
                                                   ForeignKey('contacts.id', ondelete='CASCADE'), nullable=False),
                                            Column('type', String(50), nullable=False),
                                            Column('value', Text),
                                            Column('position', Integer, nullable=False))

        self.activity_history_table = Table('activity_history', metadata,
                                            Column('record_id', Integer, primary_key=True, autoincrement=True),
                                            Column('company_id', String(255),
                                                   ForeignKey('companies.id', ondelete='CASCADE'), nullable=False),
                                            Column('user_id', String(255), ForeignKey('users.id', ondelete='SET NULL')),
                                            Column('record_time', DateTime(timezone=True), nullable=False),
                                            Column('has_taken', Boolean, nullable=False))

        # Создаём таблицу комментариев к компаниям
        self.companies_comments_table = Table('companies_comments', metadata,
                                              Column('id', String(255), primary_key=True),
                                              Column('company_id', String(255),
                                                     ForeignKey('companies.id', ondelete='CASCADE'), nullable=False),
                                              Column('user_id', String(255),
                                                     ForeignKey('users.id', ondelete='SET NULL')),
                                              Column('text', Text, nullable=False),
                                              Column('created_at', DateTime(timezone=True), nullable=False))

        metadata.create_all(engine)
        self.engine = engine


    # Дальше добавляем всякие методы уже для БД
    def add_contact_to_company(self):
        pass

    def get_companies(self):
        with Session(self.engine) as session:
            return (session.query(Company).filter(Company.deleted_at.is_(None))
                    .order_by(Company.created_at, Company.name).all())

    def get_users(self):
        with Session(self.engine) as session:
            return session.query(Users).order_by(Users.created_at).all()

    def get_user_companies(self, user_id):
        with Session(self.engine) as session:
            return (session.query(Company)
                    .filter(Company.occupied_by == user_id, Company.deleted_at.is_(None))
                    .order_by(Company.name).all())

    def get_contacts(self, company_id):
        with Session(self.engine) as session:
            return (session.query(Contact).filter(Contact.company_id == company_id)
                    .order_by(Contact.position).all())