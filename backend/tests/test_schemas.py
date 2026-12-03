import pytest
from pydantic import ValidationError

from app import schemas


def test_company_in_camel_and_defaults():
    company = schemas.CompanyIn.model_validate({'name': '  Ромашка ', 'industries': ['IT']})
    assert company.name == 'Ромашка' and company.status == 'warm' and company.contacts == []


@pytest.mark.parametrize('payload', [
    {'name': '', 'industries': ['IT']},
    {'name': 'X', 'industries': []},
    {'name': 'X', 'industries': ['IT'], 'status': 'cold'},
    {'name': 'X', 'industries': ['IT'], 'contacts': [{'name': '   '}]},
    {'name': 'X', 'industries': ['IT'], 'contacts': [{'name': 'А', 'channels': [{'type': 'icq'}]}]},
])
def test_company_in_rejects_bad_data(payload):
    with pytest.raises(ValidationError):
        schemas.CompanyIn.model_validate(payload)


def test_company_out_is_camel_case_in_json():
    out = schemas.CompanyOut.model_validate({
        'id': '1', 'name': 'A', 'industries': ['IT'], 'status': 'hot', 'contacts': [],
        'occupied_by': None, 'occupied_by_name': None, 'created_by': 'u', 'updated_by': 'u',
        'created_at': '2026-11-25T12:00:00Z', 'updated_at': '2026-11-25T12:00:00Z'})
    data = out.model_dump(by_alias=True)
    assert {'occupiedBy', 'occupiedByName', 'createdBy', 'updatedAt'} <= data.keys()


def test_user_out_has_no_password():
    assert not any('password' in name for name in schemas.UserOut.model_fields)


def test_company_update_only_sent_fields():
    update = schemas.CompanyUpdate.model_validate({'status': 'hot'})
    assert update.model_dump(exclude_unset=True, exclude_none=True) == {'status': 'hot'}


def test_password_min_length():
    with pytest.raises(ValidationError):
        schemas.PasswordChange.model_validate({'oldPassword': 'a', 'newPassword': '123'})
