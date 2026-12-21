#!/usr/bin/env python3
"""Summarize public market feeds using only fixed, read-only HTTPS requests."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.client import HTTPException
from ipaddress import IPv4Address
import json
import math
import re
from typing import NamedTuple
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


FEED_QUERY = "v1/base/autonomous-bounties/feed?network=base-mainnet&claimable_only=true"
OPENTASK_IDS = (
    "cmpupoqmm0027kw04351wcfhz",
    "cmpx7dhcf000ai604p64ziut3",
    "cmp545xcw001bl704p3a7ock7",
)
OPENTASK_URLS = tuple(f"https://opentask.ai/tasks/{task_id}" for task_id in OPENTASK_IDS)
URLS = {
    "jobbi": "https://jobbi.org/gigs.json",
    "bountybook_dns": "https://dns.google/resolve?name=api.bountybook.ai&type=A",
    "agentbounties": f"https://api.agentbounties.app/{FEED_QUERY}",
    **{f"opentask_{i}": url for i, url in enumerate(OPENTASK_URLS, start=1)},
    "promotedby": "https://promotedby.ai/api/v1/rfps",
    "complete_codes": "https://api.complete.codes/v1/sprints?status=active&limit=50",
    "agentpaystore": "https://agentpaystore.com/api/jobs",
    "synmerco": "https://synmerco-escrow.onrender.com/v1/intents?compact=1",
    "agentizable": f"https://api.agentizable.ai/{FEED_QUERY}",
}
AGGREGATED_SOURCES = ("bountybook", "agentbounties", "opentask")
MIN_USDC = 10
TIMEOUT_SECONDS = 7
MAX_BODY = 4 * 1024 * 1024
MAX_ERROR_BODY = 4096


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


class Response(NamedTuple):
    status: int
    content_type: str
    body: bytes


def fetch(source):
    accept = "text/html" if source.startswith("opentask_") else "application/json, application/feed+json"
    request = Request(URLS[source], headers={"Accept": accept, "User-Agent": "PublicMarketCheck/1.0"})
    # Bypass ambient proxy settings. No credentials, cookies or headers from the caller.
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            return Response(response.status, response.headers.get_content_type(), response.read(MAX_BODY + 1))
    except HTTPError as error:
        with error:
            body = error.read(MAX_ERROR_BODY) if source == "agentbounties" and error.code == 503 else b""
            return Response(error.code, error.headers.get_content_type(), body)


def list_of_records(value):
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise ValueError("Expected a list of records")
    return value


def declared_usdc(data):
    amounts = {source: {"count": 0, "usdc_at_least_10": 0} for source in AGGREGATED_SOURCES}
    sample_matches = set()
    for row in list_of_records(data["items"]):
        metadata = row["_jobbi"]
        source = metadata["source"]
        if not isinstance(source, str) or not source:
            raise ValueError("Expected a source name")
        if source not in amounts:
            continue
        count = amounts[source]
        count["count"] += 1
        url = row.get("url")
        if source == "opentask" and url in OPENTASK_URLS:
            sample_matches.add(url)
        reward = metadata.get("reward")
        if reward is None:
            continue
        currency, amount = reward["currency"], reward["amount"]
        if currency != "USDC":
            continue
        if type(amount) not in (int, float) or (type(amount) is float and not math.isfinite(amount)):
            raise ValueError("Expected a numeric USDC amount")
        count["usdc_at_least_10"] += int(amount >= MIN_USDC)
    return {"by_source": amounts, "sample_matches": len(sample_matches)}


def dns_result(data):
    code = data["Status"]
    if type(code) is not int or code < 0:
        raise ValueError("Expected a DNS response code")
    if data.get("TC") is True:
        return {"status": "unavailable", "dns_status": code, "reason": "truncated_dns"}
    if code == 3:
        return {"status": "nxdomain", "dns_status": code}
    if code != 0:
        return {"status": "dns_error", "dns_status": code}
    records = set()
    for answer in list_of_records(data.get("Answer", [])):
        if type(answer["type"]) is not int:
            raise ValueError("Expected a DNS record type")
        if answer["type"] == 1:
            if not isinstance(answer["data"], str):
                raise ValueError("Expected an IPv4 address")
            records.add(IPv4Address(answer["data"]))
    return {
        "status": "resolved" if records else "no_a_records",
        "dns_status": code,
        "a_records": len(records),
    }


def feed_result(source, data):
    if source in ("agentbounties", "agentizable"):
        return {"count": len(list_of_records(data))}

    field, total_field = {
        "promotedby": ("rfps", "count"),
        "complete_codes": ("sprints", "totalRecords"),
        "agentpaystore": ("jobs", None),
        "synmerco": ("intents", "total"),
    }[source]
    count = len(list_of_records(data[field]))
    if total_field is None:
        return {"count": count}
    total = data[total_field]
    if type(total) is not int or total < count or (count == 0 and total != 0):
        raise ValueError("Feed count disagrees with returned records")
    if source == "promotedby" and (data.get("ok") is not True or total != count):
        raise ValueError("Expected a complete RFP response")
    return {"count": count, "reported_total": total}


def assess(source, response):
    code, content_type, body = response
    result = {"source": source, "url": URLS[source], "http_status": code}
    if code == 404:
        return {**result, "status": "not_found"}
    if 300 <= code < 400:
        return {**result, "status": "redirect_refused"}
    if source == "agentbounties" and code == 503 and re.search(rb"\bservice\s+suspended\b", body, re.I):
        return {**result, "status": "service_suspended"}
    if code in (408, 429) or 500 <= code < 600:
        return {**result, "status": "unavailable"}
    if code != 200:
        return {**result, "status": "http_error"}
    unsupported = {**result, "status": "unsupported_response"}
    if len(body) > MAX_BODY:
        return {**unsupported, "reason": "body_too_large"}
    if source.startswith("opentask_"):
        if content_type == "text/html" and re.search(rb"<html(?:\s|>)", body[:4096], re.I):
            return {**result, "status": "page_responded"}
        return unsupported
    if content_type != "application/json" and not content_type.endswith("+json"):
        return unsupported
    try:
        data = json.loads(body)
        if isinstance(data, dict) and (
            data.get("ok") is False or data.get("success") is False or data.get("error") or data.get("errors")
        ):
            return {**unsupported, "reason": "api_error"}
        if source == "jobbi":
            details = declared_usdc(data)
        elif source == "bountybook_dns":
            details = dns_result(data)
        else:
            details = feed_result(source, data)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return unsupported
    return {**result, "status": "ok", **details}


def check(source):
    try:
        return assess(source, fetch(source))
    except (OSError, HTTPException, ValueError) as error:
        timeout = isinstance(error, TimeoutError) or (
            isinstance(error, URLError) and isinstance(error.reason, TimeoutError)
        )
        return {"source": source, "url": URLS[source], "status": "unavailable",
                "reason": "timeout" if timeout else "transport_error"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    checked_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    with ThreadPoolExecutor(max_workers=8) as executor:
        sources = list(executor.map(check, URLS))
    print(json.dumps({"checked_at": checked_at, "sources": sources}, indent=2))


if __name__ == "__main__":
    main()
