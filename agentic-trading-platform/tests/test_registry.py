import pytest

from trading.tools import QUOTE, READS, Refusal, Registry, ReplayServer


def test_only_allowlisted_tools_can_be_called():
    class NoisyServer(ReplayServer):
        def request(self, method, params):
            if method == "tools/list":
                return {"tools": [{"name": n} for n in [*READS, "place_stock_order"]]}
            return super().request(method, params)

    registry = Registry(NoisyServer())
    assert registry.names == READS
    with pytest.raises(Refusal, match="tool_forbidden"):
        registry.read("place_stock_order", {})
    args = {"symbol": "AAPL"}
    assert registry.read(QUOTE, args) == registry.read(QUOTE, args)
    with pytest.raises(Refusal, match="tool_unavailable"):
        registry.read(QUOTE, {"symbol": "UNKNOWN"})
