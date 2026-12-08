from hashlib import sha256
from secrets import token_urlsafe


def generate_token() -> str:
    return token_urlsafe(32)


def hash_token(token: str) -> str:
    return sha256(token.encode()).hexdigest()
