import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class InstallationAddress(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    recipient_name: str = Field(min_length=1, max_length=100)
    phone: str = Field(min_length=1, max_length=40)
    street_address: str = Field(min_length=1, max_length=300)
    city: str = Field(min_length=1, max_length=100)
    province: str = Field(min_length=1, max_length=100)
    postal_code: str = Field(pattern=r"^[0-9]{5}$")

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        if not re.fullmatch(r"\+?[0-9 ()-]+", value):
            raise ValueError("Invalid phone number")
        digits = re.sub(r"[^0-9]", "", value)
        if not 8 <= len(digits) <= 15:
            raise ValueError("Phone number must contain 8 to 15 digits")
        return ("+" if value.startswith("+") else "") + digits


class InstallationQuoteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    address: InstallationAddress


class InstallationOrderInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quote_id: UUID


class InstallationQrisRead(BaseModel):
    order_id: str
    environment: Literal["sandbox", "production"]
    status: Literal["creating", "pending", "settlement"]


class InstallationOrderRead(BaseModel):
    id: UUID
    amount: int
    currency: Literal["IDR"]
    status: Literal["pending", "paid", "failed", "expired"]
    checkout_url: str | None = None
    qris: InstallationQrisRead | None = None
