import pytest
from pydantic import ValidationError

from cekrir.validation.installation import InstallationOrderInput


def address(**overrides):
    return {
        "recipient_name": "  Sari  ",
        "phone": "+62 812-3456-7890",
        "street_address": " Jalan Mawar 1 ",
        "city": " Bandung ",
        "province": " Jawa Barat ",
        "postal_code": "40123",
        **overrides,
    }


def test_address_normalizes_whitespace_and_phone():
    result = InstallationOrderInput(address=address()).address
    assert result.recipient_name == "Sari"
    assert result.phone == "+6281234567890"
    assert result.street_address == "Jalan Mawar 1"


@pytest.mark.parametrize("phone", ["123", "1234567890123456", "+62 ext 12345678", "++62812345678"])
def test_invalid_phone_is_rejected(phone):
    with pytest.raises(ValidationError):
        InstallationOrderInput(address=address(phone=phone))


@pytest.mark.parametrize("postal_code", ["4012", "401234", "40A23", "１２３４５"])
def test_invalid_postal_code_is_rejected(postal_code):
    with pytest.raises(ValidationError):
        InstallationOrderInput(address=address(postal_code=postal_code))


def test_client_cannot_supply_price():
    with pytest.raises(ValidationError):
        InstallationOrderInput.model_validate({"address": address(), "amount": 1})
