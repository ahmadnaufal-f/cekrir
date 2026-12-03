from pydantic import Field

from cekrir.validation.shipments import ResiInput


class BinderByteInput(ResiInput):
    courier: str = Field(default="spx", min_length=2, max_length=32, pattern=r"^[a-z0-9_-]+$")
    phone_last_five: str | None = Field(default=None, pattern=r"^[0-9]{5}$")
