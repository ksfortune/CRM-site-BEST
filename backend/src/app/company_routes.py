"""Компании, представители, комментарии, сферы деятельности. Права — из вкладки «Права (Дима)»."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from .activity import diff_companies
from .deps import ERRORS, CurrentUser, get_current_user, get_db, require_admin
from .schemas import (CommentIn, CommentOut, CompanyIn, CompanyOut, CompanyUpdate, ContactsReplace,
                      IndustryIn)

router = APIRouter(prefix='/api/companies', tags=['companies'])
industries_router = APIRouter(prefix='/api/industries', tags=['industries'])

Me = Annotated[CurrentUser, Depends(get_current_user)]
NOT_FOUND = {404: {'description': 'Компания не найдена'}}


def _company_or_404(db, company_id: str) -> dict:
    company = db.get_company(company_id)
    if company is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, 'Компания не найдена')
    return company


def _log(db, action: str, company: dict, me: CurrentUser, changes: list[dict]):
    """Запись в журнал «Отдела»; пустые изменения (ничего не поменялось) не пишем."""
    if action == 'update' and not changes:
        return
    db.add_activity_log(action, company['id'], company['name'], me.id, me.full_name, changes)


# ---------------------------------------------------------------- список, создание

@router.get('', response_model=list[CompanyOut], summary='Компании → список, поиск и фильтры',
            responses=ERRORS)
def get_companies(
    me: Me,
    db=Depends(get_db),
    q: Annotated[str | None, Query(description='Поиск по названию')] = None,
    status_: Annotated[Literal['warm', 'hot'] | None, Query(alias='status')] = None,
    availability: Annotated[Literal['free', 'mine', 'taken'] | None, Query(
        description='free — свободные, mine — занятые мной, taken — занятые другими')] = None,
    industry: Annotated[list[str] | None, Query(description='Можно несколько: компания подходит, '
                                                              'если у неё есть любая из сфер')] = None,
):
    companies = db.get_companies()
    if q:
        needle = q.strip().lower()
        companies = [c for c in companies if needle in c['name'].lower()]
    if status_:
        companies = [c for c in companies if c['status'] == status_]
    if availability == 'free':
        companies = [c for c in companies if c['occupied_by'] is None]
    elif availability == 'mine':
        companies = [c for c in companies if c['occupied_by'] == me.id]
    elif availability == 'taken':
        companies = [c for c in companies if c['occupied_by'] not in (None, me.id)]
    if industry:
        companies = [c for c in companies if set(industry) & set(c['industries'])]
    return companies


@router.post('', response_model=CompanyOut, status_code=status.HTTP_201_CREATED,
             summary='Создание компании → «Сохранить»',
             responses={**ERRORS, 422: {'description': 'Данные не прошли проверку'}})
def create_company(data: CompanyIn, me: Me, db=Depends(get_db)):
    company = db.add_company(data.model_dump(), user_id=me.id)
    _log(db, 'create', company, me, diff_companies(None, company))
    return company


@router.get('/{company_id}', response_model=CompanyOut, summary='Компании → открыть карточку',
            responses={**ERRORS, **NOT_FOUND})
def get_company(company_id: str, me: Me, db=Depends(get_db)):
    return _company_or_404(db, company_id)


# ---------------------------------------------------------------- изменение

@router.patch('/{company_id}', response_model=CompanyOut, summary='Карточка → «Изменить данные»',
              responses={**ERRORS, **NOT_FOUND, 422: {'description': 'Данные не прошли проверку'}})
def update_company(company_id: str, data: CompanyUpdate, me: Me, db=Depends(get_db)):
    before = _company_or_404(db, company_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    after = db.update_company(company_id, me.id, changes) if changes else before
    _log(db, 'update', after, me, diff_companies(before, after))
    return after


@router.put('/{company_id}/contacts', response_model=CompanyOut,
            summary='Карточка → «Добавить» / изменить / удалить представителей',
            description='Присылается весь список представителей. У существующего указывается его id, '
                        'у нового id нет. Тех, кого в списке нет, сервер удаляет, но удалять может только админ.',
            responses={**ERRORS, **NOT_FOUND, 422: {'description': 'Данные не прошли проверку'}})
def replace_contacts(company_id: str, data: ContactsReplace, me: Me, db=Depends(get_db)):
    before = _company_or_404(db, company_id)
    sent_ids = {c.id for c in data.contacts if c.id}
    removed = [c for c in before['contacts'] if c['id'] not in sent_ids]
    if removed and me.role != 'admin':
        raise HTTPException(status.HTTP_403_FORBIDDEN, 'Удалять представителей может только администратор')
    after = db.replace_company_contacts(company_id, me.id, [c.model_dump() for c in data.contacts])
    _log(db, 'update', after, me, diff_companies(before, after))
    return after


@router.delete('/{company_id}', status_code=status.HTTP_204_NO_CONTENT,
               summary='Карточка → «Удалить» (только админ)', responses={**ERRORS, **NOT_FOUND})
def delete_company(company_id: str, admin: Annotated[CurrentUser, Depends(require_admin)], db=Depends(get_db)):
    company = _company_or_404(db, company_id)
    db.delete_company(company_id, admin.id)
    _log(db, 'delete', company, admin, [])
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- занять / освободить

@router.post('/{company_id}/occupy', response_model=CompanyOut, summary='Занять свободную компанию',
             responses={**ERRORS, **NOT_FOUND, 409: {'description': 'Компанию уже занял другой человек'}})
def occupy_company(company_id: str, me: Me, db=Depends(get_db)):
    company = _company_or_404(db, company_id)
    if company['occupied_by'] == me.id:        # повторное нажатие — не ошибка
        return company
    if company['occupied_by'] is not None or not db.occupy_company(company_id, me.id):
        raise HTTPException(status.HTTP_409_CONFLICT, 'Компания уже занята')
    return db.get_company(company_id)


@router.post('/{company_id}/release', response_model=CompanyOut,
             summary='Освободить (пользователь — свою, админ — любую)',
             responses={**ERRORS, **NOT_FOUND, 403: {'description': 'Чужую компанию освобождает только админ'}})
def release_company(company_id: str, me: Me, db=Depends(get_db)):
    company = _company_or_404(db, company_id)
    if company['occupied_by'] is None:
        return company
    if company['occupied_by'] != me.id and me.role != 'admin':
        raise HTTPException(status.HTTP_403_FORBIDDEN, 'Освободить можно только свою компанию')
    db.release_company(company_id, me.id)
    return db.get_company(company_id)


# ---------------------------------------------------------------- комментарии

@router.get('/{company_id}/comments', response_model=list[CommentOut], summary='Комментарии к компании',
            responses={**ERRORS, **NOT_FOUND})
def get_comments(company_id: str, me: Me, db=Depends(get_db)):
    _company_or_404(db, company_id)
    return db.get_comments(company_id)


@router.post('/{company_id}/comments', response_model=CommentOut, status_code=status.HTTP_201_CREATED,
             summary='Карточка → «Добавить комментарий» (только если компанию занял сам)',
             responses={**ERRORS, **NOT_FOUND, 403: {'description': 'Компания не занята вами'},
                        422: {'description': 'Пустой комментарий'}})
def add_comment(company_id: str, data: CommentIn, me: Me, db=Depends(get_db)):
    company = _company_or_404(db, company_id)
    if company['occupied_by'] != me.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, 'Комментировать можно только свою компанию')
    return db.add_comment(company_id, me.id, data.text)


# ---------------------------------------------------------------- сферы деятельности

@industries_router.get('', response_model=list[str], summary='Справочник сфер деятельности', responses=ERRORS)
def get_industries(me: Me, db=Depends(get_db)):
    return db.list_industries()


@industries_router.post('', response_model=str, status_code=status.HTTP_201_CREATED,
                        summary='Создание компании → «+ Новая» (сфера)',
                        responses={**ERRORS, 422: {'description': 'Пустое название'}})
def add_industry(data: IndustryIn, me: Me, db=Depends(get_db)):
    return db.add_industry(data.name)
