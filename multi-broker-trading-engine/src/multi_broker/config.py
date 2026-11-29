import json
from importlib.resources import files
from pathlib import Path

from .domain import BrokerCapabilities


def resource(name: str, folder: str) -> dict:
    packaged = files("multi_broker").joinpath("data", name)
    source = Path(__file__).resolve().parents[2] / folder / name
    data = json.loads((packaged if packaged.is_file() else source).read_text())
    if data["schema_version"] != 1:
        raise ValueError(f"Unsupported schema in {name}")
    return data


ROUTING = resource("routing.json", "config")
CAPABILITIES = {
    name: BrokerCapabilities(**value) for name, value in ROUTING["brokers"].items()
}
MARKET = resource("market.json", "fixtures")
