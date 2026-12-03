"""Раздел «Отдел». Смотреть список людей и их компании могут все вошедшие,
менять людей и читать журнал — только администратор."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from db.errors import EmailTaken

from .deps import ERRORS, CurrentUser, get_current_user, get_db, require_admin
from .schemas import ActivityLogOut, CompanyShort, UserCreate, UserOut, UserUpdate
from .security import hash_password

router = APIRouter(prefix='/api/departments', tags=['department'])

Me = Annotated[CurrentUser, Depends(get_current_user)]
Admin = Annotated[CurrentUser, Depends(require_admin)]
NOT_FOUND = {404: {'description': 'Пользователь не найден'}}
EMAIL_TAKEN = {409: {'description': 'Email уже занят'}}


def _user_or_404(db, user_id: str) -> dict:
    user = db.get_user(user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, 'Пользователь не найден')
    return user


def _check_target(target: dict, admin: CurrentUser):
    """Нельзя блокировать, разблокировать и удалять себя и другого администратора."""
    if target['id'] == admin.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, 'Нельзя выполнить это действие над собой')
    if target['role'] == 'admin':
        raise HTTPException(status.HTTP_403_FORBIDDEN, 'Нельзя выполнить это действие над администратором')


# ---------------------------------------------------------------- просмотр (все вошедшие)

@router.get('/users', response_model=list[UserOut], summary='Отдел → список членов отдела', responses=ERRORS)
def get_users(me: Me, db=Depends(get_db)):
    return db.get_users()


@router.get('/users/{user_id}/companies', response_model=list[CompanyShort],
            summary='Отдел → «Показать компании»', responses={**ERRORS, **NOT_FOUND})
def get_user_companies(user_id: str, me: Me, db=Depends(get_db)):
    _user_or_404(db, user_id)
    return db.get_user_companies(user_id)


# ---------------------------------------------------------------- изменения (админ)

@router.post('/users', response_model=UserOut, status_code=status.HTTP_201_CREATED,
             summary='Отдел → «Добавить пользователя»',
             responses={**ERRORS, **EMAIL_TAKEN, 422: {'description': 'Данные не прошли проверку'}})
def create_user(data: UserCreate, admin: Admin, db=Depends(get_db)):
    try:
        return db.add_user(data.email, hash_password(data.password), data.full_name, data.best_email,
                           data.phone, role='user', is_approved=True,
                           socials=[s.model_dump() for s in data.socials])
    except EmailTaken:
        raise HTTPException(status.HTTP_409_CONFLICT, 'Пользователь с таким email уже существует')


@router.patch('/users/{user_id}', response_model=UserOut, summary='Отдел → «Редактировать»',
              responses={**ERRORS, **NOT_FOUND, **EMAIL_TAKEN})
def update_user(user_id: str, data: UserUpdate, admin: Admin, db=Depends(get_db)):
    _user_or_404(db, user_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)     # только то, что прислал фронт
    try:
        return db.update_user(user_id, changes)
    except EmailTaken:
        raise HTTPException(status.HTTP_409_CONFLICT, 'Пользователь с таким email уже существует')


@router.post('/users/{user_id}/block', response_model=UserOut, summary='Отдел → «Заблокировать»',
             responses={**ERRORS, **NOT_FOUND, 403: {'description': 'Нельзя заблокировать себя или админа'}})
def block_user(user_id: str, admin: Admin, db=Depends(get_db)):
    _check_target(_user_or_404(db, user_id), admin)
    return db.set_user_blocked(user_id, True)


@router.post('/users/{user_id}/unblock', response_model=UserOut, summary='Отдел → «Разблокировать»',
             responses={**ERRORS, **NOT_FOUND})
def unblock_user(user_id: str, admin: Admin, db=Depends(get_db)):
    _check_target(_user_or_404(db, user_id), admin)
    return db.set_user_blocked(user_id, False)


@router.post('/users/{user_id}/approve', response_model=UserOut,
             summary='Подтвердить регистрацию нового пользователя', responses={**ERRORS, **NOT_FOUND})
def approve_user(user_id: str, admin: Admin, db=Depends(get_db)):
    _user_or_404(db, user_id)
    return db.set_user_approved(user_id, True)


@router.delete('/users/{user_id}', status_code=status.HTTP_204_NO_CONTENT, summary='Отдел → «Удалить»',
               responses={**ERRORS, **NOT_FOUND, 403: {'description': 'Нельзя удалить себя или админа'}})
def delete_user(user_id: str, admin: Admin, db=Depends(get_db)):
    _check_target(_user_or_404(db, user_id), admin)
    db.delete_user(user_id)           # занятые им компании освобождаются внутри метода
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post('/users/{user_id}/transfer-admin', response_model=UserOut,
             summary='Отдел → «Сделать главным админом»',
             responses={**ERRORS, **NOT_FOUND,
                        400: {'description': 'Права нельзя передать самому себе'},
                        403: {'description': 'Целевой пользователь заблокирован'},
                        409: {'description': 'Пользователь уже администратор'}})
def transfer_admin(user_id: str, admin: Admin, db=Depends(get_db)):
    target = _user_or_404(db, user_id)
    if target['id'] == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Вы уже являетесь администратором')
    if target['role'] == 'admin':
        raise HTTPException(status.HTTP_409_CONFLICT, 'Этот пользователь уже является администратором')
    if target['is_blocked']:
        raise HTTPException(status.HTTP_403_FORBIDDEN, 'Нельзя передать права заблокированному пользователю')
    return db.transfer_admin(admin.id, user_id)       # одна транзакция: оба изменения или ни одного


@router.get('/activity-log', response_model=list[ActivityLogOut],
            summary='Отдел → вкладка «Журнал» (кто, что и когда изменил)', responses=ERRORS)
def get_activity_log(admin: Admin, db=Depends(get_db),
                     limit: Annotated[int, Query(ge=1, le=500)] = 100,
                     offset: Annotated[int, Query(ge=0)] = 0):
    return db.get_activity_log(limit, offset)
