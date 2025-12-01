import json

from ai_platform.tools.mcp_gateway.playbook_loader import validate_integrations
from core_platform.entities.playbook.playbook import Playbook


class DummySession:
    def __init__(self, playbooks):
        self._playbooks = playbooks

    def query(self, model):
        assert model is Playbook
        return self

    def filter(self, *args, **kwargs):
        return self

    def all(self):
        return self._playbooks


class DummyPlaybook:
    def __init__(self, slug, manifest):
        self.slug = slug
        self.manifest = manifest
        self.status = "active"
        self.workspace_id = None
        self.account_id = "acct"


def test_validate_integrations_success():
    manifest = {
        "integrations": [
            {
                "slug": "svc",
                "type": "assistant",
                "endpoint_url": "https://api.example.com/chat",
                "http_method": "POST",
                "auth_type": "api_key",
                "auth_key": "k",
                "payload_template": {"msg": "{message}"},
                "response_path": "data.result",
                "timeout_seconds": 10,
            }
        ]
    }
    session = DummySession([DummyPlaybook("pb", manifest)])
    configs, errors = validate_integrations(session)
    assert errors == []
    assert len(configs) == 1
    cfg = configs[0]
    assert cfg.slug == "svc"
    assert cfg.endpoint_url.startswith("https://")
    assert cfg.auth_type == "api_key"


def test_validate_integrations_missing_endpoint():
    manifest = {
        "integrations": [
            {
                "slug": "svc",
                "type": "assistant",
                "http_method": "POST",
                "auth_type": "api_key",
            }
        ]
    }
    session = DummySession([DummyPlaybook("pb", manifest)])
    configs, errors = validate_integrations(session)
    assert configs == []
    assert len(errors) == 1
    assert "endpoint_url" in errors[0]
