"""Методы БД для API. Подмешиваются в класс Database (database.py).

Все методы возвращают обычные словари со snake_case-ключами, а не ORM-объекты:
сессия закрывается внутри метода, и «живые» объекты после этого трогать нельзя.
Pydantic-схемы в app/schemas.py сами превратят ключи в camelCase для фронта.
"""
import json

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .errors import EmailTaken
from .models import (ActivityHistory, ActivityLog, Company, CompanyComment, CompanyField, Contact,
                     ContactChannel, Field, UserSocial, Users, now)

DELETED_USER_NAME = 'Удалённый пользователь'


class ApiMethods:
    engine = None  # задаётся в Database.__init__

    # ------------------------------------------------------------------ пользователи

    @staticmethod
    def _build_users(session, rows):
        ids = [u.id for u in rows]
        socials = {i: [] for i in ids}
        if ids:
            query = (select(UserSocial).where(UserSocial.user_id.in_(ids))
                     .order_by(UserSocial.user_id, UserSocial.position))
            for s in session.scalars(query):
                socials[s.user_id].append({'type': s.type, 'url': s.url, 'value': s.value})
        return [{
            'id': u.id,
            'email': u.email,
            'full_name': u.full_name,
            'best_email': u.best_email,
            'phone': u.phone,
            'role': u.role,
            'is_approved': u.is_approved,
            'is_blocked': u.is_blocked,
            'socials': socials[u.id],
            'created_at': u.created_at,
        } for u in rows]

    @staticmethod
    def _replace_socials(session, user_id, socials):
        for old in session.scalars(select(UserSocial).where(UserSocial.user_id == user_id)):
            session.delete(old)
        session.flush()
        for position, s in enumerate(socials):
            session.add(UserSocial(user_id, s['type'], s.get('url'), s.get('value'), position))

    def get_users(self):
        with Session(self.engine) as session:
            rows = session.scalars(select(Users).order_by(Users.created_at)).all()
            return self._build_users(session, rows)

    def get_user(self, user_id):
        with Session(self.engine) as session:
            row = session.get(Users, user_id)
            return self._build_users(session, [row])[0] if row else None

    def find_user_by_email(self, email):
        """Вернёт (пользователь, password_hash) или None. Хеш нужен только для входа."""
        with Session(self.engine) as session:
            row = session.scalars(select(Users).where(Users.email == email.lower())).first()
            if row is None:
                return None
            return self._build_users(session, [row])[0], row.password_hash

    def add_user(self, email, password_hash, full_name, best_email='', phone='', role='user',
                 is_approved=True, socials=()):
        with Session(self.engine) as session:
            email = email.lower()
            if session.scalars(select(Users).where(Users.email == email)).first():
                raise EmailTaken()
            user = Users(email, password_hash, full_name, best_email, phone, role, is_approved)
            session.add(user)
            try:
                session.flush()
                self._replace_socials(session, user.id, list(socials))
                session.commit()
            except IntegrityError:
                session.rollback()
                raise EmailTaken()
            return self._build_users(session, [user])[0]

    def update_user(self, user_id, changes):
        """changes: любые из email, full_name, best_email, phone, socials. None, если пользователя нет."""
        with Session(self.engine) as session:
            user = session.get(Users, user_id)
            if user is None:
                return None
            if 'email' in changes:
                email = changes['email'].lower()
                other = session.scalars(select(Users).where(Users.email == email)).first()
                if other and other.id != user_id:
                    raise EmailTaken()
                user.email = email
            for key in ('full_name', 'best_email', 'phone'):
                if key in changes:
                    setattr(user, key, changes[key])
            if 'socials' in changes:
                self._replace_socials(session, user_id, changes['socials'])
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                raise EmailTaken()
            return self._build_users(session, [user])[0]

    def set_user_blocked(self, user_id, blocked):
        return self._set_user_flag(user_id, 'is_blocked', blocked)

    def set_user_approved(self, user_id, approved):
        return self._set_user_flag(user_id, 'is_approved', approved)

    def set_user_role(self, user_id, role):
        return self._set_user_flag(user_id, 'role', role)

    def _set_user_flag(self, user_id, column, value):
        with Session(self.engine) as session:
            user = session.get(Users, user_id)
            if user is None:
                return None
            setattr(user, column, value)
            session.commit()
            return self._build_users(session, [user])[0]

    def set_password_hash(self, user_id, password_hash):
        with Session(self.engine) as session:
            user = session.get(Users, user_id)
            if user is None:
                return False
            user.password_hash = password_hash
            session.commit()
            return True

    def get_password_hash(self, user_id):
        with Session(self.engine) as session:
            user = session.get(Users, user_id)
            return user.password_hash if user else None

    def transfer_admin(self, from_id, to_id):
        """Одной транзакцией: старый админ становится user, новый — admin."""
        with Session(self.engine) as session:
            old, new = session.get(Users, from_id), session.get(Users, to_id)
            if old is None or new is None:
                return None
            old.role, new.role = 'user', 'admin'
            session.commit()
            return self._build_users(session, [new])[0]

    def count_users(self):
        with Session(self.engine) as session:
            return len(session.scalars(select(Users.id)).all())

    def delete_user(self, user_id):
        with Session(self.engine) as session:
            user = session.get(Users, user_id)
            if user is None:
                return False
            # занятые им компании освобождаются (так же было на фронте)
            session.execute(update(Company).where(Company.occupied_by == user_id).values(occupied_by=None))
            session.delete(user)
            session.commit()
            return True

    # ------------------------------------------------------------------ компании

    @staticmethod
    def _build_companies(session, rows):
        ids = [c.id for c in rows]
        industries = {i: [] for i in ids}
        contacts = {i: [] for i in ids}
        if ids:
            query = (select(CompanyField.company_id, Field.field_name)
                     .join(Field, Field.field_id == CompanyField.field_id)
                     .where(CompanyField.company_id.in_(ids))
                     .order_by(CompanyField.company_id, CompanyField.position))
            for company_id, name in session.execute(query):
                industries[company_id].append(name)

            contact_rows = session.scalars(select(Contact).where(Contact.company_id.in_(ids))
                                           .order_by(Contact.company_id, Contact.position)).all()
            channels = {c.id: [] for c in contact_rows}
            if channels:
                query = (select(ContactChannel).where(ContactChannel.contact_id.in_(list(channels)))
                         .order_by(ContactChannel.contact_id, ContactChannel.position))
                for ch in session.scalars(query):
                    channels[ch.contact_id].append({'type': ch.type, 'value': ch.value or ''})
            for c in contact_rows:
                contacts[c.company_id].append({'id': c.id, 'name': c.name, 'phone': c.phone or '',
                                               'channels': channels[c.id]})

        holder_ids = {c.occupied_by for c in rows if c.occupied_by}
        holders = {}
        if holder_ids:
            holders = dict(session.execute(select(Users.id, Users.full_name).where(Users.id.in_(holder_ids))))

        return [{
            'id': c.id,
            'name': c.name,
            'industries': industries[c.id],
            'status': c.status,
            'contacts': contacts[c.id],
            'occupied_by': c.occupied_by,
            'occupied_by_name': holders.get(c.occupied_by),
            'created_by': c.created_by,
            'updated_by': c.updated_by,
            'created_at': c.created_at,
            'updated_at': c.updated_at,
        } for c in rows]

    @staticmethod
    def _alive(session, company_id):
        company = session.get(Company, company_id)
        return company if company is not None and company.deleted_at is None else None

    @staticmethod
    def _get_or_create_field(session, name):
        field = session.scalars(select(Field).where(Field.field_name == name)).first()
        if field is None:
            field = Field(name)
            session.add(field)
            session.flush()
        return field

    def _set_industries(self, session, company_id, names):
        for old in session.scalars(select(CompanyField).where(CompanyField.company_id == company_id)):
            session.delete(old)
        session.flush()
        unique = list(dict.fromkeys(names))     # без повторов, порядок сохраняется
        for position, name in enumerate(unique):
            field = self._get_or_create_field(session, name)
            session.add(CompanyField(company_id, field.field_id, position))

    @staticmethod
    def _replace_contacts(session, company_id, contacts):
        """Список представителей целиком. Есть id у представителя — обновляем,
        нет — создаём; тех, кого в списке нет, удаляем."""
        existing = {c.id: c for c in session.scalars(select(Contact).where(Contact.company_id == company_id))}
        kept = set()
        for position, item in enumerate(contacts):
            contact = existing.get(item.get('id'))
            if contact is None:
                contact = Contact(company_id, item['name'], item.get('phone', ''), position=position)
                session.add(contact)
            else:
                contact.name = item['name']
                contact.phone = item.get('phone', '')
                contact.position = position
            session.flush()
            kept.add(contact.id)
            for old in session.scalars(select(ContactChannel).where(ContactChannel.contact_id == contact.id)):
                session.delete(old)
            session.flush()
            for ch_pos, ch in enumerate(item.get('channels', [])):
                session.add(ContactChannel(contact.id, ch['type'], ch.get('value', ''), ch_pos))
        for contact_id, contact in existing.items():
            if contact_id not in kept:
                session.delete(contact)

    def get_companies(self):
        with Session(self.engine) as session:
            rows = session.scalars(select(Company).where(Company.deleted_at.is_(None))
                                   .order_by(Company.created_at, Company.name)).all()
            return self._build_companies(session, rows)

    def get_company(self, company_id):
        with Session(self.engine) as session:
            row = self._alive(session, company_id)
            return self._build_companies(session, [row])[0] if row else None

    def get_user_companies(self, user_id):
        with Session(self.engine) as session:
            rows = session.scalars(select(Company)
                                   .where(Company.occupied_by == user_id, Company.deleted_at.is_(None))
                                   .order_by(Company.name)).all()
            return self._build_companies(session, rows)

    def add_company(self, data, user_id):
        with Session(self.engine) as session:
            company = Company(data['name'], user_id, data.get('status', 'warm'))
            session.add(company)
            session.flush()
            self._set_industries(session, company.id, data['industries'])
            self._replace_contacts(session, company.id, [{**c, 'id': None} for c in data.get('contacts', [])])
            session.commit()
            return self._build_companies(session, [company])[0]

    def update_company(self, company_id, user_id, changes):
        """changes: name, status, industries (любые). None, если компании нет."""
        with Session(self.engine) as session:
            company = self._alive(session, company_id)
            if company is None:
                return None
            if 'name' in changes:
                company.name = changes['name']
            if 'status' in changes:
                company.status = changes['status']
            if 'industries' in changes:
                self._set_industries(session, company_id, changes['industries'])
            company.updated_by, company.updated_at = user_id, now()
            session.commit()
            return self._build_companies(session, [company])[0]

    def replace_company_contacts(self, company_id, user_id, contacts):
        with Session(self.engine) as session:
            company = self._alive(session, company_id)
            if company is None:
                return None
            self._replace_contacts(session, company_id, contacts)
            company.updated_by, company.updated_at = user_id, now()
            session.commit()
            return self._build_companies(session, [company])[0]

    def delete_company(self, company_id, user_id):
        """Мягкое удаление: строка остаётся в БД, но ни в каких списках не видна."""
        with Session(self.engine) as session:
            company = self._alive(session, company_id)
            if company is None:
                return False
            company.deleted_at = company.updated_at = now()
            company.updated_by = user_id
            company.occupied_by = None
            session.commit()
            return True

    def occupy_company(self, company_id, user_id):
        """Занять. Один UPDATE с условием «пока свободна» — двое одновременно не займут.
        False, если компанию успели занять."""
        with Session(self.engine) as session:
            result = session.execute(update(Company).where(
                Company.id == company_id, Company.deleted_at.is_(None), Company.occupied_by.is_(None)
            ).values(occupied_by=user_id))
            if result.rowcount == 0:
                session.rollback()
                return False
            session.add(ActivityHistory(company_id, user_id, True))
            session.commit()
            return True

    def release_company(self, company_id, user_id):
        with Session(self.engine) as session:
            company = self._alive(session, company_id)
            if company is None:
                return False
            company.occupied_by = None
            session.add(ActivityHistory(company_id, user_id, False))
            session.commit()
            return True

    # ------------------------------------------------------------------ сферы деятельности

    def list_industries(self):
        with Session(self.engine) as session:
            return list(session.scalars(select(Field.field_name).order_by(Field.field_id)))

    def add_industry(self, name):
        with Session(self.engine) as session:
            field = self._get_or_create_field(session, name)
            session.commit()
            return field.field_name

    # ------------------------------------------------------------------ комментарии

    @staticmethod
    def _comment_dict(comment, user_name):
        return {'id': comment.id, 'company_id': comment.company_id, 'user_id': comment.user_id,
                'user_name': user_name or DELETED_USER_NAME, 'text': comment.text,
                'created_at': comment.created_at}

    def get_comments(self, company_id):
        with Session(self.engine) as session:
            query = (select(CompanyComment, Users.full_name)
                     .outerjoin(Users, Users.id == CompanyComment.user_id)
                     .where(CompanyComment.company_id == company_id)
                     .order_by(CompanyComment.created_at))
            return [self._comment_dict(c, name) for c, name in session.execute(query)]

    def add_comment(self, company_id, user_id, text):
        with Session(self.engine) as session:
            comment = CompanyComment(company_id, user_id, text)
            session.add(comment)
            session.commit()
            user = session.get(Users, user_id)
            return self._comment_dict(comment, user.full_name if user else None)

    # ------------------------------------------------------------------ журнал

    def add_activity_log(self, action, company_id, company_name, user_id, user_name, changes):
        with Session(self.engine) as session:
            session.add(ActivityLog(action, company_id, company_name, user_id, user_name,
                                    json.dumps(changes, ensure_ascii=False)))
            session.commit()

    def get_activity_log(self, limit=100, offset=0):
        with Session(self.engine) as session:
            rows = session.scalars(select(ActivityLog).order_by(ActivityLog.created_at.desc())
                                   .limit(limit).offset(offset)).all()
            return [{'id': r.id, 'action': r.action, 'company_id': r.company_id,
                     'company_name': r.company_name, 'user_id': r.user_id, 'user_name': r.user_name,
                     'changes': json.loads(r.changes), 'created_at': r.created_at} for r in rows]
