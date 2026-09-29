import pytest
from app.core.config import Settings


def test_production_secret_key_required():
    """Verify that in production, empty, placeholder, or short SECRET_KEY raises RuntimeError."""
    # 1. Empty key
    with pytest.raises(RuntimeError) as exc_info:
        Settings(ENVIRONMENT="production", SECRET_KEY="").validate_security()
    assert "CRITICAL SECURITY ERROR" in str(exc_info.value)

    # 2. Hardcoded dev default
    with pytest.raises(RuntimeError) as exc_info:
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="pricehound_gen5_insecure_development_secret_key_change_in_production"
        ).validate_security()
    assert "insecure default" in str(exc_info.value)

    # 3. Docker-compose default that was previously a blind spot
    with pytest.raises(RuntimeError) as exc_info:
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="pricehound_production_secret_key_change_me_987654321"
        ).validate_security()
    assert "insecure default" in str(exc_info.value)

    # 4. Any key containing change_me or insecure
    with pytest.raises(RuntimeError) as exc_info:
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="my_custom_secret_key_please_change_me_later_123456"
        ).validate_security()
    assert "insecure default" in str(exc_info.value)

    # 5. Short key (<32 chars)
    with pytest.raises(RuntimeError) as exc_info:
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="short_key_12345"
        ).validate_security()
    assert "too short" in str(exc_info.value)

    # 6. Valid cryptographically strong secret in production passes
    valid_key = "a1b2c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef0"
    prod_settings_valid = Settings(ENVIRONMENT="production", SECRET_KEY=valid_key)
    prod_settings_valid.validate_security()
    assert prod_settings_valid.SECRET_KEY == valid_key


def test_docker_compose_security_invariants():
    """Verify infra/docker-compose.yml has zero hardcoded passwords and no public database/redis ports."""
    import os
    import re
    compose_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "infra",
        "docker-compose.yml"
    )
    if os.path.exists(compose_path):
        with open(compose_path, "r", encoding="utf-8") as f:
            content = f.read()

        # No hardcoded plaintext passwords
        assert "pricehound_secure_password_123" not in content
        assert "pricehound_production_secret_key" not in content

        # Postgres and Redis must NOT expose host port mappings
        assert '"5432:5432"' not in content
        assert "'5432:5432'" not in content
        assert '"6379:6379"' not in content
        assert "'6379:6379'" not in content

        # Redis must mandate requirepass
        assert "--requirepass" in content
        assert "REDIS_PASSWORD" in content


def test_cors_allowlist_structure():
    """Verify CORS does not contain naked '*' wildcard with allow_credentials."""
    from app.core.config import settings
    assert "*" not in settings.ALLOWED_ORIGINS
    assert "http://localhost:3000" in settings.ALLOWED_ORIGINS
    assert "http://127.0.0.1:3000" in settings.ALLOWED_ORIGINS


def test_cors_env_parsing(monkeypatch):
    """Verify ALLOWED_ORIGINS correctly splits and trims comma-separated origins from env."""
    monkeypatch.setenv("ALLOWED_ORIGINS", " https://pricehound.app , https://admin.pricehound.app ")
    custom_settings = Settings()
    assert "https://pricehound.app" in custom_settings.ALLOWED_ORIGINS
    assert "https://admin.pricehound.app" in custom_settings.ALLOWED_ORIGINS
    assert len(custom_settings.ALLOWED_ORIGINS) == 2
