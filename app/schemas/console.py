from pydantic import Field, SecretStr, ValidationInfo, field_validator

from app.schemas.accounts import AccountCreate


class OwnerCreateInput(AccountCreate):
    password_confirmation: SecretStr = Field(exclude=True, repr=False)

    @field_validator("password_confirmation")
    @classmethod
    def confirm_password(cls, value: SecretStr, info: ValidationInfo) -> SecretStr:
        password = info.data.get("password")
        if isinstance(password, SecretStr) and value != password:
            raise ValueError("Пароли не совпадают.")
        return value
