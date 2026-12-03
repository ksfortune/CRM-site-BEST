from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Boolean, Column, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import declarative_base

# Базовый класс для моделей
Base = declarative_base()

ROLE_ADMIN = 'admin'
ROLE_USER = 'user'
USER_ROLES = (ROLE_USER, ROLE_ADMIN)
COMPANY_STATUSES = ('warm', 'hot')


def new_id():
    return str(uuid4())


def now():
    return datetime.now(timezone.utc)


def user_role_type():
    return Enum(*USER_ROLES, name='user_role')


def company_status_type():
    return Enum(*COMPANY_STATUSES, name='company_status')


class Users(Base):
    __tablename__ = 'users'

    id = Column(String(255), primary_key=True)
    email = Column(String(255), unique=True, nullable=False)
    password_hash = Column(Text, nullable=False)
    # ФИО одним полем (так решили вместе с фронтендом вместо first_name + last_name)
    full_name = Column(String(255), nullable=False)
    best_email = Column(String(255), nullable=False)
    phone = Column(String(255), nullable=False)
    role = Column(user_role_type(), nullable=False)
    is_approved = Column(Boolean, nullable=False)
    is_blocked = Column(Boolean, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)

    def __init__(self, email, password_hash, full_name='', best_email='', phone='',
                 role=ROLE_USER, is_approved=True, is_blocked=False):
        self.id = new_id()
        self.email = email
        self.password_hash = password_hash
        self.full_name = full_name
        self.best_email = best_email or email
        self.phone = phone
        self.role = role
        self.is_approved = is_approved
        self.is_blocked = is_blocked
        self.created_at = now()


class UserSocial(Base):
    __tablename__ = 'user_socials'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(255), ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    type = Column(String(50), nullable=False)
    url = Column(Text)
    value = Column(Text)
    position = Column(Integer, nullable=False)

    def __init__(self, user_id, type, url=None, value=None, position=0):
        self.user_id = user_id
        self.type = type
        self.url = url
        self.value = value
        self.position = position


class Field(Base):
    """Сфера деятельности (справочник)."""
    __tablename__ = 'fields'

    field_id = Column(Integer, primary_key=True, autoincrement=True)
    field_name = Column(String(255), unique=True, nullable=False)

    def __init__(self, field_name):
        self.field_name = field_name


class Company(Base):
    __tablename__ = 'companies'

    id = Column(String(255), primary_key=True)
    name = Column(String(255), nullable=False)
    status = Column(company_status_type(), nullable=False)
    occupied_by = Column(String(255), ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    created_by = Column(String(255), ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    updated_by = Column(String(255), ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    def __init__(self, name, created_by, status='warm'):
        self.id = new_id()
        self.name = name
        self.status = status
        self.created_by = created_by
        self.updated_by = created_by
        self.created_at = now()
        self.updated_at = self.created_at


class CompanyField(Base):
    """Связь компания <-> сфера деятельности (порядок хранится в position)."""
    __tablename__ = 'company_fields'

    company_id = Column(String(255), ForeignKey('companies.id', ondelete='CASCADE'), primary_key=True)
    field_id = Column(Integer, ForeignKey('fields.field_id', ondelete='CASCADE'), primary_key=True)
    position = Column(Integer, nullable=False)

    def __init__(self, company_id, field_id, position=0):
        self.company_id = company_id
        self.field_id = field_id
        self.position = position


class Contact(Base):
    __tablename__ = 'contacts'

    id = Column(String(255), primary_key=True)
    company_id = Column(String(255), ForeignKey('companies.id', ondelete='CASCADE'), nullable=False)
    name = Column(String(255), nullable=False)
    nickname = Column(String(255), nullable=True)   # на фронте поля больше нет, можно удалить
    phone = Column(String(255), nullable=True)
    position = Column(Integer, nullable=False)

    def __init__(self, company_id, name, phone='', nickname='', position=0):
        self.id = new_id()
        self.company_id = company_id
        self.name = name
        self.phone = phone
        self.nickname = nickname
        self.position = position


class ContactChannel(Base):
    __tablename__ = 'contact_channels'

    id = Column(Integer, primary_key=True, autoincrement=True)
    contact_id = Column(String(255), ForeignKey('contacts.id', ondelete='CASCADE'), nullable=False)
    type = Column(String(50), nullable=False)
    value = Column(Text)
    position = Column(Integer, nullable=False)

    def __init__(self, contact_id, type, value='', position=0):
        self.contact_id = contact_id
        self.type = type
        self.value = value
        self.position = position


class ActivityHistory(Base):
    """Кто и когда занял (has_taken=True) или освободил (False) компанию."""
    __tablename__ = 'activity_history'

    record_id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(String(255), ForeignKey('companies.id', ondelete='CASCADE'), nullable=False)
    user_id = Column(String(255), ForeignKey('users.id', ondelete='SET NULL'))
    record_time = Column(DateTime(timezone=True), nullable=False)
    has_taken = Column(Boolean, nullable=False)

    def __init__(self, company_id, user_id, has_taken):
        self.company_id = company_id
        self.user_id = user_id
        self.has_taken = has_taken
        self.record_time = now()


class ActivityLog(Base):
    """Журнал в «Отделе»: кто, что и когда изменил в компании (старое и новое значение).
    Без внешнего ключа на компанию: записи о удалённых компаниях должны остаться."""
    __tablename__ = 'activity_log'

    id = Column(String(255), primary_key=True)
    action = Column(String(20), nullable=False)          # create | update | delete
    company_id = Column(String(255), nullable=False)
    company_name = Column(String(255), nullable=False)
    user_id = Column(String(255), nullable=True)
    user_name = Column(String(255), nullable=False)
    changes = Column(Text, nullable=False)               # JSON: [{"field","old_value","new_value"}]
    created_at = Column(DateTime(timezone=True), nullable=False)

    def __init__(self, action, company_id, company_name, user_id, user_name, changes):
        self.id = new_id()
        self.action = action
        self.company_id = company_id
        self.company_name = company_name
        self.user_id = user_id
        self.user_name = user_name
        self.changes = changes
        self.created_at = now()


class CompanyComment(Base):
    __tablename__ = 'companies_comments'

    id = Column(String(255), primary_key=True)
    company_id = Column(String(255), ForeignKey('companies.id', ondelete='CASCADE'), nullable=False)
    user_id = Column(String(255), ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    text = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)

    def __init__(self, company_id, user_id, text):
        self.id = new_id()
        self.company_id = company_id
        self.user_id = user_id
        self.text = text
        self.created_at = now()
