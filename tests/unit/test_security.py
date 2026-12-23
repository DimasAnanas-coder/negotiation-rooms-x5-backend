from app.core.security import hash_password, verify_password


def test_hash_password_uses_argon2id():
    password = "example-password"

    password_hash = hash_password(password)

    assert password_hash.startswith("$argon2id$")
    assert password_hash != password


def test_verify_password_accepts_only_matching_password():
    password_hash = hash_password("example-password")

    assert verify_password("example-password", password_hash)
    assert not verify_password("wrong-password", password_hash)


def test_hashes_use_unique_salts():
    first_hash = hash_password("example-password")
    second_hash = hash_password("example-password")

    assert first_hash != second_hash
    assert verify_password("example-password", first_hash)
    assert verify_password("example-password", second_hash)


def test_verify_password_rejects_an_invalid_hash():
    assert not verify_password("example-password", "invalid-hash")
