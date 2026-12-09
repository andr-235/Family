from asyncio import to_thread
from secrets import token_urlsafe

from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError

from app.core.logger import logger

_hasher = PasswordHash.recommended()
_dummy_hash = _hasher.hash(token_urlsafe(32))


async def hash_password(password: str) -> str:
    return await to_thread(_hasher.hash, password)


async def verify_password(password: str, password_hash: str | None) -> bool:
    # Do comparable work even when the account does not exist.
    target = _dummy_hash if password_hash is None else password_hash
    try:
        valid = await to_thread(_hasher.verify, password, target)
    except HashVerificationError, UnknownHashError:
        logger.warning("Stored password hash could not be verified")
        return False

    return password_hash is not None and valid
