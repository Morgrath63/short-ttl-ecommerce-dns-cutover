"""Short-TTL DNS cutover for an e-commerce service."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


BASE_URL = "https://api.infrai.cc"
CANONICAL_CALL = "infrai.dns.domain.add"


class InfraiError(RuntimeError):
    """A business response returned by the API."""

    def __init__(self, code: str, detail: Any, status: int) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


class InfraiClient:
    def __init__(self, api_key: str, base_url: str = BASE_URL) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def request(self, method: str, path: str, *, query: dict[str, str] | None = None,
                body: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        if query:
            url = f"{url}?{urlencode(query)}"
        payload = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        for attempt in range(4):
            request = Request(url, data=payload, headers=headers, method=method)
            try:
                with urlopen(request, timeout=20) as response:
                    status = response.status
                    raw = response.read()
                    retry_after = None
            except HTTPError as error:
                status = error.code
                raw = error.read()
                retry_after = error.headers.get("Retry-After")
            except URLError as error:
                if attempt == 3:
                    raise RuntimeError(f"transport error: {error.reason}") from error
                time.sleep(2**attempt)
                continue

            envelope = json.loads(raw.decode("utf-8"))
            if not envelope.get("ok"):
                error = envelope.get("error") or {"code": "request rejected"}
                if status == 429 and attempt < 3:
                    delay = float(retry_after) if retry_after else 2**attempt
                    time.sleep(delay)
                    continue
                raise InfraiError(str(error.get("code", "request rejected")), error, status)
            if status >= 500 and attempt < 3:
                time.sleep(2**attempt)
                continue
            return envelope
        raise RuntimeError("request retry budget exhausted")


@dataclass(frozen=True)
class CutoverPlan:
    incumbent_host: str
    target_host: str
    ttl: int = 60


def cutover(client: InfraiClient, domain: str, plan: CutoverPlan) -> dict[str, Any]:
    """Move checkout-related traffic and return a rollback-ready record list."""
    domain_response = client.request("GET", "/v1/dns/domain/get", query={"domain": domain})
    domain_data = domain_response.get("data") or {}
    zone_id = domain_data.get("zone_id")
    if not zone_id:
        domain_data = client.request("POST", "/v1/dns/domain/add", body={"domain": domain}).get("data") or {}
        zone_id = domain_data["zone_id"]

    services = ("checkout", "fulfillment", "receipts", "orders")
    for service in services:
        client.request(
            "PUT",
            "/v1/dns/record/upsert",
            body={
                "zone_id": zone_id,
                "record_type": "CNAME",
                "name": f"{service}.{domain}",
                "content": plan.target_host,
                "ttl": plan.ttl,
            },
        )

    records = client.request("GET", "/v1/dns/record/list", query={"zone_id": zone_id}).get("data")
    return {
        "domain": domain,
        "zone_id": zone_id,
        "ttl": plan.ttl,
        "services": list(services),
        "rollback_target": plan.incumbent_host,
        "records": records,
    }


def main() -> None:
    api_key = os.environ["INFRAI_API_KEY"]
    domain = os.environ.get("CUTOVER_DOMAIN", "shop.example.com")
    result = cutover(
        InfraiClient(api_key),
        domain,
        CutoverPlan(
            incumbent_host=os.environ.get("INCUMBENT_HOST", "legacy.example.net"),
            target_host=os.environ.get("TARGET_HOST", "checkout.new.example.net"),
        ),
    )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
