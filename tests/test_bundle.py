#!/usr/bin/env python3
"""Offline tests for the n8n workflow, GitHub Action runner and published bundle."""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT / "workflows" / "harvard-dataverse-dataset-monitor.json"
ACTOR_URL = "https://apify.com/benthepythondev/harvard-dataverse-datasets-scraper"
RUNNER_PATH = ROOT / "scripts" / "run_harvard_dataverse.py"


def load_runner():
    spec = importlib.util.spec_from_file_location("run_harvard_dataverse", RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class WorkflowBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.nodes = {node["name"]: node for node in cls.workflow["nodes"] if node["type"] != "n8n-nodes-base.stickyNote"}
        cls.runner = load_runner()

    def test_workflow_shape(self):
        self.assertEqual(
            self.workflow["name"],
            "Monitor Harvard Dataverse datasets with Slack and Sheets",
        )
        self.assertFalse(self.workflow["active"])
        self.assertEqual(self.workflow["settings"]["executionOrder"], "v1")
        expected = {
            "Daily schedule",
            "Set monitor settings",
            "Split search queries",
            "Run Harvard Dataverse Scraper",
            "Detect dataset changes",
            "Send Slack digest",
            "Split dataset rows",
            "Append to Google Sheets",
        }
        self.assertTrue(expected.issubset(self.nodes))
        self.assertEqual(
            self.workflow["connections"]["Daily schedule"]["main"][0][0]["node"],
            "Set monitor settings",
        )
        self.assertEqual(
            self.workflow["connections"]["Set monitor settings"]["main"][0][0]["node"],
            "Split search queries",
        )
        self.assertEqual(
            self.workflow["connections"]["Split search queries"]["main"][0][0]["node"],
            "Run Harvard Dataverse Scraper",
        )
        self.assertEqual(
            self.workflow["connections"]["Run Harvard Dataverse Scraper"]["main"][0][0]["node"],
            "Detect dataset changes",
        )
        targets = [
            row["node"]
            for row in self.workflow["connections"]["Detect dataset changes"]["main"][0]
        ]
        self.assertEqual(targets, ["Send Slack digest", "Split dataset rows"])
        self.assertEqual(
            self.workflow["connections"]["Split dataset rows"]["main"][0][0]["node"],
            "Append to Google Sheets",
        )

    def test_notes_and_no_embedded_credentials(self):
        notes = [node for node in self.workflow["nodes"] if node["type"] == "n8n-nodes-base.stickyNote"]
        self.assertGreaterEqual(len(notes), 5)
        all_text = json.dumps(self.workflow)
        self.assertIn(ACTOR_URL, all_text)
        self.assertNotIn('"credentials"', all_text)
        self.assertNotIn("apify_api_", all_text)
        self.assertIn("Authorization: Bearer YOUR_APIFY_TOKEN", all_text)
        for node in self.workflow["nodes"]:
            self.assertIn("position", node)
            self.assertIn("typeVersion", node)

    def test_set_node_matches_actor_inputs(self):
        assignments = {
            row["name"]: row
            for row in self.nodes["Set monitor settings"]["parameters"]["assignments"]["assignments"]
        }
        expected = {
            "queries": "string",
            "maxResults": "number",
            "subjectFilter": "string",
            "excludeKeyword": "string",
            "stateDays": "number",
            "slackWebhookUrl": "string",
        }
        for name, value_type in expected.items():
            self.assertIn(name, assignments)
            self.assertEqual(assignments[name]["type"], value_type)

    def test_split_node_reads_settings(self):
        code = self.nodes["Split search queries"]["parameters"]["jsCode"]
        for needle in ("Set monitor settings", "queries", "maxResults", "slackWebhookUrl", "At most 20", "120 characters"):
            self.assertIn(needle, code)

    def test_http_node_maps_inputs_to_actor(self):
        params = self.nodes["Run Harvard Dataverse Scraper"]["parameters"]
        self.assertEqual(
            params["url"],
            "https://api.apify.com/v2/acts/benthepythondev~harvard-dataverse-datasets-scraper/run-sync-get-dataset-items?timeout=300&format=json&clean=true",
        )
        self.assertEqual(params["method"], "POST")
        self.assertEqual(params["authentication"], "genericCredentialType")
        self.assertEqual(params["genericAuthType"], "httpHeaderAuth")
        self.assertTrue(params["options"]["response"]["response"]["neverError"])
        self.assertTrue(params["options"]["response"]["response"]["fullResponse"])
        self.assertEqual(params["options"]["response"]["response"]["responseFormat"], "json")
        body = params["body"]
        self.assertTrue(body.startswith("={{ JSON.stringify("))
        for field in ("query", "maxResults"):
            self.assertIn(field, body)

    def test_code_node_harness(self):
        proc = subprocess.run(
            ["node", str(ROOT / "tests" / "workflow_code_harness.mjs")],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertIn("all checks passed", proc.stdout)

    def test_runner_build_and_parse(self):
        payload = self.runner.build_input(
            queries="climate, public health\nclimate",
            max_results=25,
        )
        self.assertEqual(payload["queries"], ["climate", "public health"])
        self.assertEqual(
            payload["requests"],
            [
                {"query": "climate", "maxResults": 25},
                {"query": "public health", "maxResults": 25},
            ],
        )
        for bad in (
            {"queries": "", "max_results": 10},
            {"queries": " , \n ", "max_results": 10},
            {"queries": "a" * 121, "max_results": 10},
            {"queries": ", ".join(f"q{i}" for i in range(21)), "max_results": 10},
            {"queries": "climate", "max_results": 0},
            {"queries": "climate", "max_results": 1001},
            {"queries": "climate", "max_results": "many"},
        ):
            with self.assertRaises(ValueError):
                self.runner.build_input(**bad)

        filters = self.runner.build_filters(
            subject_filter="Medicine, earth,\nmedicine",
            exclude_keyword="survey",
            state_days=30,
        )
        self.assertEqual(filters["subject_terms"], ["medicine", "earth"])
        self.assertEqual(filters["exclude_terms"], ["survey"])
        self.assertEqual(filters["state_days"], 30)
        for bad in (
            {"subject_filter": "a" * 81},
            {"exclude_keyword": ", ".join(f"t{i}" for i in range(21))},
            {"state_days": 0},
            {"state_days": 3651},
            {"state_days": True},
        ):
            with self.assertRaises(ValueError):
                self.runner.build_filters(**bad)

        sample = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        rows = self.runner.parse_datasets(
            sample
            + [
                {"status": "no_results"},
                {"error": {"type": "run-failed"}},
                {"description": "missing identity"},
                dict(sample[0]),
            ],
            query="climate",
        )
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]["global_id"], "doi:10.7910/DVN/DUWBBU")
        self.assertEqual(rows[0]["doi"], "10.7910/DVN/DUWBBU")
        self.assertEqual(rows[0]["authors_text"], "; ".join(rows[0]["authors"]))
        self.assertEqual(rows[0]["subjects_text"], ", ".join(rows[0]["subjects"]))
        self.assertTrue(rows[0]["citation"])
        self.assertNotIn("<", rows[0]["citation"])
        self.assertEqual(rows[0]["published_date"], "2025-06-16")
        self.assertEqual(rows[0]["search"], "climate")
        wrapped = self.runner.parse_datasets({"data": rows}, query="climate")
        self.assertEqual(len(wrapped), 5)
        single = self.runner.parse_datasets(rows[0], query="climate")
        self.assertEqual(len(single), 1)
        filtered = self.runner.parse_datasets(sample, query="climate", subject_filter="Medicine")
        self.assertEqual([row["name"] for row in filtered], ["Exploring Climate and Health Pathways in the INSPIRE Network"])
        excluded = self.runner.parse_datasets(sample, query="climate", exclude_keyword="replication data")
        self.assertEqual(len(excluded), 2)
        self.assertNotIn("Replication", " ".join(row["name"] for row in excluded))

    def test_runner_detect_changes_and_digest(self):
        sample = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        rows = self.runner.parse_datasets(sample, query="climate")
        at = "2026-12-17T10:00:00+00:00"
        changes, state = self.runner.detect_changes(rows, {}, observed_at=at)
        self.assertEqual(len(changes), 5)
        self.assertEqual(changes[0]["global_id"], "doi:10.7910/DVN/DUWBBU")
        self.assertEqual(changes[0]["change_type"], "new")
        self.assertEqual(changes[0]["first_seen"], at)
        self.assertEqual(state["climate||doi:10.7910/DVN/DUWBBU"]["first_seen"], at)
        digest = self.runner.format_digest(changes)
        self.assertIn("Harvard Dataverse dataset monitor: 5 new", digest)
        self.assertIn("1. Climatic characterization of the sites in Argentina", digest)
        self.assertIn("query climate", digest)
        self.assertIn("published 2025-06-16", digest)
        self.assertIn(ACTOR_URL, digest)
        self.assertEqual(self.runner.format_digest([]), "Harvard Dataverse dataset monitor: no changes")

        later = "2026-12-18T10:00:00+00:00"
        no_changes, state = self.runner.detect_changes(rows, state, observed_at=later)
        self.assertEqual(no_changes, [])
        self.assertEqual(state["climate||doi:10.7910/DVN/DUWBBU"]["last_seen"], later)
        self.assertEqual(state["climate||doi:10.7910/DVN/DUWBBU"]["first_seen"], at)

        edited_rows = [dict(rows[0], description="Revised description for the climate monitor.")] + rows[1:]
        changes, state = self.runner.detect_changes(edited_rows, state, observed_at="2026-12-19T10:00:00+00:00")
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["change_type"], "updated")
        self.assertEqual(changes[0]["changed_fields"], ["description"])
        self.assertEqual(changes[0]["previous"]["description"], rows[0]["description"])
        digest = self.runner.format_digest(changes)
        self.assertIn("Harvard Dataverse dataset monitor: 1 updated", digest)
        self.assertIn("1. Climatic characterization of the sites in Argentina", digest)
        self.assertIn("(updated: description)", digest)

        subject_rows = [dict(edited_rows[0], subjects=["Earth and Environmental Sciences", "Climate"])] + edited_rows[1:]
        changes, state = self.runner.detect_changes(subject_rows, state, observed_at="2026-12-20T10:00:00+00:00")
        self.assertEqual(changes[0]["changed_fields"], ["subjects"])
        self.assertIn("updated: subjects", self.runner.format_digest(changes))

        author_rows = [dict(subject_rows[0], authors=subject_rows[0]["authors"] + ["New Contributor"])] + subject_rows[1:]
        changes, state = self.runner.detect_changes(author_rows, state, observed_at="2026-12-21T10:00:00+00:00")
        self.assertEqual(changes[0]["changed_fields"], ["authors"])

        title_rows = [dict(author_rows[0], name="Renamed dataset title")] + author_rows[1:]
        changes, state = self.runner.detect_changes(title_rows, state, observed_at="2026-12-22T10:00:00+00:00")
        self.assertEqual(changes[0]["changed_fields"], ["name"])

        date_rows = [dict(title_rows[0], published_at="2026-01-01T00:00:00Z")] + title_rows[1:]
        changes, state = self.runner.detect_changes(date_rows, state, observed_at="2026-12-23T10:00:00+00:00")
        self.assertEqual(changes[0]["changed_fields"], ["published_at"])

        duplicate_changes, _ = self.runner.detect_changes([rows[0], rows[0]], {}, observed_at=at)
        self.assertEqual(len(duplicate_changes), 1)
        self.assertEqual(self.runner.detect_changes([{"status": "no_results"}], {})[0], [])
        self.assertEqual(self.runner.detect_changes([{"description": "No identity"}], {})[0], [])

        stale_state = {
            **state,
            "old||doi:10.7910/DVN/OLD": {
                "global_id": "doi:10.7910/DVN/OLD",
                "name": "Old",
                "search": "old",
                "last_seen": "2026-01-01T00:00:00+00:00",
            },
        }
        _, pruned = self.runner.detect_changes(rows, stale_state, observed_at="2026-06-01T10:00:00+00:00")
        self.assertNotIn("old||doi:10.7910/DVN/OLD", pruned)

    def test_cli_dry_run(self):
        proc = subprocess.run(
            [
                sys.executable, str(RUNNER_PATH), "--dry-run",
                "--queries", "climate, public health",
                "--max-results", "15",
                "--subject-filter", "Medicine",
                "--exclude-keyword", "survey",
                "--state-days", "30",
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(
            data["requests"],
            [
                {"query": "climate", "maxResults": 15},
                {"query": "public health", "maxResults": 15},
            ],
        )
        self.assertEqual(data["filters"]["subject_terms"], ["medicine"])
        self.assertEqual(data["filters"]["exclude_terms"], ["survey"])
        self.assertEqual(data["filters"]["state_days"], 30)

    def _serve(self, handler_cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server

    def test_cli_against_mock_apify_endpoint(self):
        captured = []
        source_rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                captured.append({
                    "path": self.path,
                    "auth": self.headers.get("Authorization"),
                    "probe": self.headers.get("X-IE-Probe"),
                    "body": body,
                })
                rows = [
                    {**row, "search": body.get("query", row.get("search"))}
                    for row in source_rows[: body.get("maxResults", 2)]
                ]
                payload = json.dumps(rows).encode("utf-8")
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = pathlib.Path(tmp) / "datasets.json"
                gh_path = pathlib.Path(tmp) / "github-output.txt"
                state_path = pathlib.Path(tmp) / "state.json"
                env = {k: v for k, v in os.environ.items() if k != "APIFY_TOKEN"}
                args = [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                    "--queries", "climate, public health",
                    "--max-results", "2",
                    "--state-file", str(state_path),
                    "--output", str(out_path),
                    "--github-output", str(gh_path),
                    "--probe",
                ]
                proc = subprocess.run(
                    args, cwd=ROOT, text=True, capture_output=True, timeout=60, env=env,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(len(captured), 2)
                self.assertEqual(captured[0]["auth"], "Bearer test-token")
                self.assertEqual(captured[0]["probe"], "1")
                self.assertIn("timeout=300", captured[0]["path"])
                self.assertEqual(captured[0]["body"], {"query": "climate", "maxResults": 2})
                self.assertEqual(captured[1]["body"], {"query": "public health", "maxResults": 2})
                written = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual(len(written), 4)
                self.assertEqual({row["search"] for row in written}, {"climate", "public health"})
                self.assertEqual(written[0]["global_id"], "doi:10.7910/DVN/DUWBBU")
                gh_text = gh_path.read_text(encoding="utf-8")
                self.assertIn("count=4", gh_text)
                self.assertIn("new_count=4", gh_text)
                self.assertIn("updated_count=0", gh_text)
                self.assertIn("HARVARD_DATAVERSE_EOF", gh_text)
                state = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertEqual(len(state), 4)

                gh_path2 = pathlib.Path(tmp) / "github-output-2.txt"
                out_path2 = pathlib.Path(tmp) / "datasets-2.json"
                proc = subprocess.run(
                    [
                        sys.executable, str(RUNNER_PATH),
                        "--token", "test-token",
                        "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                        "--queries", "climate, public health",
                        "--max-results", "2",
                        "--state-file", str(state_path),
                        "--output", str(out_path2),
                        "--github-output", str(gh_path2),
                        "--probe",
                    ],
                    cwd=ROOT, text=True, capture_output=True, timeout=60, env=env,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn("Harvard Dataverse dataset monitor: no changes", proc.stdout)
                gh_text2 = gh_path2.read_text(encoding="utf-8")
                self.assertIn("count=0", gh_text2)
                self.assertEqual(len(json.loads(state_path.read_text(encoding="utf-8"))), 4)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_treats_empty_run_as_no_rows(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = json.dumps({
                    "error": {
                        "type": "run-failed",
                        "message": "Actor run did not succeed (run ID: pMWbOezFDcpmiY3dK, status: FAILED).",
                    }
                }).encode("utf-8")
                self.send_response(400)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = pathlib.Path(tmp) / "datasets.json"
                proc = subprocess.run(
                    [
                        sys.executable, str(RUNNER_PATH),
                        "--token", "test-token",
                        "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                        "--queries", "zzqqxxnonexistenttopic",
                        "--output", str(out_path),
                    ],
                    cwd=ROOT, text=True, capture_output=True, timeout=60,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(json.loads(out_path.read_text(encoding="utf-8")), [])
                self.assertIn("no matching datasets", proc.stderr)
                self.assertIn("no changes", proc.stdout)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_reports_http_failure(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = b'{"error":{"message":"actor failed"}}'
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            proc = subprocess.run(
                [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                ],
                cwd=ROOT,
                text=True,
                capture_output=True,
                timeout=60,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("HTTP 500", proc.stderr)
        finally:
            server.shutdown()
            server.server_close()

    def test_committed_real_run_and_snapshot(self):
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 5)
        required = {"global_id", "name", "description", "authors", "published_at", "subjects", "citation_html", "dataset_url", "source", "scraped_at"}
        for row in rows:
            self.assertTrue(required.issubset(row), required - set(row))
        self.assertEqual(rows[0]["global_id"], "doi:10.7910/DVN/DUWBBU")
        snapshot = json.loads((ROOT / "data" / "actor.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["actor"], "benthepythondev/harvard-dataverse-datasets-scraper")
        self.assertEqual(snapshot["actor_id"], "qfimE1rR8XVwngdni")
        events = {event["event"]: event["price_usd"] for event in snapshot["pricing_events"]}
        self.assertEqual(events["apify-actor-start"], 5e-05)
        self.assertEqual(events["apify-default-dataset-item"], 0.002)

    def test_docs_and_metadata(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for needle in ("Quick start in n8n", "GitHub Action", "## FAQ", ACTOR_URL, "Data source and terms", "## Cost"):
            self.assertIn(needle, readme)
        self.assertNotIn("—", readme)
        self.assertNotIn("–", readme)
        listing = (ROOT / "docs" / "listing-research.md").read_text(encoding="utf-8")
        for needle in ("# Listing research:", "## Search terms", "## Rivals", "## Feature baseline", "## AI search (GEO/AEO)"):
            self.assertIn(needle, listing)
        plan = (ROOT / "docs" / "launch-plan.md").read_text(encoding="utf-8")
        for needle in ("# Launch week:", "## Day 1", "## Measure"):
            self.assertIn(needle, plan)
        self.assertIn(ACTOR_URL, (ROOT / "llms.txt").read_text(encoding="utf-8"))
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        for needle in ("using: composite", "apify_token", "github.action_path", "state_file", "subject_filter"):
            self.assertIn(needle, action)
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts or "tests" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore").lower()
            for bad in ("stripe.com", "gumroad.com", "rapidapi.com", "paypal.com", "lemonsqueezy", "apify_api_", "buy.stripe"):
                self.assertNotIn(bad, text, f"{bad} found in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
