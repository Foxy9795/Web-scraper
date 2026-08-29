import pytest
from app.core.config import Settings


def test_production_secret_key_required():
    """Verify that in production, empty or missing SECRET_KEY raises RuntimeError."""
    prod_settings_invalid = Settings(
        ENVIRONMENT="production",
        SECRET_KEY=""
    )
    with pytest.raises(RuntimeError) as exc_info:
        prod_settings_invalid.validate_security()
    assert "CRITICAL SECURITY ERROR" in str(exc_info.value)

    # Valid secret in production passes
    prod_settings_valid = Settings(
        ENVIRONMENT="production",
        SECRET_KEY="super_secure_production_secret_key_12345"
    )
    prod_settings_valid.validate_security()
    assert prod_settings_valid.SECRET_KEY == "super_secure_production_secret_key_12345"


def test_cors_allowlist_structure():
    """Verify CORS does not contain naked '*' wildcard with allow_credentials."""
    from app.core.config import settings
    assert "*" not in settings.ALLOWED_ORIGINS
    assert "http://localhost:3000" in settings.ALLOWED_ORIGINS
    assert "http://127.0.0.1:3000" in settings.ALLOWED_ORIGINS
