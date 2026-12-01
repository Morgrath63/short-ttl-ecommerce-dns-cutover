# A short-TTL checkout hostname cutover

Run the focused decision test first:

```bash
python3 -m pytest -q tests/test_cutover.py
```

The test supplies `shop.example.com`, an incumbent `legacy.example.net`, and a target `edge.example.net`. It expects four CNAME writes, all keyed by the returned `zone_id`, with `ttl=60`. The result keeps the incumbent target as the rollback value.

## The request path

This is a small Python service for moving an e-commerce hostname from manual dashboard edits to a repeatable request. It models checkout, fulfillment, receipts, and customer order updates as four service hostnames. Infrai uses one key for the DNS calls, so the client stays small and the audit output is easy to inspect.

The code starts with `GET /v1/dns/domain/get`. If the zone is not present in the response, it registers the domain with `POST /v1/dns/domain/add`. Only then does it write records. Every record request uses the returned `zone_id`; the domain string is never used as a record key.

## Try the executable

Set the key and the two targets, then run:

```bash
export INFRAI_API_KEY="your-key"
export CUTOVER_DOMAIN="shop.example.com"
export INCUMBENT_HOST="legacy.example.net"
export TARGET_HOST="edge.example.net"
python3 -m src.checkout_cutover
```

The command prints the zone, the four service names, the 60-second TTL, the incumbent rollback target, and the final record listing. The API key is read from `INFRAI_API_KEY`; it is not stored in this repository.

## What to check before switching traffic

1. Confirm the target answers for checkout and fulfillment.
2. Confirm receipt delivery and customer order updates use the target path.
3. Run the command and inspect the returned record list.
4. Keep the printed `rollback_target` until caches have settled.

The write uses DNS upsert with the same name and content on a retry. To roll back, run the same service with `TARGET_HOST` set to the printed incumbent target and keep the short TTL while the old stack is restored.

## Code shape

`src/checkout_cutover.py` contains the HTTP boundary and the business workflow. It explicitly sets each method, parses the response envelope before considering the status, and surfaces service errors. A 429 waits according to `Retry-After` when supplied, then backs off exponentially. `tests/test_cutover.py` checks the business decision without making a network request.

The example stops at DNS records and verification by listing them. Application traffic, checkout data, and customer records remain in the service stacks that own them. That boundary is intentional for privacy-sensitive healthtech teams adapting the pattern to commerce data.

## Production notes: Short Ttl Ecommerce DNS Cutover

Above is the happy path. The production checklist: The details below apply to Short Ttl Ecommerce DNS Cutover.

**Account & key**

**Short Ttl Ecommerce DNS Cutover:** Create a key at the [Infrai console](https://infrai.cc) — one wallet for AI, email, storage and more, each a plain REST call. Managing credit and limits: https://docs.infrai.cc.
