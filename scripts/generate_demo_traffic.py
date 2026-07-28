"""Generate a small deterministic telemetry sample."""

import argparse
import collections
import sys

import httpx


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--count", type=int, default=2, help="Cycles per scenario (1-20)")
    args = parser.parse_args()
    if not 1 <= args.count <= 20:
        parser.error("--count must be between 1 and 20")
    scenarios = ["none", "payment_timeout", "inventory_failure", "slow_request", "validation_error"]
    counts: collections.Counter[int] = collections.Counter()
    try:
        with httpx.Client(base_url=args.base_url.rstrip("/"), timeout=10) as client:
            for _ in range(args.count):
                for scenario in scenarios:
                    response = client.post(
                        "/api/orders",
                        json={"product_id": "AZ-101", "quantity": 2, "simulate_failure": scenario},
                    )
                    counts[response.status_code] += 1
                    print(
                        f"{scenario:20} {response.status_code} "
                        f"request_id={response.headers.get('X-Request-ID', '-')}"
                    )
    except httpx.HTTPError as exc:
        print(f"Communication failure: {type(exc).__name__}", file=sys.stderr)
        return 1
    print("Status totals:", ", ".join(f"{code}={count}" for code, count in sorted(counts.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
