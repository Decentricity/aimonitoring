"""Astronomy Shop classroom lab. Use Python 3.8+ on the machine running Docker."""
import argparse
import json
import math
import subprocess
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

LIMIT = 30


def post(url, data):
    request = Request(url, data=json.dumps(data).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=90) as response:
        return json.load(response)


def read_field(record, path):
    """Accept both nested JSON and a literal dotted key such as service.name."""
    if not isinstance(record, dict):
        return None
    if path in record:
        return record[path]
    head, dot, tail = path.partition(".")
    return read_field(record.get(head), tail) if dot else None


def normalize(hit, service_field):
    source = hit["_source"]
    return {
        "id": hit["_index"] + "/" + hit["_id"],
        "time": source.get("observedTimestamp"),
        "service": read_field(source, service_field),
        "level": read_field(source, "severity.text"),
        "message": source.get("body"),
        "trace": source.get("traceId") or source.get("trace_id"),
    }


def utc_time(label):
    value = input(label + " (ISO time with Z or offset): ").strip()
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Include the time zone, for example +07:00 for Jakarta.")
    return stamp.astimezone(timezone.utc).isoformat()


def fetch():
    lines = subprocess.check_output(["docker", "port", "opensearch", "9200/tcp"],
                                    text=True).splitlines()
    if not lines:
        raise ValueError("OpenSearch has no published port. Check the demo is running.")
    port = int(lines[0].rsplit(":", 1)[1])
    endpoint = f"http://localhost:{port}/otel-logs-*/_search"
    start, end = utc_time("From"), utc_time("To")
    if start >= end:
        raise ValueError("The end must be later than the start.")
    field = input("Service field as shown in Grafana: ").strip()
    if not field or not all(c.isalnum() or c in "._" for c in field):
        raise ValueError("Enter only the field name from your payment filter.")
    query = field + ':"payment"'
    request = {"size": LIMIT, "track_total_hits": True,
               "sort": [{"observedTimestamp": "asc"}],
               "query": {"bool": {"filter": [
                   {"range": {"observedTimestamp": {"gte": start, "lte": end}}},
                   {"query_string": {"query": query}}
               ]}}}
    print("POST", endpoint, "\nFilter:", query, "\nFrom:", start, "To:", end)
    result = post(endpoint + "?allow_partial_search_results=false", request)
    if result.get("timed_out"):
        raise ValueError("OpenSearch timed out. Try a shorter window.")
    hits = result["hits"]["hits"]
    if not hits:
        raise ValueError("No matching rows. Check the times, time zone and service field in Explore.")
    total = result["hits"]["total"]
    total = total["value"] if isinstance(total, dict) else total
    source_field = field[:-8] if field.endswith(".keyword") else field
    rows = [normalize(hit, source_field) for hit in hits]
    # A separate folder keeps each class run paired with its original response.
    folder = Path("hour4-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    folder.mkdir()
    (folder / "raw.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (folder / "rows.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    (folder / "query.json").write_text(json.dumps(request, indent=2), encoding="utf-8")
    print(f"{len(rows)} rows saved out of {total} matches. Folder: {folder}")
    print("First row:", json.dumps(rows[0], indent=2))


def group(filename):
    groups = defaultdict(list)
    with open(filename, encoding="utf-8") as file:
        for line in file:
            row = json.loads(line)
            key = (row["service"], row["level"], json.dumps(row["message"], sort_keys=True))
            groups[key].append(row)
    for (service, level, message), rows in sorted(groups.items(), key=lambda item: -len(item[1])):
        print(f"{len(rows)} rows | {service} | {level} | {message}")
        print("  First:", rows[0]["time"], rows[0]["id"])
        print("  Last: ", rows[-1]["time"], rows[-1]["id"])


def embed():
    texts = [input(label + ": ").strip() for label in
             ["A (one short log message)", "B (say it another way)", "C (change the outcome)"]]
    if not all(texts):
        raise ValueError("Enter three non-empty messages.")
    vectors = post("http://localhost:11434/api/embed",
                   {"model": "embeddinggemma", "input": texts})["embeddings"]
    def cosine(a, b):
        dot = sum(x*y for x, y in zip(a, b))
        return dot / math.sqrt(sum(x*x for x in a) * sum(y*y for y in b))
    print(f"One vector per message, {len(vectors[0])} numbers each.")
    for i in (1, 2):
        print(f"A / {'ABC'[i]}: {cosine(vectors[0], vectors[i]):.3f}  {texts[i]}")
    print("Higher means closer vectors. Check the actual words and outcomes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch")
    commands.add_parser("group").add_argument("filename")
    commands.add_parser("embed")
    args = parser.parse_args()
    try:
        if args.command == "fetch":
            fetch()
        elif args.command == "group":
            group(args.filename)
        else:
            embed()
    except (HTTPError, URLError, OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Lab stopped: {exc}\nCheck the service and inputs for this step.\n")
