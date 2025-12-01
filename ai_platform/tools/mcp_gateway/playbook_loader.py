"""Load integration configs from playbook manifests."""

from __future__ import annotations

from typing import List, Tuple

from sqlalchemy.orm import Session

from core_platform.entities.playbook.playbook import Playbook
from ai_platform.tools.mcp_gateway.assistant_service import IntegrationConfig


def _parse_integration(raw: dict, playbook: Playbook) -> IntegrationConfig:
    """
    Convert a manifest integration entry into IntegrationConfig.
    Expected structure (pragmatic):
    {
      "id": "servicenow_va",
      "slug": "servicenow_va",
      "type": "assistant" | "connector",
      "endpoint_url": "...",
      "http_method": "POST",
      "auth_type": "api_key" | "bearer" | "none",
      "auth_key": "...",
      "auth_header_name": "Authorization",
      "payload_template": {...}, # will be stored as JSON string
      "response_path": "data.result",
      "timeout_seconds": 15
    }
    """
    slug = raw.get("slug") or raw.get("id") or raw.get("name")
    payload_template = raw.get("payload_template")
    if payload_template is not None:
        import json

        try:
            payload_template = json.dumps(payload_template)
        except Exception:
            payload_template = None

    return IntegrationConfig(
        slug=slug,
        type=raw.get("type", "assistant"),
        endpoint_url=raw.get("endpoint_url", ""),
        http_method=raw.get("http_method", "POST"),
        auth_type=raw.get("auth_type", "none"),
        auth_key=raw.get("auth_key"),
        auth_header_name=raw.get("auth_header_name"),
        payload_template=payload_template,
        response_path=raw.get("response_path"),
        timeout_seconds=raw.get("timeout_seconds"),
        tenant_id=str(playbook.workspace_id) if playbook.workspace_id else str(playbook.account_id),
    )


def load_playbook_integrations(session: Session) -> List[IntegrationConfig]:
    """Load active playbooks and return integration configs."""
    configs: List[IntegrationConfig] = []
    playbooks = session.query(Playbook).filter(Playbook.status == "active").all()
    for pb in playbooks:
        manifest = pb.manifest or {}
        integrations = manifest.get("integrations", [])
        for integ in integrations:
            try:
                configs.append(_parse_integration(integ, pb))
            except Exception:
                continue
    return configs


def validate_integrations(session: Session) -> Tuple[List[IntegrationConfig], List[str]]:
    """
    Load and validate integrations, returning (valid_configs, errors).
    """
    valid: List[IntegrationConfig] = []
    errors: List[str] = []
    playbooks = session.query(Playbook).filter(Playbook.status == "active").all()
    for pb in playbooks:
        manifest = pb.manifest or {}
        integrations = manifest.get("integrations", [])
        for integ in integrations:
            slug = integ.get("slug") or integ.get("id") or "<missing>"
            try:
                config = _parse_integration(integ, pb)
                # Basic validation
                if not config.endpoint_url:
                    raise ValueError("endpoint_url is required")
                if config.http_method.upper() not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                    raise ValueError(f"Unsupported http_method {config.http_method}")
                if config.auth_type not in {"api_key", "bearer", "none"}:
                    raise ValueError(f"Unsupported auth_type {config.auth_type}")
                valid.append(config)
            except Exception as exc:
                errors.append(f"Playbook {pb.slug} integration {slug}: {exc}")
    return valid, errors
