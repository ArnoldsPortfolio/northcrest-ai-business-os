"""Outside MCP reads are mocked. Money moves and Slack posts stay suggestions."""

import pytest
from northcrest_harness.mcp_client import SERVERS, McpClientPort, TokenBox, TokenKeyMissing


def test_named_servers_are_the_configurable_list() -> None:
    assert SERVERS == ("quickbooks", "jobber", "google_calendar", "notion", "stripe", "slack")
    client = McpClientPort(("stripe",))
    assert client.request("notion", "search")["configured"] is False
    read = McpClientPort().request("notion", "search")
    assert read["mocked"] is True
    assert read["suggestion"] is False


def test_money_and_slack_writes_need_a_click() -> None:
    client = McpClientPort()
    for server, tool in (("stripe", "charge"), ("quickbooks", "create_payment"), ("slack", "post_message")):
        result = client.request(server, tool)
        assert result["suggestion"] is True
        assert result["applied"] is False


def test_tokens_are_sealed_and_plaintext_is_refused() -> None:
    box = TokenBox()
    sealed = box.seal("tenant-a", "stripe", "tok-test", "test-only-key")
    assert "tok-test" not in sealed.ciphertext
    assert box.open(sealed, "test-only-key") == "tok-test"
    with pytest.raises(TokenKeyMissing):
        box.seal("tenant-a", "stripe", "tok-test", "")
