#!/usr/bin/env python3
"""Tests for the New Business Leads MCP tools.

The live filings API needs a real key, so the API seam (_api_get)
is stubbed: these tests pin the wrapper's own behavior — which
parameters each tool sends, how counts are extracted, how bad
input is rejected before any call, and that a missing key is an
error, never a silent unauthenticated call. One live check runs
only when FILINGS_API_KEY is set in the environment.

Run: python3 -m unittest discover -s tests -v   (from the repo root)
"""

import asyncio
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))

import mcp_server as srv  # noqa: E402


class StubFetch:
    """Records (path, params, key); answers from a handler."""

    def __init__(self, handler):
        self.calls = []
        self.handler = handler

    def __call__(self, path, params, key):
        self.calls.append((path, dict(params), key))
        return self.handler(path, params)


def page(count=42):
    return lambda path, params: {
        "count": count, "limit": params.get("limit"), "offset": 0,
        "results": [], "scope": {"type": "all"}}


class NewestBusinesses(unittest.TestCase):
    def test_params_pass_through(self):
        stub = StubFetch(page())
        out = srv.newest_businesses_impl("k", state="pa", days=30,
                                         limit=10, fetch=stub)
        self.assertEqual(out["count"], 42)
        path, params, key = stub.calls[0]
        self.assertEqual(path, "/v1/businesses")
        self.assertEqual(params["state"], "PA")
        self.assertEqual(params["age_days"], 30)
        self.assertEqual(params["limit"], 10)
        self.assertEqual(key, "k")

    def test_defaults_all_states_90_days(self):
        stub = StubFetch(page())
        srv.newest_businesses_impl("k", fetch=stub)
        _, params, _ = stub.calls[0]
        self.assertIsNone(params["state"])
        self.assertEqual(params["age_days"], 90)

    def test_bad_state_rejected_before_any_call(self):
        stub = StubFetch(page())
        out = srv.newest_businesses_impl("k", state="TX", fetch=stub)
        self.assertEqual(out["error"], "bad_state")
        self.assertEqual(out["valid_states"], srv.STATES)
        self.assertEqual(stub.calls, [])

    def test_bad_days_rejected(self):
        out = srv.newest_businesses_impl("k", days=0,
                                         fetch=StubFetch(page()))
        self.assertEqual(out["error"], "bad_days")

    def test_limit_clamped_to_api_page_max(self):
        stub = StubFetch(page())
        srv.newest_businesses_impl("k", limit=999, fetch=stub)
        self.assertEqual(stub.calls[0][1]["limit"], 100)


class IndustryAndNeed(unittest.TestCase):
    def test_industry_sends_category(self):
        stub = StubFetch(page())
        srv.businesses_by_industry_impl(
            "k", state="NY", category="Food-and-Dining", days=14,
            fetch=stub)
        _, params, _ = stub.calls[0]
        self.assertEqual(params["category"], "food-and-dining")
        self.assertEqual(params["age_days"], 14)
        self.assertEqual(params["state"], "NY")

    def test_industry_requires_category(self):
        stub = StubFetch(page())
        out = srv.businesses_by_industry_impl("k", fetch=stub)
        self.assertEqual(out["error"], "bad_category")
        self.assertEqual(stub.calls, [])

    def test_industry_without_days_sends_no_age_filter(self):
        stub = StubFetch(page())
        srv.businesses_by_industry_impl("k", category="tools",
                                        fetch=stub)
        self.assertIsNone(stub.calls[0][1]["age_days"])

    def test_need_sends_need_slug(self):
        stub = StubFetch(page())
        srv.businesses_by_need_impl(
            "k", need="likely-hiring-cdl-drivers", fetch=stub)
        self.assertEqual(stub.calls[0][1]["need"],
                         "likely-hiring-cdl-drivers")

    def test_need_required(self):
        out = srv.businesses_by_need_impl("k", fetch=StubFetch(page()))
        self.assertEqual(out["error"], "bad_need")


class Count(unittest.TestCase):
    def test_count_extracted_with_one_light_call(self):
        stub = StubFetch(page(count=1234))
        out = srv.new_business_count_impl("k", state="CT", days=7,
                                          fetch=stub)
        self.assertEqual(out, {"count": 1234, "state": "CT",
                               "days": 7})
        self.assertEqual(stub.calls[0][1]["limit"], 1)

    def test_count_propagates_api_error(self):
        stub = StubFetch(lambda p, q: {"error": "invalid_or_missing_api_key"})
        out = srv.new_business_count_impl("k", fetch=stub)
        self.assertEqual(out["error"], "invalid_or_missing_api_key")


class KeyHandling(unittest.TestCase):
    def test_missing_key_is_an_error(self):
        saved = os.environ.pop("FILINGS_API_KEY", None)
        try:
            key, err = srv._require_key(None)
        finally:
            if saved is not None:
                os.environ["FILINGS_API_KEY"] = saved
        self.assertIsNone(key)
        self.assertEqual(err["error"], "missing_api_key")

    def test_env_key_accepted(self):
        saved = os.environ.get("FILINGS_API_KEY")
        os.environ["FILINGS_API_KEY"] = "test-key"
        try:
            key, err = srv._require_key(None)
        finally:
            if saved is None:
                os.environ.pop("FILINGS_API_KEY", None)
            else:
                os.environ["FILINGS_API_KEY"] = saved
        self.assertEqual(key, "test-key")
        self.assertIsNone(err)


class Registry(unittest.TestCase):
    def test_four_tools_registered(self):
        tools = asyncio.run(srv.mcp.list_tools())
        self.assertEqual(sorted(t.name for t in tools),
                         ["businesses_by_industry",
                          "businesses_by_need", "new_business_count",
                          "newest_businesses"])


@unittest.skipUnless(os.environ.get("FILINGS_API_KEY"),
                     "no live key in the environment")
class LiveApi(unittest.TestCase):
    def test_live_count_call(self):
        out = srv.new_business_count_impl(
            os.environ["FILINGS_API_KEY"], state="LA", days=3650)
        self.assertNotIn("error", out)
        self.assertGreater(out["count"], 0)


if __name__ == "__main__":
    unittest.main()
