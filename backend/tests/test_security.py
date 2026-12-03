from app.security import create_token, hash_password, read_token, verify_password


def test_password_hash_roundtrip():
    stored = hash_password('secret')
    assert stored != 'secret' and 'secret' not in stored
    assert verify_password('secret', stored)
    assert not verify_password('wrong', stored)


def test_hashes_are_salted():
    assert hash_password('same') != hash_password('same')


def test_broken_hash_is_rejected_not_crashing():
    assert not verify_password('x', 'garbage')
    assert not verify_password('x', '')


def test_token_roundtrip_and_tamper():
    token = create_token('user-1')
    assert read_token(token) == 'user-1'
    assert read_token(token[:-2] + 'xx') is None
    assert read_token('not-a-token') is None
