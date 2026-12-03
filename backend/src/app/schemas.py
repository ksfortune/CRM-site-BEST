"""Все схемы запросов и ответов. В Python пишем snake_case, во фронт уходит camelCase."""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, str_strip_whitespace=True)


# Те же типы, что в frontend/src/constants/socials.ts
SocialType = Literal['tg', 'vk', 'fb', 'phone', 'email', 'web', 'other']
Role = Literal['admin', 'user']
Status = Literal['warm', 'hot']
Industry = Annotated[str, Field(min_length=1, max_length=255)]


# ------------------------------------------------------------------ компании

class SocialChannel(CamelModel):
    type: SocialType
    value: str = ''


class ContactIn(CamelModel):
    id: str | None = None          # у нового представителя id нет, его выдаёт сервер
    name: str = Field(min_length=1)  # ФИО одним полем
    phone: str = ''
    channels: list[SocialChannel] = []


class ContactOut(CamelModel):
    id: str
    name: str
    phone: str = ''
    channels: list[SocialChannel] = []


class CompanyIn(CamelModel):
    name: str = Field(min_length=1, max_length=200)
    industries: list[Industry] = Field(min_length=1)
    status: Status = 'warm'
    contacts: list[ContactIn] = []


class CompanyUpdate(CamelModel):
    """«Изменить данные»: название, сферы, статус. Пришло — меняем, не пришло — не трогаем."""
    name: str | None = Field(default=None, min_length=1, max_length=200)
    industries: list[Industry] | None = Field(default=None, min_length=1)
    status: Status | None = None


class ContactsReplace(CamelModel):
    """Список представителей целиком: что в списке — сохраняется, чего нет — удаляется."""
    contacts: list[ContactIn]


class CompanyOut(CamelModel):
    id: str
    name: str
    industries: list[str]
    status: Status
    contacts: list[ContactOut] = []
    occupied_by: str | None = None
    occupied_by_name: str | None = None
    created_by: str | None = None
    updated_by: str | None = None
    created_at: datetime
    updated_at: datetime


class CompanyShort(CamelModel):
    """Для «Отдел → Показать компании»: только то, что нужно для кнопки-ссылки."""
    id: str
    name: str
    industries: list[str]
    status: Status
    occupied_by: str | None = None
    occupied_by_name: str | None = None


class CommentIn(CamelModel):
    text: str = Field(min_length=1, max_length=2000)


class CommentOut(CamelModel):
    id: str
    company_id: str
    user_id: str | None = None
    user_name: str
    text: str
    created_at: datetime


class IndustryIn(CamelModel):
    name: str = Field(min_length=1, max_length=255)


# ------------------------------------------------------------------ пользователи

class UserSocial(CamelModel):
    type: SocialType
    url: str | None = None
    value: str | None = None


class UserOut(CamelModel):
    """Что видит фронт. Пароля и его хеша тут нет и быть не должно."""
    id: str
    email: str
    full_name: str
    best_email: str
    phone: str = ''
    role: Role
    is_approved: bool
    is_blocked: bool
    socials: list[UserSocial] = []
    created_at: datetime


class UserCreate(CamelModel):
    """«Отдел → Добавить пользователя». Роль всегда user."""
    email: EmailStr
    password: str = Field(min_length=4)
    full_name: str = Field(min_length=1)
    best_email: str = ''
    phone: str = ''
    socials: list[UserSocial] = []


class UserUpdate(CamelModel):
    """«Отдел → Редактировать». Все поля необязательные."""
    email: EmailStr | None = None
    full_name: str | None = Field(default=None, min_length=1)
    best_email: str | None = None
    phone: str | None = None
    socials: list[UserSocial] | None = None


class MeUpdate(CamelModel):
    """Профиль: пользователь меняет только свои соцсети (телефон и ФИО правит админ через «Отдел»)."""
    best_email: str | None = None
    socials: list[UserSocial] | None = None


class PasswordChange(CamelModel):
    old_password: str
    new_password: str = Field(min_length=4)


class LoginIn(CamelModel):
    email: str
    password: str


class RegisterIn(CamelModel):
    email: EmailStr
    password: str = Field(min_length=4)
    full_name: str = Field(min_length=1)
    best_email: str = ''
    phone: str = ''


class TokenOut(CamelModel):
    token: str
    user: UserOut


# ------------------------------------------------------------------ журнал

class ActivityChange(CamelModel):
    field: str
    old_value: str
    new_value: str


class ActivityLogOut(CamelModel):
    id: str
    action: Literal['create', 'update', 'delete']
    company_id: str
    company_name: str
    user_id: str | None = None
    user_name: str
    changes: list[ActivityChange] = []
    created_at: datetime
