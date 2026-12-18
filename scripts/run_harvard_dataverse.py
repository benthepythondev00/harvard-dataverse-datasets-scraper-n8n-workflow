#!/usr/bin/env python3
"""Run the Harvard Dataverse Scraper Apify Actor and save new or changed datasets plus a digest.

Standard library only. Used by the GitHub Action and usable as a CLI.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

DEFAULT_ENDPOINT = (
    "https://api.apify.com/v2/acts/"
    "benthepythondev~harvard-dataverse-datasets-scraper/run-sync-get-dataset-items"
)
ACTOR_URL = "https://apify.com/benthepythondev/harvard-dataverse-datasets-scraper"
DEFAULT_QUERIES = "climate, public health"
DEFAULT_MAX_RESULTS = 10
DEFAULT_STATE_DAYS = 90
MAX_QUERIES = 20
MAX_QUERY_LENGTH = 120
MAX_TERMS = 20
MAX_TERM_LENGTH = 80
CHANGE_FIELDS = ("name", "description", "authors", "published_at", "subjects")
LIST_FIELDS = ("authors", "subjects")


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be an integer, got {raw!r}") from exc


def clean(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def as_list(value: object) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [item for item in (clean(entry) for entry in value) if item]


def split_terms(value: object, *, label: str) -> list[str]:
    if isinstance(value, (list, tuple)):
        parts = [clean(item) for item in value]
    else:
        parts = [part.strip() for part in str(value or "").replace("\n", ",").split(",")]
    terms: list[str] = []
    seen: set[str] = set()
    for part in parts:
        if not part:
            continue
        if len(part) > MAX_TERM_LENGTH:
            raise ValueError(f"each {label} term must be {MAX_TERM_LENGTH} characters or fewer")
        key = part.lower()
        if key in seen:
            continue
        seen.add(key)
        terms.append(part.lower())
    if len(terms) > MAX_TERMS:
        raise ValueError(f"{label} accepts at most {MAX_TERMS} terms per run")
    return terms


def parse_queries(value: object) -> list[str]:
    if isinstance(value, str):
        parts = value.replace("\n", ",").split(",")
    elif isinstance(value, (list, tuple)):
        parts = list(value)
    else:
        raise ValueError("queries must be a comma-separated string or a list")
    queries: list[str] = []
    seen: set[str] = set()
    for part in parts:
        query = clean(part)
        if not query or query in seen:
            continue
        if len(query) > MAX_QUERY_LENGTH:
            raise ValueError(f"each query must be {MAX_QUERY_LENGTH} characters or fewer")
        seen.add(query)
        queries.append(query)
    if not queries:
        raise ValueError("at least one search query is required")
    if len(queries) > MAX_QUERIES:
        raise ValueError(f"at most {MAX_QUERIES} search queries per run")
    return queries


def build_input(
    *,
    queries: object = DEFAULT_QUERIES,
    max_results: object = DEFAULT_MAX_RESULTS,
) -> dict:
    query_list = parse_queries(queries)
    if isinstance(max_results, bool):
        raise ValueError("max_results must be an integer between 1 and 1000")
    try:
        limit = int(max_results)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_results must be an integer between 1 and 1000") from exc
    if not 1 <= limit <= 1000:
        raise ValueError("max_results must be between 1 and 1000")
    return {
        "queries": query_list,
        "maxResults": limit,
        "requests": [{"query": query, "maxResults": limit} for query in query_list],
    }


def build_filters(
    *,
    subject_filter: object = "",
    exclude_keyword: object = "",
    state_days: object = DEFAULT_STATE_DAYS,
) -> dict:
    subjects = split_terms(subject_filter, label="subject_filter")
    excludes = split_terms(exclude_keyword, label="exclude_keyword")
    if isinstance(state_days, bool):
        raise ValueError("state_days must be an integer between 1 and 3650")
    try:
        days = int(state_days)
    except (TypeError, ValueError) as exc:
        raise ValueError("state_days must be an integer between 1 and 3650") from exc
    if not 1 <= days <= 3650:
        raise ValueError("state_days must be between 1 and 3650")
    return {
        "subject_terms": subjects,
        "exclude_terms": excludes,
        "state_days": days,
    }


def strip_html(value: object) -> str:
    text = clean(value)
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return " ".join(text.split())


def normalize_row(row: dict, query: str = "") -> dict:
    authors = as_list(row.get("authors"))
    subjects = as_list(row.get("subjects"))
    global_id = clean(row.get("global_id") or row.get("identifier"))
    dataset_url = clean(row.get("dataset_url") or row.get("url"))
    published_at = clean(row.get("published_at") or row.get("publishedAt"))
    citation_html = clean(row.get("citation_html") or row.get("citationHtml"))
    doi = global_id[4:] if global_id.lower().startswith("doi:") else clean(row.get("doi"))
    return {
        "global_id": global_id,
        "doi": doi,
        "name": clean(row.get("name") or row.get("title")),
        "description": clean(row.get("description")),
        "authors": authors,
        "authors_text": "; ".join(authors),
        "published_at": published_at,
        "published_date": published_at[:10] if re.match(r"^\d{4}-\d{2}-\d{2}", published_at) else "",
        "subjects": subjects,
        "subjects_text": ", ".join(subjects),
        "citation_html": citation_html,
        "citation": strip_html(citation_html),
        "dataset_url": dataset_url,
        "source": clean(row.get("source")) or "Harvard Dataverse",
        "scraped_at": clean(row.get("scraped_at")),
        "search": clean(row.get("search")) or clean(query),
    }


def dataset_key(row: dict) -> str:
    identity = clean(row.get("global_id") or row.get("dataset_url") or row.get("name"))
    return f"{clean(row.get('search'))}||{identity}"


def passes_filters(row: dict, subject_terms: list[str], exclude_terms: list[str]) -> bool:
    if subject_terms:
        haystack = " ".join(as_list(row.get("subjects"))).lower()
        if not any(term in haystack for term in subject_terms):
            return False
    if exclude_terms:
        haystack = " ".join([
            clean(row.get("name")),
            clean(row.get("description")),
            " ".join(as_list(row.get("subjects"))),
            " ".join(as_list(row.get("authors"))),
        ]).lower()
        if any(term in haystack for term in exclude_terms):
            return False
    return True


def parse_datasets(
    response: object,
    query: str = "",
    subject_filter: object = "",
    exclude_keyword: object = "",
) -> list[dict]:
    """Accept the dataset JSON array, a single item, or a wrapped data object."""
    rows: object = response
    if isinstance(response, dict) and isinstance(response.get("data"), list):
        rows = response["data"]
    if isinstance(response, dict) and isinstance(response.get("items"), list):
        rows = response["items"]
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list):
        return []
    subject_terms = split_terms(subject_filter, label="subject_filter")
    exclude_terms = split_terms(exclude_keyword, label="exclude_keyword")
    out: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or row.get("status") == "no_results" or row.get("error"):
            continue
        dataset = normalize_row(row, query)
        if not (dataset["global_id"] or dataset["dataset_url"] or dataset["name"]):
            continue
        key = dataset_key(dataset)
        if key in seen:
            continue
        if not passes_filters(dataset, subject_terms, exclude_terms):
            continue
        seen.add(key)
        out.append(dataset)
    out.sort(key=lambda row: (
        _published_sort_text(row["published_at"]),
        row["name"].lower(),
        row["search"].lower(),
    ), reverse=False)
    return out


def _published_sort_text(value: object) -> str:
    """Invert the date text so plain ascending sort puts newer publication dates first."""
    text = clean(value)
    if not text:
        return "\uffff"
    digits = "".join(ch for ch in text[:10] if ch.isdigit())
    if len(digits) != 8:
        return "\ufeff" + text
    return "".join(str(9 - int(ch)) for ch in digits)


def _snapshot_of(entry: dict) -> dict:
    return {
        "name": clean(entry.get("name")),
        "description": clean(entry.get("description")),
        "authors": as_list(entry.get("authors")),
        "published_at": clean(entry.get("published_at")),
        "subjects": as_list(entry.get("subjects")),
    }


def detect_changes(
    rows: list[dict],
    state: object,
    *,
    observed_at: str = "",
    state_days: int = DEFAULT_STATE_DAYS,
) -> tuple[list[dict], dict]:
    """Compare normalized datasets with the previous snapshot keyed by query and dataset identifier."""
    previous_state = state if isinstance(state, dict) else {}
    next_state = {
        key: dict(value) if isinstance(value, dict) else value
        for key, value in previous_state.items()
    }
    now = observed_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    changes: list[dict] = []
    seen_keys: set[str] = set()
    for raw in rows:
        if not isinstance(raw, dict) or raw.get("status") == "no_results" or raw.get("error"):
            continue
        dataset = normalize_row(raw)
        if not (dataset["global_id"] or dataset["dataset_url"] or dataset["name"]):
            continue
        key = dataset_key(dataset)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        prev = previous_state.get(key)
        if not isinstance(prev, dict):
            next_state[key] = {**dataset, "first_seen": now, "last_seen": now}
            changes.append({
                **dataset,
                "change_type": "new",
                "changed_fields": [],
                "previous": {},
                "first_seen": now,
                "last_seen": now,
            })
            continue
        before = _snapshot_of(prev)
        changed_fields: list[str] = []
        for field in CHANGE_FIELDS:
            current_value = dataset[field]
            if field in LIST_FIELDS:
                if as_list(current_value) != as_list(before[field]):
                    changed_fields.append(field)
            elif clean(current_value) != clean(before[field]):
                changed_fields.append(field)
        first_seen = clean(prev.get("first_seen")) or now
        if not changed_fields:
            next_state[key] = {
                **dataset,
                "first_seen": first_seen,
                "last_seen": now,
            }
            continue
        previous = {field: before[field] for field in changed_fields}
        next_state[key] = {**dataset, "first_seen": first_seen, "last_seen": now}
        changes.append({
            **dataset,
            "change_type": "updated",
            "changed_fields": changed_fields,
            "previous": previous,
            "first_seen": first_seen,
            "last_seen": now,
        })

    try:
        now_stamp = datetime.fromisoformat(now.replace("Z", "+00:00")).timestamp()
    except ValueError:
        now_stamp = datetime.now(timezone.utc).timestamp()
    cutoff = now_stamp - int(state_days) * 24 * 60 * 60
    for key in list(next_state):
        entry = next_state[key]
        if not isinstance(entry, dict):
            continue
        seen = clean(entry.get("last_seen"))
        if not seen:
            continue
        try:
            stamp = datetime.fromisoformat(seen.replace("Z", "+00:00")).timestamp()
        except ValueError:
            continue
        if stamp < cutoff:
            next_state.pop(key, None)

    changes.sort(key=lambda row: (
        0 if row["change_type"] == "new" else 1,
        _published_sort_text(row.get("published_at")),
        clean(row.get("name")).lower(),
        clean(row.get("search")).lower(),
    ))
    return changes, next_state


def format_digest(changes: list[dict]) -> str:
    if not changes:
        return "Harvard Dataverse dataset monitor: no changes"
    counts = {"new": 0, "updated": 0}
    for change in changes:
        counts[change.get("change_type")] = counts.get(change.get("change_type"), 0) + 1
    parts = []
    if counts["new"]:
        parts.append(f"{counts['new']} new")
    if counts["updated"]:
        parts.append(f"{counts['updated']} updated")
    subject = "Harvard Dataverse dataset monitor: " + ", ".join(parts)
    lines = []
    for index, change in enumerate(changes, start=1):
        status = change.get("change_type") or "changed"
        if status == "updated":
            changed_fields = change.get("changed_fields") or []
            status = "updated: " + ", ".join(changed_fields)
        meta = []
        if change.get("search"):
            meta.append(f"query {change['search']}")
        if change.get("published_date"):
            meta.append(f"published {change['published_date']}")
        if change.get("subjects_text"):
            meta.append(f"subjects {change['subjects_text']}")
        block = [f"{index}. {change.get('name') or '?'} ({status})"]
        if meta:
            block.append(" | ".join(meta))
        if change.get("authors_text"):
            block.append("authors: " + str(change["authors_text"]))
        if change.get("citation"):
            block.append(str(change["citation"]))
        if change.get("dataset_url"):
            block.append(str(change["dataset_url"]))
        lines.append("\n".join(block))
    return subject + "\n\n" + "\n\n".join(lines) + f"\n\nPowered by {ACTOR_URL}"


def request_datasets(
    endpoint: str,
    payload: dict,
    token: str,
    *,
    probe: bool = False,
    timeout: int = 300,
) -> object:
    url = f"{endpoint}?timeout={timeout}&format=json&clean=true"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "harvard-dataverse-datasets-scraper-n8n-workflow/1.0",
    }
    if probe:
        headers["X-IE-Probe"] = "1"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout + 30) as response:
            body = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        try:
            error_payload = json.loads(detail)
        except json.JSONDecodeError:
            error_payload = {}
        error = error_payload.get("error") if isinstance(error_payload, dict) else None
        if (
            exc.code == 400
            and isinstance(error, dict)
            and error.get("type") == "run-failed"
        ):
            print(
                f"Query {payload.get('query')!r} returned no matching datasets: {clean(error.get('message'))[:200]}",
                file=sys.stderr,
            )
            return []
        raise RuntimeError(f"Apify Actor request failed with HTTP {exc.code}: {detail[:500]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Apify Actor request failed: {exc.reason}") from exc
    try:
        return json.loads(body) if body.strip() else []
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Apify Actor returned non-JSON output: {body[:200]}") from exc


def write_github_output(path: str, outputs: dict[str, str]) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        for key, value in outputs.items():
            if "\n" in value:
                handle.write(f"{key}<<HARVARD_DATAVERSE_EOF\n{value}\nHARVARD_DATAVERSE_EOF\n")
            else:
                handle.write(f"{key}={value}\n")


def load_state(path: str) -> dict:
    if not path:
        return {}
    state_path = pathlib.Path(path)
    if not state_path.is_file():
        return {}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"state file {path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"state file {path} must contain a JSON object keyed by dataset")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Harvard Dataverse Scraper Actor and save new or changed datasets.")
    parser.add_argument("--token", default=os.environ.get("APIFY_TOKEN") or os.environ.get("HARVARD_APIFY_TOKEN"))
    parser.add_argument("--queries", default=os.environ.get("HARVARD_QUERIES", DEFAULT_QUERIES))
    parser.add_argument("--max-results", type=int, default=env_int("HARVARD_MAX_RESULTS", DEFAULT_MAX_RESULTS))
    parser.add_argument("--subject-filter", default=os.environ.get("HARVARD_SUBJECT_FILTER", ""))
    parser.add_argument("--exclude-keyword", default=os.environ.get("HARVARD_EXCLUDE_KEYWORD", ""))
    parser.add_argument("--state-days", type=int, default=env_int("HARVARD_STATE_DAYS", DEFAULT_STATE_DAYS))
    parser.add_argument("--state-file", default=os.environ.get("HARVARD_STATE_FILE", ""))
    parser.add_argument("--output", default=os.environ.get("HARVARD_OUTPUT_PATH", "harvard-dataverse-datasets.json"))
    parser.add_argument("--github-output", default="")
    parser.add_argument("--endpoint", default=os.environ.get("HARVARD_ENDPOINT", DEFAULT_ENDPOINT))
    parser.add_argument("--probe", action="store_true", help="Add the X-IE-Probe header for live QA checks")
    parser.add_argument("--dry-run", action="store_true", help="Print the Actor inputs and exit without a request")
    args = parser.parse_args(argv)

    try:
        payload = build_input(queries=args.queries, max_results=args.max_results)
        filters = build_filters(
            subject_filter=args.subject_filter,
            exclude_keyword=args.exclude_keyword,
            state_days=args.state_days,
        )
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        print(json.dumps({"endpoint": args.endpoint, "requests": payload["requests"], "filters": filters}, indent=2))
        return 0

    if not args.token:
        print("Set APIFY_TOKEN or pass --token", file=sys.stderr)
        return 2

    rows: list[dict] = []
    try:
        for request_input in payload["requests"]:
            response = request_datasets(args.endpoint, request_input, args.token, probe=args.probe)
            rows.extend(parse_datasets(
                response,
                query=request_input["query"],
                subject_filter=args.subject_filter,
                exclude_keyword=args.exclude_keyword,
            ))
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    state = load_state(args.state_file)
    changes, next_state = detect_changes(rows, state, state_days=filters["state_days"])
    digest = format_digest(changes)
    new_count = sum(1 for change in changes if change.get("change_type") == "new")
    updated_count = sum(1 for change in changes if change.get("change_type") == "updated")

    output_path = pathlib.Path(args.output)
    if output_path.parent and not output_path.parent.exists():
        output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(changes, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.state_file:
        state_path = pathlib.Path(args.state_file)
        if state_path.parent and not state_path.parent.exists():
            state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(next_state, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")

    print(digest)
    print(f"\nSaved {len(changes)} new or changed datasets to {output_path}")
    if args.github_output:
        write_github_output(
            args.github_output,
            {
                "count": str(len(changes)),
                "new_count": str(new_count),
                "updated_count": str(updated_count),
                "digest": digest,
                "output_path": str(output_path),
            },
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
