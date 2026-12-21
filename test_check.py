import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from email.message import Message

import check


def json_response(data):
    return check.Response(200, "application/json", json.dumps(data).encode())


class MarketCheckTests(unittest.TestCase):
    def test_jobbi_counts_per_source_without_copying_records(self):
        private_text = "content should never appear in the report"

        def row(source, amount, currency="USDC"):
            return {"title": private_text, "url": "https://example.test/untrusted",
                    "_jobbi": {"source": source, "reward": {"amount": amount, "currency": currency}}}

        data = {"items": [
            row("bountybook", 10), row("bountybook", 9.99), row("bountybook", 50, "USD"),
            row("opentask", 11.5), row("other", 100), row("agentbounties", 0.25),
        ]}
        result = check.assess("jobbi", json_response(data))
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["by_source"], {
            "bountybook": {"count": 3, "usdc_at_least_10": 1},
            "agentbounties": {"count": 1, "usdc_at_least_10": 0},
            "opentask": {"count": 1, "usdc_at_least_10": 1},
        })
        self.assertNotIn("count", result)
        self.assertEqual(result["sample_matches"], 0)
        self.assertNotIn(private_text, json.dumps(result))
        self.assertNotIn("example.test", json.dumps(result))
        data["items"].append(row("bountybook", "100"))
        self.assertEqual(check.assess("jobbi", json_response(data))["status"], "unsupported_response")

    def test_jobbi_does_not_count_an_explicit_api_error_as_an_empty_feed(self):
        for error in ({"error": "down"}, {"errors": ["down"]}, {"ok": False}, {"success": False}):
            with self.subTest(error=error):
                result = check.assess("jobbi", json_response({"items": [], **error}))
                self.assertEqual(result["status"], "unsupported_response")
                self.assertEqual(result["reason"], "api_error")
                self.assertNotIn("by_source", result)
                self.assertNotIn("sample_matches", result)
                self.assertNotIn("down", json.dumps(result))

    def test_jobbi_counts_distinct_sample_urls_from_opentask(self):
        first, second, third = check.OPENTASK_URLS
        items = [{"url": url, "_jobbi": {"source": source}}
                 for source, url in (
                     ("opentask", first), ("opentask", second), ("opentask", first),
                     ("bountybook", third), ("opentask", third.replace("opentask.ai", "example.test")),
                 )]
        result = check.assess("jobbi", json_response({"items": items}))
        self.assertEqual(result["sample_matches"], 2)
        for url in check.OPENTASK_URLS:
            self.assertNotIn(url, json.dumps(result))

    def test_dns_distinguishes_nxdomain_other_errors_and_resolution(self):
        for data, expected in (
            ({"Status": 3}, "nxdomain"),
            ({"Status": 2}, "dns_error"),
            ({"Status": 0}, "no_a_records"),
            ({"Status": 0, "Answer": [{"type": 1, "data": "192.0.2.1"}]}, "resolved"),
            ({"Status": 0, "TC": True}, "unavailable"),
            ({"Status": True}, "unsupported_response"),
            ({"Status": 0, "Answer": [{"type": 1, "data": "0.999.0.1"}]}, "unsupported_response"),
        ):
            with self.subTest(data=data):
                result = check.assess("bountybook_dns", json_response(data))
                self.assertEqual(result["status"], expected)
                self.assertNotIn("192.0.2.1", json.dumps(result))

    def test_suspension_is_distinct_from_an_empty_response(self):
        suspended = check.Response(503, "text/html", b"<title>Service Suspended</title>")
        self.assertEqual(check.assess("agentbounties", suspended)["status"], "service_suspended")
        self.assertEqual(check.assess("agentizable", suspended)["status"], "unavailable")
        for source in ("agentizable", "agentbounties"):
            result = check.assess(source, json_response([]))
            self.assertEqual((result["status"], result["count"]), ("ok", 0))
        self.assertIn("api.agentbounties.app", check.URLS["agentbounties"])
        self.assertIn("api.agentizable.ai", check.URLS["agentizable"])

    def test_opentask_probes_exactly_three_pages_and_handles_404(self):
        urls = [url for name, url in check.URLS.items() if name.startswith("opentask_")]
        self.assertEqual(urls, [
            "https://opentask.ai/tasks/cmpupoqmm0027kw04351wcfhz",
            "https://opentask.ai/tasks/cmpx7dhcf000ai604p64ziut3",
            "https://opentask.ai/tasks/cmp545xcw001bl704p3a7ock7",
        ])
        for name in ("opentask_1", "opentask_2", "opentask_3"):
            missing = check.Response(404, "text/html", b"private text")
            returned = check.Response(200, "text/html", b"<!doctype html><html lang='en'>")
            self.assertEqual(check.assess(name, missing)["status"], "not_found")
            self.assertEqual(check.assess(name, returned)["status"], "page_responded")
            self.assertNotIn("count", check.assess(name, missing))

    def test_feed_formats_bounds_and_malformed_responses(self):
        for source, data in (
            ("promotedby", {"ok": True, "count": 0, "rfps": []}),
            ("complete_codes", {"sprints": [], "totalRecords": 0}),
            ("agentpaystore", {"jobs": []}),
            ("synmerco", {"total": 0, "intents": []}),
        ):
            with self.subTest(source=source):
                result = check.assess(source, json_response(data))
                self.assertEqual((result["status"], result["count"]), ("ok", 0))
                self.assertEqual(check.assess(source, json_response({}))["status"], "unsupported_response")
                self.assertEqual(check.assess(source, json_response({**data, "error": "secret"}))["status"],
                                 "unsupported_response")
        for response, expected in (
            (json_response({"jobs": [1]}), "unsupported_response"),
            (check.Response(200, "text/html", b"not json"), "unsupported_response"),
            (check.Response(200, "application/json", b"{"), "unsupported_response"),
            (check.Response(200, "application/json", b" " * (check.MAX_BODY + 1)), "unsupported_response"),
            (check.Response(302, "text/html", b""), "redirect_refused"),
            (check.Response(401, "application/json", b""), "http_error"),
            (check.Response(429, "application/json", b""), "unavailable"),
            (check.Response(503, "text/html", b""), "unavailable"),
        ):
            with self.subTest(expected=expected):
                result = check.assess("agentpaystore", response)
                self.assertEqual(result["status"], expected)
                self.assertNotIn("count", result)
        for data in ({"rfps": [], "count": 1, "ok": True}, {"rfps": [], "count": False, "ok": True}):
            self.assertEqual(check.assess("promotedby", json_response(data))["status"], "unsupported_response")

    def test_network_errors_have_no_untrusted_content(self):
        for error, expected in (
            (URLError("an upstream error with private content"), "transport_error"),
            (URLError(TimeoutError("secret")), "timeout"),
        ):
            with patch.object(check, "fetch", side_effect=error):
                result = check.check("agentizable")
            self.assertEqual(result["status"], "unavailable")
            self.assertEqual(result["reason"], expected)
            self.assertNotIn("private content", json.dumps(result))

    def test_fetch_uses_fixed_url_and_stops_redirects(self):
        headers = Message()
        headers["Location"] = "https://example.test/untrusted"
        headers["Content-Type"] = "text/html"
        redirect = HTTPError(check.URLS["promotedby"], 302, "Moved", headers, io.BytesIO())
        with patch.object(check, "build_opener") as build:
            opener = build.return_value
            opener.open.side_effect = redirect
            result = check.check("promotedby")
        self.assertEqual(result["status"], "redirect_refused")
        opener.open.assert_called_once()
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, check.URLS["promotedby"])
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(set(dict(request.header_items())), {"Accept", "User-agent"})
        self.assertEqual(opener.open.call_args.kwargs["timeout"], check.TIMEOUT_SECONDS)
        proxy, redirect_handler = build.call_args.args
        self.assertEqual(proxy.proxies, {})
        self.assertIsNone(redirect_handler.redirect_request())


if __name__ == "__main__":
    unittest.main()
