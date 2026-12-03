from app.activity import diff_companies


def company(**kw):
    base = {'id': 'c1', 'name': 'Ромашка', 'status': 'warm', 'industries': ['IT'], 'contacts': []}
    return {**base, **kw}


def contact(cid='k1', name='Иван Иванов', phone='+7900', channels=()):
    return {'id': cid, 'name': name, 'phone': phone, 'channels': list(channels)}


def test_create_lists_everything():
    fields = [c['field'] for c in diff_companies(None, company(contacts=[contact()]))]
    assert fields == ['Название', 'Статус', 'Сферы', 'Представитель добавлен']


def test_no_changes_gives_empty_list():
    c = company(contacts=[contact()])
    assert diff_companies(c, c) == []


def test_rename_and_status():
    changes = diff_companies(company(), company(name='Лютик', status='hot'))
    assert changes == [
        {'field': 'Название', 'old_value': 'Ромашка', 'new_value': 'Лютик'},
        {'field': 'Статус', 'old_value': 'Тёплый', 'new_value': 'Горячий'},
    ]


def test_contact_changed_and_removed():
    before = company(contacts=[contact('k1'), contact('k2', name='Пётр')])
    after = company(contacts=[contact('k1', phone='+7911', channels=[{'type': 'tg', 'value': '@ivan'}])])
    changes = diff_companies(before, after)
    assert {'field': 'Представитель «Иван Иванов»: Телефон', 'old_value': '+7900', 'new_value': '+7911'} in changes
    assert {'field': 'Представитель «Иван Иванов»: Социальные сети', 'old_value': '—',
            'new_value': 'Telegram: @ivan'} in changes
    assert {'field': 'Представитель удалён', 'old_value': 'Пётр', 'new_value': '—'} in changes
