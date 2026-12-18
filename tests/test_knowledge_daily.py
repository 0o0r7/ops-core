import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from flopops import knowledge_daily as collector

START = collector.LOWER
END = "2026-09-15T00:00:00Z"


def post(key="101", conversation="99"):
    return {"id": key, "conversation_id": conversation, "created_at": "2026-09-02T00:00:00Z",
            "text": "Faucet release", "referenced_tweets": [{"id": "99"}],
            "public_metrics": {"like_count": 13}}


class KnowledgeCollectorTests(unittest.TestCase):
    def test_x_without_token_or_budget_never_calls_api(self):
        client = Mock()
        for token, enabled, reason in [(False, True, "missing_token"),
                                       (True, False, "disabled_no_cost_approval")]:
            rows, coverage = collector.collect_x(client, token, enabled, START, END, END)
            self.assertEqual(rows, [])
            self.assertEqual(coverage["archive"]["status"], "unavailable")
            self.assertEqual(coverage["archive"]["failure"], reason)
        client.records.assert_not_called()

    def test_x_pagination_and_cursor_not_serialized(self):
        client = Mock()
        client.records.side_effect = [
            {"data": [post()], "meta": {"next_token": "provider-cursor"}},
            {"data": [post("102")], "meta": {}},
        ]
        rows, status = collector.x_pages(client, "from:flop_labs", START, END)
        self.assertEqual(status["status"], "complete")
        self.assertEqual(len(rows), 2)
        self.assertEqual(client.records.call_args.args[1]["next_token"], "provider-cursor")
        self.assertNotIn("provider-cursor", json.dumps([rows, status]))

    def test_x_cap_and_api_errors_are_not_complete(self):
        client = Mock()
        client.records.return_value = {"data": [post()], "meta": {"next_token": "one"}}
        rows, status = collector.x_pages(client, "from:flop_labs", START, END, page_cap=1)
        self.assertEqual(len(rows), 1)
        self.assertEqual(status, {"status": "partial", "failure": "page_cap"})
        client.records.return_value = {"data": [post()], "meta": {}, "errors": [{"detail": "sensitive"}]}
        _, status = collector.x_pages(client, "from:flop_labs", START, END)
        self.assertEqual(status, {"status": "partial", "failure": "api_errors"})

    def test_credential_and_http_error_body_are_not_saved(self):
        client = Mock()
        client.records.side_effect = collector.HTTPClientError("fake credential", status=429, retry_after_seconds=60)
        rows, status = collector.x_pages(client, "from:flop_labs", START, END)
        self.assertEqual(rows, [])
        self.assertEqual(status["http_status"], 429)
        self.assertEqual(status["retry_after_seconds"], 60)
        self.assertNotIn("fake credential", json.dumps(status))

    def test_x_dedup_labels_grouping_and_evidence(self):
        client = Mock()
        client.records.side_effect = [
            {"data": [post(), post()], "meta": {}},
            {"data": [post()], "meta": {}},
            {"data": [], "meta": {}},
            {"data": [post("102")], "meta": {}},
        ]
        rows, coverage = collector.collect_x(client, True, True, START, END, END)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["categories"], ["inbound", "outbound"])
        self.assertEqual(rows[0]["retrieval_source"], "official_x_api")
        self.assertEqual(rows[0]["evidence_status"], "PASS")
        self.assertNotIn("Faucet release", json.dumps(rows))
        self.assertEqual(len(collector.groups(rows)["99"]["source_urls"]), 2)
        self.assertEqual(coverage["thread:99"]["query"], "conversation_id:99")
        self.assertEqual(collector.evidence("x_reader", "UNKNOWN")["evidence_status"], "UNKNOWN")
        self.assertEqual(collector.evidence("x_post_reader", "PASS")["confidence"], "unofficial_mirror")
        self.assertEqual(collector.evidence("hosted_x_mcp", "PARTIAL")["confidence"], "first_party_retrieval")
        self.assertRaises(ValueError, collector.evidence, "x_reader", "approved")

    def test_recent_timeline_uses_official_lookup_and_sanitizes_rows(self):
        client = Mock()
        client.records.side_effect = [
            {"data": {"id": "123", "username": "flop_labs"}},
            {"data": [post()], "meta": {"next_token": "private-cursor"}},
        ]
        rows, status = collector.collect_x_recent(client, END)
        self.assertEqual(client.records.call_args_list[0].args[0], collector.X_USER)
        self.assertEqual(client.records.call_args_list[1].args[0], collector.X_USERS + "/123/tweets")
        self.assertEqual(status["status"], "partial")
        self.assertEqual(rows[0]["categories"], ["outbound_recent"])
        self.assertNotIn("Faucet release", json.dumps([rows, status]))
        self.assertNotIn("private-cursor", json.dumps([rows, status]))

    def test_recent_timeline_does_not_save_http_error_body(self):
        client = Mock()
        client.records.side_effect = collector.HTTPClientError("secret or response body", status=403)
        rows, status = collector.collect_x_recent(client, END)
        self.assertEqual(rows, [])
        self.assertEqual(status["http_status"], 403)
        self.assertEqual(client.records.call_count, 1)
        self.assertNotIn("secret or response body", json.dumps(status))

    def test_github_pagination_keeps_rows_on_later_failure(self):
        client = Mock()
        client.records.side_effect = [[{"id": 1}], collector.HTTPClientError("timeout")]
        rows, status = collector.github_pages(client, collector.GH + "/issues", {}, size=1)
        self.assertEqual(rows, [{"id": 1}])
        self.assertEqual(status, {"status": "partial", "failure": "timeout"})

    def test_github_commit_issue_pr_and_comment_are_distinct(self):
        date = "2026-09-02T00:00:00Z"
        comment = {"id": 20, "created_at": date, "issue_url": collector.GH + "/issues/9",
                   "author_association": "CONTRIBUTOR", "body": "testnet"}
        issue = {"id": 19, "number": 9, "created_at": date}
        pull = {"id": 25, "number": 10, "created_at": date, "pull_request": {}}
        commit = {"sha": "a" * 40, "commit": {"committer": {"date": date}}}
        release = {"id": 7, "published_at": date, "tag_name": "python-sdk/v0.7.2"}
        client = Mock()
        client.records.side_effect = [[release], [commit], [issue, pull, pull], [comment], []]
        rows, _ = collector.collect_github(client, START, END)
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]["source_url"], collector.WEB + "/releases/tag/python-sdk/v0.7.2")
        self.assertTrue(rows[-1]["source_url"].endswith("/issues/9#issuecomment20"))
        self.assertEqual(rows[-1]["role"], "community_or_unverified")
        self.assertIn("pull_request", {r["kind"] for r in rows})
        self.assertEqual(next(r for r in rows if r["kind"] == "commit")["revision"], "a" * 40)

    def test_offline_entrypoint_sanitized_utc_snapshots(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "X_BEARER_TOKEN": "fake test credential",
        }, clear=True), patch.object(collector, "now_utc", return_value=END), \
             patch.object(collector, "request") as transport, \
             patch("sys.argv", ["knowledge_daily.py", "--output", directory, "--offline"]), \
             contextlib.redirect_stdout(io.StringIO()) as stdout:
            collector.main()
            transport.assert_not_called()
            names = sorted(p.name for p in Path(directory).iterdir())
            self.assertEqual(names, ["2026-09-15T000000Z.json", "2026-09-15T000000Z.md"])
            self.assertNotIn("fake test credential", stdout.getvalue())
            for name in names:
                text = (Path(directory) / name).read_text()
                self.assertIn("offline_mode", text)
                self.assertNotIn("fake test credential", text)

    def test_archive_checkpoint_never_advances_on_partial_window(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            snapshot = {"schema": "flop.evidence.snapshot.v2", "lower_bound": START,
                        "x_window_start": START, "x_window_end": END, "x_window_complete": False}
            (out / "a.json").write_text(json.dumps(snapshot))
            self.assertEqual(collector.history(out, START)[1], START)
            (out / "b.json").write_text(json.dumps({**snapshot, "x_window_complete": True}))
            self.assertEqual(collector.history(out, START)[1], END)


if __name__ == "__main__":
    unittest.main()
