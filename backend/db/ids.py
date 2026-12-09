"""Public IDs: a short type prefix and 10 random characters (``bk_7f3k9q2m4x``)."""

import secrets

# Crockford base32: lowercase, no i/l/o/u, so IDs are easy to read and type.
ID_ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"
ID_LENGTH = 10


def new_id(prefix: str) -> str:
    return f"{prefix}_" + "".join(secrets.choice(ID_ALPHABET) for _ in range(ID_LENGTH))
