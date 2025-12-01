from ai_platform.tools.mcp_gateway.assistant_service import (
    render_payload,
    extract_response,
    IntegrationConfig,
    call_assistant,
)


def test_render_payload_with_context():
    template = '{"msg": "{message}", "tenant": "{tenant_id}"}'
    context = {"message": "hello", "tenant_id": "t1"}
    out = render_payload(template, context)
    assert out["msg"] == "hello"
    assert out["tenant"] == "t1"


def test_extract_response_path():
    data = {"data": {"result": "ok"}}
    val = extract_response(data, "data.result")
    assert val == "ok"


def test_call_assistant_builds_auth_headers(monkeypatch):
    called = {}

    def fake_send_request(method, url, headers, json_body=None, timeout_seconds=15):
        called["headers"] = headers
        return {"data": {"result": "ok"}}, None

    monkeypatch.setattr(
        "ai_platform.tools.mcp_gateway.assistant_service.send_request", fake_send_request
    )

    cfg = IntegrationConfig(
        slug="s",
        type="assistant",
        endpoint_url="https://api.example.com",
        http_method="POST",
        auth_type="api_key",
        auth_key="KEY",
        auth_header_name="X-API-Key",
        payload_template=None,
        response_path="data.result",
        timeout_seconds=5,
        tenant_id="t1",
    )
    res = call_assistant(
        cfg,
        tenant_id="t1",
        assistant_slug="s",
        message="hi",
        conversation_id=None,
        metadata={},
    )
    assert res["content"] == "ok"
    assert called["headers"]["X-API-Key"] == "KEY"
