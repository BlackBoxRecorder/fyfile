"""
Tencent Cloud Machine Translation service.
"""

import hashlib
import hmac
import json
import logging
import os
import time
from datetime import datetime, timezone
from typing import Dict

import httpx

logger = logging.getLogger(__name__)


class TencentService:
    """Handles text translation via Tencent Cloud Machine Translation API."""

    def __init__(self) -> None:
        self._secret_id = os.environ.get("TENCENT_SECRET_ID", "")
        self._secret_key = os.environ.get("TENCENT_SECRET_KEY", "")
        self._region = "ap-guangzhou"
        self._host = "tmt.tencentcloudapi.com"
        self._version = "2018-03-21"
        self._service = "tmt"
        self._client = httpx.Client(timeout=30.0)

    def close(self) -> None:
        """Close the shared HTTP client."""
        self._client.close()

    @property
    def is_configured(self) -> bool:
        return bool(self._secret_id and self._secret_key)

    def translate(
        self,
        text: str,
        source_lang: str = "auto",
        target_lang: str = "zh",
    ) -> Dict[str, str]:
        """Translate text using Tencent Cloud Machine Translation API.

        Args:
            text: Text to translate
            target_lang: Target language code
            source_lang: Source language code (default "auto", detected by API)

        Returns:
            Dictionary with translated_text, source_lang, target_lang
        """
        if not self.is_configured:
            raise ValueError(
                "Tencent Cloud credentials are not configured. "
                "Please set TENCENT_SECRET_ID and TENCENT_SECRET_KEY."
            )

        payload_dict = {
            "SourceText": text,
            "Source": source_lang,
            "Target": target_lang,
            "ProjectId": 0,
        }
        payload = json.dumps(payload_dict, ensure_ascii=False)

        timestamp = int(time.time())
        date = datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime("%Y-%m-%d")
        headers = self._build_headers(payload, timestamp, date)
        endpoint = f"https://{self._host}"

        try:
            response = self._client.post(
                endpoint, headers=headers, content=payload.encode("utf-8")
            )
            response.raise_for_status()
        except httpx.TimeoutException:
            raise RuntimeError(
                "Tencent Cloud API request timed out after 30 seconds."
            ) from None
        except httpx.ConnectError:
            raise RuntimeError(
                f"Failed to connect to {self._host}. Please check your network."
            ) from None

        result = response.json()

        resp = result.get("Response", {})
        if "Error" in resp:
            err = resp["Error"]
            raise RuntimeError(
                f"Tencent Cloud API error: [{err.get('Code')}] {err.get('Message')}"
            )

        translated_text = resp.get("TargetText", "").strip()
        return {
            "translated_text": translated_text,
            "source_lang": source_lang,
            "target_lang": target_lang,
        }

    # ── Tencent Cloud Signature v3 ────────────────────────────

    @staticmethod
    def _sign(key: bytes, msg: str) -> bytes:
        """HMAC-SHA256 digest for Tencent Cloud signature v3."""
        return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()

    def _build_headers(
        self,
        payload: str,
        timestamp: int,
        date: str,
        action: str = "TextTranslate",
    ) -> Dict[str, str]:
        """Build Tencent Cloud API v3 signed headers."""
        algorithm = "TC3-HMAC-SHA256"
        ct = "application/json; charset=utf-8"

        # Step 1: canonical request
        canonical_headers = (
            f"content-type:{ct}\nhost:{self._host}\nx-tc-action:{action.lower()}\n"
        )
        signed_headers = "content-type;host;x-tc-action"
        hashed_payload = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        canonical_request = (
            "POST\n/\n\n"
            + canonical_headers
            + "\n"
            + signed_headers
            + "\n"
            + hashed_payload
        )

        # Step 2: string to sign
        credential_scope = f"{date}/{self._service}/tc3_request"
        hashed_canonical = hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()
        string_to_sign = (
            f"{algorithm}\n{timestamp}\n{credential_scope}\n{hashed_canonical}"
        )

        # Step 3: calculate signature
        secret_date = self._sign(("TC3" + self._secret_key).encode("utf-8"), date)
        secret_service = self._sign(secret_date, self._service)
        secret_signing = self._sign(secret_service, "tc3_request")
        signature = hmac.new(
            secret_signing, string_to_sign.encode("utf-8"), hashlib.sha256
        ).hexdigest()

        # Step 4: authorization header
        authorization = (
            f"{algorithm} "
            f"Credential={self._secret_id}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, "
            f"Signature={signature}"
        )

        headers = {
            "Authorization": authorization,
            "Content-Type": ct,
            "Host": self._host,
            "X-TC-Action": action,
            "X-TC-Timestamp": str(timestamp),
            "X-TC-Version": self._version,
        }
        if self._region:
            headers["X-TC-Region"] = self._region
        return headers
