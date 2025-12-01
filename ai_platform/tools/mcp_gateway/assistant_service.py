"""Assistant lookup and call logic for MCP Gateway."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Dict, Iterable, Optional

from jsonpath_ng import parse as jsonpath_parse
from sqlalchemy.orm import Session

from ai_platform.tools.mcp_gateway.http_client import build_headers, send_request
from ai_platform.tools.mcp_gateway.models import Assistant

logger = logging.getLogger(__name__)


def list_active_assistants(session: Session) -> Iterable[Assistant]:
    """Return all active assistants/connectors."""
    return session.query(Assistant).filter(Assistant.is_active.is_(True)).all()


def load_assistant(session: Session, tenant_id: str, slug: str) -> Optional[Assistant]:
    """Load a single assistant by tenant and slug."""
    return (
        session.query(Assistant)
        .filter(
            Assistant.tenant_id == tenant_id,
            Assistant.slug == slug,
            Assistant.is_active.is_(True),
        )
        .first()
    )


@dataclass
class IntegrationConfig:
    """Normalized config for assistant/connector HTTP calls."""

    slug: str
    type: str  # "assistant" or "connector"
    endpoint_url: str
    http_method: str
    auth_type: str
    auth_key: Optional[str]
    auth_header_name: Optional[str]
    payload_template: Optional[str]
    response_path: Optional[str]
    timeout_seconds: Optional[int]
    tenant_id: Optional[str] = None


def render_payload(template_str: Optional[str], context: Dict[str, Any]) -> Dict[str, Any]:
    """Render JSON-string template with context; falls back to context itself."""
    if not template_str:
        return context
    try:
        template_dict = json.loads(template_str)
    except Exception:
        logger.warning("Invalid payload_template JSON; falling back to context")
        return context

    def _render(value: Any) -> Any:
        if isinstance(value, str):
            try:
                return value.format(**context)
            except Exception:
                return value
        if isinstance(value, dict):
            return {k: _render(v) for k, v in value.items()}
        if isinstance(value, list):
            return [_render(v) for v in value]
        return value

    return _render(template_dict)


def extract_response(json_body: Dict[str, Any], response_path: Optional[str]) -> Any:
    """Extract response using jsonpath; returns first match or full body."""
    if not response_path:
        return json_body
    try:
        expr = jsonpath_parse(response_path)
        matches = [match.value for match in expr.find(json_body)]
        if not matches:
            return None
        return matches[0]
    except Exception:
        logger.warning("Failed to apply response_path; returning full body")
        return json_body


def call_assistant(
    config: IntegrationConfig,
    *,
    tenant_id: str,
    assistant_slug: str,
    message: str,
    conversation_id: Optional[str],
    metadata: Dict[str, Any],
) -> Dict[str, Any]:
    """Execute external assistant call and return dict with either 'content' or 'error'."""
    context = {
        "tenant_id": tenant_id,
        "assistant_slug": assistant_slug,
        "conversation_id": conversation_id,
        "message": message,
        "metadata": metadata,
    }
    payload = render_payload(config.payload_template, context)
    headers = build_headers(
        api_key=config.auth_key if config.auth_type == "api_key" else None,
        bearer_token=config.auth_key if config.auth_type == "bearer" else None,
        extra_headers={config.auth_header_name: config.auth_key}
        if config.auth_header_name and config.auth_type == "api_key"
        else None,
    )
    json_body, error = send_request(
        method=config.http_method,
        url=config.endpoint_url,
        headers=headers,
        json_body=payload if config.http_method.upper() != "GET" else None,
        timeout_seconds=config.timeout_seconds or 15,
    )
    if error:
        return {"error": error}

    content = extract_response(json_body or {}, config.response_path)
    return {"content": content, "raw": json_body}


def assistant_to_config(assistant: Assistant) -> IntegrationConfig:
    """Convert Assistant ORM to IntegrationConfig."""
    return IntegrationConfig(
        slug=assistant.slug,
        type=assistant.type,
        endpoint_url=assistant.endpoint_url,
        http_method=assistant.http_method,
        auth_type=assistant.auth_type,
        auth_key=assistant.auth_key,
        auth_header_name=assistant.auth_header_name,
        payload_template=assistant.payload_template,
        response_path=assistant.response_path,
        timeout_seconds=assistant.timeout_seconds,
        tenant_id=assistant.tenant_id,
    )
