"""Tests for Patch #22: tools.tool_search.skip_if_no_savings."""

from tools.deferral import ToolSearchConfig, assemble_tool_defs


def _fake_tool(name: str, pad: int = 20) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": "x" * pad,
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    }


def test_default_still_activates_for_tiny_deferred_tool():
    cfg = ToolSearchConfig.from_raw({"enabled": "auto", "defer": ["tiny_tool"]})
    res = assemble_tool_defs([_fake_tool("terminal"), _fake_tool("tiny_tool", pad=40)], config=cfg)
    assert res.activated is True
    assert cfg.skip_if_no_savings is False


def test_skip_if_no_savings_skips_bridge_when_deferred_smaller_than_bridge():
    cfg = ToolSearchConfig.from_raw({
        "enabled": "auto",
        "defer": ["tiny_tool"],
        "skip_if_no_savings": True,
    })
    res = assemble_tool_defs([_fake_tool("terminal"), _fake_tool("tiny_tool", pad=40)], config=cfg)
    assert res.activated is False
    names = [t["function"]["name"] for t in res.tool_defs]
    assert "tiny_tool" in names
    assert "tool_search" not in names


def test_skip_if_no_savings_activates_bridge_when_deferred_larger_than_bridge():
    cfg = ToolSearchConfig.from_raw({
        "enabled": "auto",
        "defer": ["big_a", "big_b", "big_c"],
        "skip_if_no_savings": True,
    })
    tools = [
        _fake_tool("terminal"),
        _fake_tool("big_a", pad=2500),
        _fake_tool("big_b", pad=2500),
        _fake_tool("big_c", pad=2500),
    ]
    res = assemble_tool_defs(tools, config=cfg)
    assert res.activated is True
    names = [t["function"]["name"] for t in res.tool_defs]
    assert "tool_search" in names
    assert "big_a" not in names
