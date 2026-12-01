import json

from src.checkout_cutover import CutoverPlan, InfraiClient, cutover


class FakeClient(InfraiClient):
    def __init__(self) -> None:
        super().__init__("test-key")
        self.calls = []

    def request(self, method, path, *, query=None, body=None):
        self.calls.append((method, path, query, body))
        if path == "/v1/dns/domain/get":
            return {"ok": True, "data": {"zone_id": "zone-7"}, "error": None, "metadata": {}}
        if path == "/v1/dns/record/list":
            return {"ok": True, "data": [{"name": "checkout.shop.example.com"}], "error": None, "metadata": {}}
        return {"ok": True, "data": {"zone_id": "zone-7"}, "error": None, "metadata": {}}


def test_cutover_uses_zone_and_short_ttl_for_all_order_paths():
    client = FakeClient()
    result = cutover(client, "shop.example.com", CutoverPlan("legacy.example.net", "edge.example.net"))

    writes = [call for call in client.calls if call[1] == "/v1/dns/record/upsert"]
    assert result["rollback_target"] == "legacy.example.net"
    assert len(writes) == 4
    assert {call[3]["name"] for call in writes} == {
        "checkout.shop.example.com",
        "fulfillment.shop.example.com",
        "receipts.shop.example.com",
        "orders.shop.example.com",
    }
    assert all(call[3]["zone_id"] == "zone-7" and call[3]["ttl"] == 60 for call in writes)
    assert json.dumps(result)
