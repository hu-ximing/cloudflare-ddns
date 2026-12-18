#!/usr/bin/env python3
import json
import sys
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

SCRIPT_DIR = Path(__file__).resolve().parent
CONFIG_FILE = SCRIPT_DIR / "config.json"
CACHE_FILE = SCRIPT_DIR / "cached_ip.txt"
LOG_FILE = SCRIPT_DIR / "logs" / "updates.log"

CF_API_BASE = "https://api.cloudflare.com/client/v4"
TIMEOUT = 10
USER_AGENT = "cloudflare-ddns/1.0"


def log(msg, *, to_file=True):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    entry = f"[{timestamp}] {msg}\n"
    print(entry, end="")

    if to_file:
        LOG_FILE.parent.mkdir(exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(entry)


def read_cached_ip():
    try:
        return CACHE_FILE.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    except OSError as e:
        log(f"Error reading cache: {e}")
        return None


def write_cached_ip(ip):
    try:
        CACHE_FILE.write_text(ip, encoding="utf-8")
    except OSError as e:
        log(f"Error updating cache: {e}")


def get_public_ip():
    req = Request(
        "https://1.1.1.1/cdn-cgi/trace",
        headers={"User-Agent": USER_AGENT},
    )
    try:
        with urlopen(req, timeout=TIMEOUT) as response:
            body = response.read().decode("utf-8")
            for line in body.splitlines():
                if line.startswith("ip="):
                    return line.split("=", 1)[1].strip()
        log("Could not parse IP from trace response")
    except OSError as e:
        log(f"Error getting public IP: {e}")
    return None


def cf_request(method, path, headers, payload=None):
    url = f"{CF_API_BASE}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=TIMEOUT) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        log(f"Cloudflare API {method} failed (HTTP {e.code}): {detail}")
    except (OSError, json.JSONDecodeError) as e:
        log(f"Cloudflare API {method} failed: {e}")
    return None


def get_dns_record_id(headers, zone_id, record_name):
    query = urlencode({"name": record_name, "type": "A"})
    result = cf_request("GET", f"/zones/{zone_id}/dns_records?{query}", headers)
    if result is None:
        return None

    records = result.get("result", [])
    if not records:
        log(f"Could not find A record for {record_name}")
        return None
    return records[0]["id"]


def update_dns_record(headers, zone_id, record_id, new_ip):
    result = cf_request(
        "PATCH",
        f"/zones/{zone_id}/dns_records/{record_id}",
        headers,
        payload={"content": new_ip},
    )
    if result is None:
        return False
    if result.get("success"):
        return True
    log(f"Cloudflare API error: {result.get('errors')}")
    return False


def update_ddns(api_token, zone_id, record_name):
    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }

    cached_ip = read_cached_ip()
    new_ip = get_public_ip()
    if not new_ip:
        return

    if new_ip == cached_ip:
        log(f"No IP change detected ({new_ip})", to_file=False)
        return

    log(f"IP change detected: {cached_ip} -> {new_ip}")

    record_id = get_dns_record_id(headers, zone_id, record_name)
    if not record_id:
        return

    if update_dns_record(headers, zone_id, record_id, new_ip):
        log(f"Successfully updated DNS record to {new_ip}")
        write_cached_ip(new_ip)


if __name__ == "__main__":
    config = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))

    api_token = config.get("api_token")
    zone_id = config.get("zone_id")
    record_name = config.get("record_name")

    if not (api_token and zone_id and record_name):
        print(
            "Please set api_token, zone_id, and record_name in config.json",
            file=sys.stderr,
        )
        sys.exit(1)

    update_ddns(api_token, zone_id, record_name)
