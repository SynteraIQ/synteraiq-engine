"""Simple HTTP client helpers for MCP Gateway."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional, Tuple

import requests

logger = logging.getLogger(__name__)


def build_headers(
    api_key: Optional[str],
    bearer_token: Optional[str],
    extra_headers: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    """Construct headers with optional API key or bearer token."""
    headers: Dict[str, str] = {}
    if api_key:
        headers["X-API-Key"] = api_key
    if bearer_token:
        headers["Authorization"] = f"Bearer {bearer_token}"
    if extra_headers:
        headers.update(extra_headers)
    return headers


def send_request(
    method: str,
    url: str,
    *,
    headers: Dict[str, str],
    json_body: Optional[Dict[str, Any]] = None,
    timeout_seconds: int = 15,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Send an HTTP request and return (json, error).

    Keeps it simple with requests; caller handles parsing.
    """
    try:
        resp = requests.request(
            method=method,
            url=url,
            headers=headers,
            json=json_body,
            timeout=timeout_seconds,
        )
        resp.raise_for_status()
        try:
            return resp.json(), None
        except ValueError:
            return None, "Response was not valid JSON"
    except requests.Timeout:
        return None, "Request timed out"
    except requests.HTTPError as exc:
        return None, f"HTTP error: {exc}"
    except Exception as exc:  # pragma: no cover - defensive
        logger.exception("Request failed")
        return None, f"Unexpected error: {exc}"
