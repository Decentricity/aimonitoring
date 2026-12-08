#!/usr/bin/env python3
"""Save a snapshot of live Astronomy Shop metrics as a JSON dataset.

Works with a local demo or one on the class network:

    python3 snapshot_metrics.py --demo-host localhost
    python3 snapshot_metrics.py --demo-host 192.168.1.30

The output file metrics-snapshot.json can be uploaded to OpenAI like any
other document. Standard library only.
"""
import argparse
import json
import time
import urllib.parse
import urllib.request

QUERIES = {
    "request_rate_by_service": "sum by (service_name) (rate(http_server_request_duration_seconds_count[5m]))",
    "grpc_call_rate_by_service": "sum by (service_name) (rate(rpc_server_duration_milliseconds_count[5m]))",
    "memory_by_container": "container_memory_usage_total_bytes",
    "cpu_ratio_by_container": "container_cpu_utilization_ratio",
    "error_responses": 'sum by (service_name, http_response_status_code) (rate(http_server_request_duration_seconds_count{http_response_status_code!="200"}[5m]))',
}


def query(host, expression):
    url = "http://{}:9090/api/v1/query?{}".format(
        host, urllib.parse.urlencode({"query": expression})
    )
    with urllib.request.urlopen(url, timeout=10) as response:
        payload = json.load(response)
    if payload.get("status") != "success":
        raise RuntimeError("Prometheus error: {}".format(payload))
    return payload["data"]["result"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--demo-host",
        default="localhost",
        help="Host running Prometheus (default: localhost)",
    )
    parser.add_argument("--output", default="metrics-snapshot.json")
    args = parser.parse_args()

    snapshot = {
        "description": "Live snapshot of OpenTelemetry Astronomy Shop metrics",
        "demo_host": args.demo_host,
        "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "queries": {},
    }
    for name, expression in QUERIES.items():
        series = query(args.demo_host, expression)
        snapshot["queries"][name] = {
            "promql": expression,
            "series": [
                {"labels": row["metric"], "value": row["value"][1]} for row in series
            ],
        }
        print("{}: {} series".format(name, len(series)))

    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump(snapshot, handle, indent=2)
    print("Saved", args.output)


if __name__ == "__main__":
    main()
