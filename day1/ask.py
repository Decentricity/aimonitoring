"""Hour 3 lab. Python 3, standard library only. Run from the lab folder."""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PROM = os.getenv("PROMETHEUS_URL", "http://localhost:19090").rstrip("/")
OLLAMA = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
MODEL = "qwen2.5-coder:1.5b"
SNAPSHOT = Path("charge-window.json")
QUESTION = "What percentage of payment charge attempts failed in the last five minutes?"
SELECTOR = '{__name__=~"traces[._]span[._]metrics[._]calls(_total)?",service_name="payment",span_name="charge"}'


def read_json(url, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = Request(url, data=data, headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=180) as response:
        return json.load(response)


def query(expression, end):
    params = urlencode({"query": expression, "time": end, "timeout": "15s"})
    return read_json(PROM + "/api/v1/query?" + params)["data"]


def snapshot():
    end = int(time.time())
    series = query(SELECTOR, end)["result"]
    for row in series:
        labels = row["metric"]
        status = next((key for key in ("status_code", "otel_status_code")
                       if "ERROR" in labels.get(key, "").upper()), None)
        if status:
            break
    else:
        raise ValueError("No failed charge series yet. Set failures to 100%, try a checkout, turn the flag off, wait for export and retry setup.")
    metric = labels["__name__"]
    base = '__name__=' + json.dumps(metric) + ',service_name="payment",span_name="charge"'
    failed = base + "," + status + "=" + json.dumps(labels[status])
    reference = "100 * sum(increase({" + failed + "}[5m])) / sum(increase({" + base + "}[5m]))"
    value = one_number(query(reference, end))
    if value is None:
        raise ValueError("Too few samples or no charge traffic. Make more checkouts, allow another export and retry setup.")
    prompt = (f'Use this charge counter: {{{base}}}. The failed series also has {status}={json.dumps(labels[status])}. '
              'Return one PromQL expression only. Use increase over five minutes for a percentage of attempts. '
              'Use all charge attempts as the denominator. Do not use tools or read files.')
    SNAPSHOT.write_text(json.dumps({"end": end, "prompt": prompt, "reference": reference}), encoding="utf-8")
    print("Saved end time (Unix seconds):", end)
    print("Copy this into ChatGPT:\n", prompt, QUESTION)
    print("Prometheus check:", round(value, 2), "%")
    print("Reference query:\n", reference)


def one_number(data):
    if data["resultType"] == "scalar":
        raw = data["result"][1]
    elif data["resultType"] == "vector" and len(data["result"]) == 1:
        raw = data["result"][0]["value"][1]
    else:
        return None
    number = float(raw)
    return number if math.isfinite(number) else None


def ask(provider, question):
    if not SNAPSHOT.exists():
        raise ValueError("Run setup first, while the checkout attempts are recent.")
    saved = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    prompt = saved["prompt"] + "\nQuestion: " + question
    if provider == "codex":
        cli = shutil.which("codex")
        if not cli:
            raise ValueError("Install Codex CLI, open a new terminal and run codex login.")
        args = [cli, "exec", "--skip-git-repo-check", "--sandbox", "read-only", "-"]
        result = subprocess.run(args, input=prompt, text=True, stdout=subprocess.PIPE, check=True, timeout=180)
        answer = result.stdout.strip()
    else:
        body = {"model": MODEL, "prompt": prompt, "stream": False, "options": {"temperature": 0}}
        answer = read_json(OLLAMA + "/api/generate", body)["response"].strip()
    block = re.fullmatch(r"```(?:promql)?\s*\n(.*?)\n```", answer, re.DOTALL | re.IGNORECASE)
    expression = block.group(1).strip() if block else answer
    print("Generated PromQL:\n", expression, flush=True)
    print("Query time:", saved["end"])
    data = query(expression, saved["end"])
    value = one_number(data)
    if question == QUESTION:
        expected = one_number(query(saved["reference"], saved["end"]))
        print("Generated result:", value, " | Reference percentage:", expected)
        matched = value is not None and expected is not None and math.isclose(value, expected, abs_tol=0.01)
        print("Values agree. Inspect both filters and the denominator." if matched else "Check the generated query. No verified percentage yet.")
    else:
        print(json.dumps(data["result"], indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["setup", "codex", "ollama"])
    parser.add_argument("question", nargs="?", default=QUESTION)
    args = parser.parse_args()
    try:
        if args.step == "setup":
            snapshot()
        else:
            ask(args.step, args.question)
    except HTTPError as exc:
        sys.exit(f"HTTP {exc.code}: {exc.read().decode(errors='replace')}")
    except (URLError, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(f"Lab stopped: {exc}")
