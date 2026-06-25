"""Tests for translation.tencent.TencentService."""

import hashlib
import hmac
import os
from pathlib import Path

import pytest

from translation.tencent import TencentService

# ── Pure unit tests (no network) ──────────────────────────────


class TestIsConfigured:
    """Tests for TencentService.is_configured property."""

    def test_not_configured_when_env_vars_missing(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """is_configured returns False when neither env var is set."""
        monkeypatch.delenv("TENCENT_SECRET_ID", raising=False)
        monkeypatch.delenv("TENCENT_SECRET_KEY", raising=False)
        service = TencentService()
        assert service.is_configured is False

    def test_not_configured_when_only_id_set(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """is_configured returns False when only SECRET_ID is set."""
        monkeypatch.setenv("TENCENT_SECRET_ID", "some_id")
        monkeypatch.delenv("TENCENT_SECRET_KEY", raising=False)
        service = TencentService()
        assert service.is_configured is False

    def test_configured_when_both_env_vars_set(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """is_configured returns True when both env vars are set."""
        monkeypatch.setenv("TENCENT_SECRET_ID", "some_id")
        monkeypatch.setenv("TENCENT_SECRET_KEY", "some_key")
        service = TencentService()
        assert service.is_configured is True


class TestTranslateNotConfigured:
    """Tests for translate() when backend is not configured."""

    def test_translate_raises_when_not_configured(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """translate() raises ValueError without credentials."""
        monkeypatch.delenv("TENCENT_SECRET_ID", raising=False)
        monkeypatch.delenv("TENCENT_SECRET_KEY", raising=False)
        service = TencentService()
        with pytest.raises(ValueError, match="not configured"):
            service.translate("Hello")


class TestHmacSignature:
    """Tests for Tencent Cloud Signature v3 HMAC-SHA256 signing."""

    @staticmethod
    def _make_service(
        monkeypatch: pytest.MonkeyPatch,
        secret_id: str = "test_id",
        secret_key: str = "test_key",
    ) -> TencentService:
        monkeypatch.setenv("TENCENT_SECRET_ID", secret_id)
        monkeypatch.setenv("TENCENT_SECRET_KEY", secret_key)
        return TencentService()

    def test_sign_output_matches_known_vector(self) -> None:
        """_sign() produces correct HMAC-SHA256 hex digest for known input."""
        key = b"my_secret_key"
        msg = "my_message"
        result = TencentService._sign(key, msg)
        expected = hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()
        assert result == expected

    def test_sign_different_inputs_produce_different_outputs(self) -> None:
        """_sign() produces different digests for different messages."""
        key = b"key"
        r1 = TencentService._sign(key, "msg1")
        r2 = TencentService._sign(key, "msg2")
        assert r1 != r2

    def test_build_headers_structure(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """_build_headers() returns headers with all required signature fields."""
        service = self._make_service(monkeypatch)
        payload = '{"SourceText":"hello","Source":"en","Target":"zh","ProjectId":0}'
        timestamp = 1234567890
        date = "2009-02-13"

        headers = service._build_headers(payload, timestamp, date)

        # Required headers
        assert headers["Content-Type"] == "application/json; charset=utf-8"
        assert headers["Host"] == "tmt.tencentcloudapi.com"
        assert headers["X-TC-Action"] == "TextTranslate"
        assert headers["X-TC-Timestamp"] == str(timestamp)
        assert "Authorization" in headers

        # Authorization header structure
        auth = headers["Authorization"]
        assert auth.startswith("TC3-HMAC-SHA256")
        assert "Credential=test_id/2009-02-13/tmt/tc3_request" in auth
        assert "SignedHeaders=content-type;host;x-tc-action" in auth
        assert "Signature=" in auth


# ── Integration tests (real API, marked) ──────────────────────


@pytest.mark.integration
class TestTranslateIntegration:
    """Integration tests that call the real Tencent Cloud API."""

    @pytest.fixture(autouse=True)
    def _require_credentials(self) -> None:
        """Skip if credentials are not set in the environment."""
        if not os.environ.get("TENCENT_SECRET_ID") or not os.environ.get(
            "TENCENT_SECRET_KEY"
        ):
            pytest.skip("TENCENT_SECRET_ID and TENCENT_SECRET_KEY not set")

    def test_translate_auto_to_zh(self) -> None:
        """Translate English to Chinese with auto source detection."""
        service = TencentService()
        result = service.translate("Hello world", source_lang="auto", target_lang="zh")
        assert result["translated_text"]
        assert isinstance(result["translated_text"], str)
        assert any("\u4e00" <= c <= "\u9fff" for c in result["translated_text"])

    def test_translate_en_to_zh(self) -> None:
        """Translate English to Chinese with explicit source language."""
        service = TencentService()
        result = service.translate("Good morning", source_lang="en", target_lang="zh")
        assert result["translated_text"]
        assert any("\u4e00" <= c <= "\u9fff" for c in result["translated_text"])

    def test_result_dict_keys(self) -> None:
        """Translate returns dict with required keys."""
        service = TencentService()
        result = service.translate("Test", source_lang="auto", target_lang="zh")
        assert set(result.keys()) == {"translated_text", "source_lang", "target_lang"}
