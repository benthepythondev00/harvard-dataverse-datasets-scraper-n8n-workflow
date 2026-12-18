# Harvard Dataverse Dataset Monitor with n8n, Slack and Google Sheets

This repository contains an importable **n8n workflow** and a matching **GitHub Action** that run the [Harvard Dataverse Scraper](https://apify.com/benthepythondev/harvard-dataverse-datasets-scraper) Apify Actor for one or more search queries, compare each returned dataset with the previous run, and send new datasets plus title, description, authors, publication date and subject changes to Slack with optional Google Sheets rows. It is built for research offices, data librarians, grant and partnership teams, journalists and open-science developers who track newly published or revised Harvard Dataverse datasets.

The workflow needs one Apify API token and n8n workflow static data. It needs no database, LLM key or separate scraping code. The Actor reads Harvard Dataverse dataset metadata through the public DataCite DOI index and the Harvard Dataverse search API without a login or cookie. The Actor calls its data sources directly, and this workflow calls the Actor through Apify's synchronous run endpoint, so it does not depend on the community Apify n8n node that has reported polling and error routing bugs ([n8n issue 46896](https://github.com/n8n-io/n8n/issues/46896), [n8n issue 28095](https://github.com/n8n-io/n8n/issues/28095)).

## What is in this repository

- `workflows/harvard-dataverse-dataset-monitor.json`: importable n8n workflow with sticky notes, a Set node for every monitor setting, one Actor request per query, a Code node that normalizes rows, applies local filters, compares with the snapshot, prunes stale state and builds the digest, a Slack digest, a Split Out node and a Google Sheets append.
- `action.yml` and `scripts/run_harvard_dataverse.py`: composite GitHub Action and standard-library Python CLI that run the same Actor, keep changes in a JSON state file, and write a JSON array of new and changed datasets plus a plain-text digest.
- `examples/real-run.json`: five real dataset rows returned by the live Actor run on 17 December 2026 (run `apNERHgaVL0o3oLj4`, dataset `0KegddU808HZqsnlZ`) for the input `{"query": "climate", "maxResults": 5}`.
- `examples/input-real-run.json`: the input used for that live run.
- `data/actor.json`: snapshot of the public Apify Store metadata and current pricing events.
- `tests/`: offline tests for the workflow JSON, the Code node logic, the runner CLI, the committed real run and the published bundle.
- `docs/listing-research.md` and `docs/launch-plan.md`: listing research and launch notes.

## Quick start in n8n

1. Create an n8n **HTTP Request** credential of type **Header Auth**. Set the header name to `Authorization` and the value to `Bearer YOUR_APIFY_TOKEN` (the full header looks like `Authorization: Bearer YOUR_APIFY_TOKEN`). Never put a token in the workflow JSON.
2. In n8n, create a new workflow, choose **Import from File** and select `workflows/harvard-dataverse-dataset-monitor.json`.
3. Open **Set monitor settings** and edit `queries`, `maxResults`, the optional local filters, `stateDays` and `slackWebhookUrl`. The defaults search `climate, public health`, request up to 10 datasets per query and leave a placeholder Slack webhook.
4. Select your Header Auth credential on **Run Harvard Dataverse Scraper**.
5. Replace the Google Sheet ID on **Append to Google Sheets** or disable that node if you only need the Slack digest.
6. Click **Execute workflow** once to seed the snapshot, then activate **Daily schedule**.

If no datasets are returned, or every returned dataset matches the snapshot, the Code node returns no items and the Slack and Google Sheets nodes are skipped. An empty query result from the Actor (its `run-failed` HTTP 400 response) is handled the same way.

## Monitor settings

| Setting | Default | What it does |
|---|---|---|
| `queries` | `climate, public health` | Comma or newline separated dataset or topic queries passed to the Actor as `query`. Duplicates are removed; at most 20 queries per run, each up to 120 characters. Each query is sent as its own Actor input. |
| `maxResults` | `10` | Maximum Harvard Dataverse datasets requested per query, from 1 to 1000. |
| `subjectFilter` | empty | Comma-separated subject terms applied locally. A dataset is kept when any term appears in its `subjects` values, case-insensitive, such as `Earth and Environmental Sciences` or `Medicine`. |
| `excludeKeyword` | empty | Comma-separated words applied locally. A dataset is dropped when any term appears in its title, description, subjects or authors, such as `replication data`. |
| `stateDays` | `90` | Days a dataset stays in the snapshot before it is pruned, from 1 to 3650. |
| `slackWebhookUrl` | placeholder | Slack incoming webhook used by **Send Slack digest**. |

The workflow passes each query to the Actor as `{"query": "<term>", "maxResults": <number>}`. The other settings are applied locally after the Actor returns rows.

## Output fields

Each new or changed dataset becomes one row. The Slack digest shows the name, change type, query, publication date, subjects, authors, citation and DOI link.

| Field | Example from the live run |
|---|---|
| `change_type` | `new` or `updated` |
| `changed_fields` | `["description"]` for an updated dataset, `[]` for a new dataset |
| `previous` | Previous values for the changed fields, for example `{"description": "Dateset contains past and future exploration..."}` |
| `global_id` | `doi:10.7910/DVN/DUWBBU` |
| `doi` | `10.7910/DVN/DUWBBU` |
| `name` | `Climatic characterization of the sites in Argentina (Córdoba y Santiago del Estero)` |
| `description` | Dataset description text returned by the source |
| `authors` | List of author names, for example `["Leandro Díaz", "Anna Sorenson", ...]` |
| `authors_text` | Semicolon separated author names |
| `published_at` | `2025-06-16T15:48:26Z` |
| `published_date` | `2025-06-16` |
| `subjects` | `["Earth and Environmental Sciences"]` |
| `subjects_text` | Comma separated subject names |
| `citation_html` | Citation HTML returned by the Actor when present |
| `citation` | Plain-text citation with HTML tags removed |
| `dataset_url` | `https://doi.org/10.7910/DVN/DUWBBU` |
| `search` | The query that returned the dataset, for example `climate` |
| `source` | `Harvard Dataverse` |
| `scraped_at` | Actor scrape timestamp from the row |
| `first_seen` | Timestamp when the snapshot first saw this dataset for the query |
| `last_seen` | Timestamp of the latest run that returned this dataset |

## How change detection works

The snapshot is keyed by search query and dataset identifier (`global_id`, else `dataset_url`, else `name`). The first run marks every returned dataset as `new`. Later runs mark a dataset `updated` when its `name`, `description`, `authors`, `published_at` or `subjects` differ from the stored snapshot, and record the previous values in `previous` and the field names in `changed_fields`.

New and changed rows are sorted newest publication date first, then name and query. Removed datasets are not reported, because result caps and ranking changes can move a dataset in and out of the returned rows without the dataset itself changing. In n8n the snapshot lives in workflow static data under `harvardDataverseSeen`. In the GitHub Action it lives in a JSON state file. State entries not seen for `stateDays` days (default 90) are pruned. Deduplication and comparison run after the Actor returns rows, so a scheduled run still pays Actor per-result charges for every row the Actor saves, including rows the workflow already saw.

## GitHub Action

The same repository ships a composite GitHub Action for scheduled or CI runs without n8n:

```yaml
name: Harvard Dataverse dataset monitor

on:
  schedule:
    - cron: "0 8 * * 1"
  workflow_dispatch:

jobs:
  harvard-dataverse:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: benthepythondev00/harvard-dataverse-datasets-scraper-n8n-workflow@v1.0.0
        with:
          apify_token: ${{ secrets.APIFY_TOKEN }}
          queries: "climate, public health"
          max_results: "10"
          subject_filter: ""
          exclude_keyword: "replication data"
          state_days: "90"
          state_file: harvard-dataverse-state.json
          output_path: harvard-dataverse-datasets.json
```

The Action writes the JSON array to `output_path` and exposes five outputs: `count`, `new_count`, `updated_count`, `digest` and `output_path`. Commit the state file or cache it between workflow runs so later runs compare against the previous snapshot.

Run the same runner locally with Python 3.9 or newer:

```bash
APIFY_TOKEN=your_token python3 scripts/run_harvard_dataverse.py \
  --queries "climate, public health" \
  --max-results 10 \
  --subject-filter "" \
  --exclude-keyword "" \
  --state-days 90 \
  --state-file harvard-dataverse-state.json \
  --output harvard-dataverse-datasets.json
```

Add `--dry-run` to print the Actor inputs and filter settings without making a request.

## Cost

The workflow and runner code are MIT licensed and free. Apify bills the Actor separately under pay-per-event pricing. On 17 December 2026 the Apify Store page listed the Actor from $1.60 per 1,000 results. The active pricing events on that date were $0.00005 per run start and $0.0020 per saved dataset on the Free plan, with lower per-result tiers on Bronze ($0.0018), Silver ($0.0017), Gold ($0.0016), Platinum ($0.0015) and Diamond ($0.0014). Each query in `queries` is a separate Actor run, so two queries with `maxResults` set to 10 cost up to 20 result events plus two start events, about $0.0401 on the Free plan. The live 5-row run on 17 December 2026 completed in 3.9 seconds and reported $0.00017 in Apify platform usage. Check the [Actor page](https://apify.com/benthepythondev/harvard-dataverse-datasets-scraper) for current rates before your first paid run.

Local filters, snapshot diffing and state pruning run after the Actor returns rows, so a scheduled run still pays per row for rows that are filtered out or already seen. Keep `queries` and `maxResults` narrow and use a weekly schedule if daily runs cost more than the monitor is worth.

## Data source and terms

Harvard Dataverse is an open research data repository run by the Institute for Quantitative Social Science at Harvard University. The [Dataverse user guide](https://guides.dataverse.org/en/latest/user/dataset-management.html) says: "One of the available licenses (often the Creative Commons CC0 Public Domain Dedication) serves as the default if you do not make an explicit choice" and "Data released with CC0 can be freely copied, modified, and distributed (even for commercial purposes) without violating copyright." Individual datasets can carry other licenses or custom terms, so preserve the returned `global_id`, `dataset_url`, `authors` and `citation` and check the dataset page before redistributing files.

The Actor first queries the Harvard Dataverse search API and falls back to the public DataCite DOI index when that endpoint is challenged. DataCite's public REST API needs no authentication for retrieval ([DataCite API guide](https://support.datacite.org/docs/api)), and [DataCite harvesting documentation](https://support.datacite.org/docs/harvesting-datacite-doi-metadata) states: "All DataCite metadata is openly available with a CC0 license, meaning it is available to everyone." This repository wraps the already-listed Apify Actor and adds no new scraping code. Dataset titles, descriptions, authors and files belong to their depositors. This repository is an independent automation package and is not affiliated with or endorsed by Harvard Dataverse, Harvard University or DataCite.

## Compared with other n8n and GitHub options

| Option | What it offers | How this repository differs |
|---|---|---|
| [parseforge/dataverse-datasets-scraper](https://apify.com/parseforge/dataverse-datasets-scraper) | 2 total users, 1 monthly user; from $7.50 per 1,000 results; no ratings; keyword search with a record type filter (datasets, files, dataverses), up to 1,000,000 records, MCP server setup and CSV, JSON, Excel or XML export. Its README limits Free-plan runs to 10 results as a preview. | Ships an importable n8n workflow and GitHub Action with cross-run change detection, local subject and keyword filters, 90-day state pruning, Slack digest and Google Sheets rows. parseforge returns record types this Actor does not expose. |
| [fortuitous_pirate/harvard-dataverse-scraper](https://apify.com/fortuitous_pirate/harvard-dataverse-scraper) | 2 total users, 1 monthly user; from $10.00 per 1,000 results; $0.05 per run start and $0.01 per result; no ratings; query, type, subtree, sortField and maxItems inputs, MCP server setup. | Adds n8n and GitHub Action delivery, snapshot diffing by query and dataset identifier, change digests, Google Sheets output and tests. Its Actor costs $0.01 per result versus $0.0020 for this Actor on the Free plan. |
| [datamule/repository-platform-extractor](https://apify.com/datamule/repository-platform-extractor) | 1 total user, 0 monthly users; from $0.35 per 1,000 records; no ratings; harvests metadata from any Dataverse, DSpace 7/8 or InvenioRDM/Zenodo site, one repository per run, including license and file count. | Focuses on the `benthepythondev` Harvard Dataverse Actor with ready n8n and GitHub Action monitoring; datamule covers more repository platforms and license fields that this Actor does not return. |
| [n8n template search](https://api.n8n.io/api/templates/search?search=harvard%20dataverse) and [GitHub search](https://api.github.com/search/repositories?q=harvard+dataverse+n8n) | On 17 December 2026 the n8n template search for `harvard dataverse` returned `totalWorkflows: 1`, an unrelated ISO 26262 hazard analysis template. GitHub repository search for `harvard dataverse n8n` returned 0 results; `dataverse n8n` returned only Microsoft Dataverse community nodes. | Provides the first Harvard Dataverse focused n8n workflow, GitHub Action and Python runner package found for the `harvard-dataverse-datasets-scraper` Actor. |

## FAQ

### What does the workflow return?

One row per new or changed Harvard Dataverse dataset with the global identifier, DOI, title, description, authors, publication date, subjects, citation, DOI link, search query, first seen and last seen timestamps, change type, changed fields and previous values.

### Does it send only new or changed datasets?

Yes. The Code node stores seen datasets in n8n workflow static data, or the GitHub Action stores them in a JSON state file. Repeated runs skip unchanged datasets and send nothing when no dataset changed.

### Does it need a Harvard Dataverse API key, login or cookie?

No. The Actor reads public Harvard Dataverse and DataCite metadata. The only external credential is an Apify API token. Slack and Google Sheets are optional destinations. There is no database or AI provider key.

### How much does a run cost?

Apify pay-per-event pricing applies: a start event plus one per-result event for every dataset saved to the dataset. On 17 December 2026 the Free plan rate was $0.00005 per run start and $0.0020 per saved dataset. Each query in `queries` starts its own run. See the [Harvard Dataverse Scraper Actor page](https://apify.com/benthepythondev/harvard-dataverse-datasets-scraper) for current prices and plan discounts.

### Can I monitor several research topics at once?

Yes. Put up to 20 queries in `queries`, separated by commas or newlines. Each query becomes a separate Actor input and the snapshot keeps results per query and dataset identifier.

### What counts as a change?

A dataset is `updated` when its `name`, `description`, `authors`, `published_at` or `subjects` differs from the stored snapshot. `changed_fields` lists which of those fields changed and `previous` holds their earlier values.

### Why does it not report removed datasets?

Result caps and ranking shifts can move a dataset out of a query's results without any change to the dataset. Reporting removals would create false alerts, so the workflow reports new and changed datasets only.

### What happens when Harvard Dataverse returns no datasets?

The Actor run ends as failed on an empty query and the synchronous endpoint returns HTTP 400 with a `run-failed` error. The workflow HTTP node uses `neverError` so that response reaches the Code node instead of aborting the run, and the Code node ignores error objects. If a run returns the `no_results` marker or an empty array, it is ignored too. No Slack message or Sheets row is sent.

### Can I filter by subject or exclude topics?

Yes. `subjectFilter` keeps datasets whose subjects contain any listed term. `excludeKeyword` drops datasets whose title, description, subjects or authors contain any listed term. Both run locally after the Actor returns rows.

### Can I run it from GitHub Actions?

Yes. Use `benthepythondev00/harvard-dataverse-datasets-scraper-n8n-workflow@v1.0.0` with an Apify token, queries, optional filters, a state file and an output path. The Action writes a JSON array and a plain-text digest and exposes counts as step outputs.

### Why use the HTTP Request node instead of the Apify n8n node?

The built-in HTTP Request node calls the synchronous `run-sync-get-dataset-items` endpoint and needs no community node install. The community Apify node has public reports of status polling failures and error output routing bugs ([n8n issue 46896](https://github.com/n8n-io/n8n/issues/46896), [n8n issue 28095](https://github.com/n8n-io/n8n/issues/28095)).

## Development

```bash
python3 -m unittest discover -s tests -v
node tests/workflow_code_harness.mjs
python3 scripts/generate_snapshot.py --check
```

The test suite validates the workflow structure, query splitting, input mapping, neverError response handling, Code node dedupe and change detection, local filters, publication date sorting, state pruning, digest format, mock HTTP requests, the empty-run HTTP 400 path, the committed real run, the live Actor snapshot, docs and prohibited-link checks.

## Attribution

Built on the **Harvard Dataverse Scraper** Actor by benthepythondev on Apify: [https://apify.com/benthepythondev/harvard-dataverse-datasets-scraper](https://apify.com/benthepythondev/harvard-dataverse-datasets-scraper). Use the Actor page for the live input schema, output schema and pricing. Dataset metadata from Harvard Dataverse is commonly released under CC0; check each dataset's page for its license.
