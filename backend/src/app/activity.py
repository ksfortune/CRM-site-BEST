"""Журнал изменений. Сервер сам сравнивает компанию «до» и «после»: фронт ничего не присылает.
Логика та же, что в frontend/src/utils/companyDiff.ts."""

EMPTY = '—'
STATUS_LABELS = {'hot': 'Горячий', 'warm': 'Тёплый'}
SOCIAL_LABELS = {'tg': 'Telegram', 'vk': 'VK', 'fb': 'Facebook', 'phone': 'Телефон',
                 'email': 'Email', 'web': 'Сайт', 'other': 'Другое'}


def _text(value) -> str:
    value = (value or '').strip()
    return value or EMPTY


def _channels(channels) -> str:
    if not channels:
        return EMPTY
    return ', '.join(f"{SOCIAL_LABELS.get(c['type'], c['type'])}: {c.get('value') or EMPTY}" for c in channels)


def diff_companies(prev: dict | None, new: dict) -> list[dict]:
    """Список изменений. Для новой компании (prev=None) сравнение идёт с пустыми значениями."""
    changes = []

    def push(field, old, value):
        if old != value:
            changes.append({'field': field, 'old_value': old, 'new_value': value})

    push('Название', _text(prev and prev['name']), _text(new['name']))
    push('Статус', STATUS_LABELS[prev['status']] if prev else EMPTY, STATUS_LABELS[new['status']])
    push('Сферы', _text(', '.join(prev['industries']) if prev else ''), _text(', '.join(new['industries'])))

    prev_contacts = prev['contacts'] if prev else []
    prev_by_id = {c['id']: c for c in prev_contacts}
    new_ids = {c['id'] for c in new['contacts']}

    for contact in new['contacts']:
        old = prev_by_id.get(contact['id'])
        if old is None:
            push('Представитель добавлен', EMPTY, _text(contact['name']))
            continue
        label = f"Представитель «{_text(old['name'])}»"
        push(f'{label}: ФИО', _text(old['name']), _text(contact['name']))
        push(f'{label}: Телефон', _text(old['phone']), _text(contact['phone']))
        push(f'{label}: Социальные сети', _channels(old['channels']), _channels(contact['channels']))

    for contact in prev_contacts:
        if contact['id'] not in new_ids:
            push('Представитель удалён', _text(contact['name']), EMPTY)
    return changes
