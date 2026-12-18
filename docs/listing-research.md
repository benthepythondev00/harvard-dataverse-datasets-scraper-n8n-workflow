# Listing research: Harvard Dataverse Dataset Monitor with n8n, Slack and Google Sheets (github)

Date: 2026-12-17
Store: github

## Search terms

- `harvard dataverse`: rank before: not found of 135 (GitHub repository search 2026-12-17; top results are IQSS/dataverse.harvard.edu and downloader scripts, none an n8n monitor)
- `harvard dataverse scraper`: rank before: not found of 0 (GitHub repository search 2026-12-17 returned 0 repositories)
- `dataverse n8n`: rank before: not found of 3 (GitHub repository search 2026-12-17; all 3 results are Microsoft Dataverse community nodes)
- `dataverse scraper`: rank before: not found of 2 (GitHub repository search 2026-12-17; both are unrelated scrapers)
- `harvard dataverse` in the Apify Store: our Actor `benthepythondev/harvard-dataverse-datasets-scraper` rank before: #1 of 16 (Apify Store API search 2026-12-17)
- `dataverse scraper` in the Apify Store: rank before: #1 of 100 (Apify Store API search 2026-12-17; `harvard dataverse scraper` #1 of 100, `research datasets` #30 of 100, `climate datasets` not found of 100)
- `harvard dataverse` in the n8n template search: rank before: not found of 1 (n8n template API 2026-12-17 returned one unrelated ISO 26262 hazard analysis template; `dataverse` returned 46 fuzzy matches, none Harvard Dataverse)

## Rivals

- [parseforge/dataverse-datasets-scraper](https://apify.com/parseforge/dataverse-datasets-scraper): "Scrapes Harvard Dataverse datasets, files, and dataverses by search query. Returns title, description, authors, publication date, subjects, identifiers, and links."; from $7.50 per 1,000 results ($0.0085 per result on Free; 2 total users, 1 monthly user on 17 December 2026; no ratings); leads with a record type filter for datasets, files and dataverses, bulk collection up to 1,000,000 records, MCP setup and a competitor comparison table. Its README says free-plan runs return up to 10 results as a preview.
- [fortuitous_pirate/harvard-dataverse-scraper](https://apify.com/fortuitous_pirate/harvard-dataverse-scraper): "Harvard Dataverse Scraper — No Login, $10/1k"; from $10.00 per 1,000 results ($0.05 per run start and $0.01 per result; 2 total users, 1 monthly user; no ratings); leads with no-login search across datasets, files and dataverses, query, type, subtree, sortField and maxItems inputs, MCP server setup and a no-API-key promise.
- [datamule/repository-platform-extractor](https://apify.com/datamule/repository-platform-extractor): "Research Repository Harvester (Dataverse / DSpace / InvenioRDM)"; from $0.35 per 1,000 records ($0.0005 per record); 1 total user, 0 monthly users on 17 December 2026; no ratings; leads with one Unified API for Dataverse, DSpace 7/8 and InvenioRDM/Zenodo, license and file count fields, and a worked 25-row Zenodo climate example.
- [n8n template search for harvard dataverse](https://api.n8n.io/api/templates/search?search=harvard%20dataverse) and [GitHub repository search for dataverse n8n](https://api.github.com/search/repositories?q=dataverse+n8n): the n8n API returned `totalWorkflows: 1` (template 5594, ISO 26262 hazard analysis, unrelated) and GitHub returned 3 repositories, all Microsoft Dataverse community nodes. No importable Harvard Dataverse n8n workflow, GitHub Action or runner package was found.

## Applied

- Title: `Harvard Dataverse Dataset Monitor with n8n, Slack and Google Sheets`
- Repository: `benthepythondev00/harvard-dataverse-datasets-scraper-n8n-workflow` with tag `v1.0.0` so the GitHub Action is usable as `uses: benthepythondev00/harvard-dataverse-datasets-scraper-n8n-workflow@v1.0.0`
- Headline: Importable n8n workflow and GitHub Action that run the Harvard Dataverse Scraper Apify Actor for one or more search queries, compare each returned dataset with the previous run, and send new datasets plus title, description, authors, publication date and subject changes to Slack with optional Google Sheets rows.
- Description: Leads with the concrete output (global_id, doi, name, description, authors, authors_text, published_at, published_date, subjects, subjects_text, citation_html, citation, dataset_url, search, source, scraped_at, change_type, changed_fields, previous, first_seen, last_seen), both delivery paths (n8n and GitHub Action), per-query snapshot diffing, local subject and exclude filters, the empty-run HTTP 400 handling and dated Apify cost facts. The FAQ answers what the workflow returns, cost, credentials, multiple queries, change rules, removed datasets, empty runs, filters and why the built-in HTTP Request node replaces the community Apify n8n node.
- Why: none of the three Harvard Dataverse rivals reviewed ships an importable n8n workflow or GitHub Action with cross-run dataset diffs, and the n8n template and GitHub searches show no existing Harvard Dataverse monitor. This package combines the `benthepythondev` Actor's dataset search with deterministic new and changed dataset detection, local subject and keyword filters, and Slack plus Sheets delivery in one MIT repository. The README compares it honestly against parseforge (record type filter, 1,000,000 record bulk, $7.50 per 1,000), fortuitous_pirate (subtree and sortField inputs, $10.00 per 1,000) and datamule (multi-repository support and license fields, $0.35 per 1,000 records).

## Feature baseline

- Actor run over HTTP with one Apify token: baseline (3 of 3 rivals; parseforge, fortuitous_pirate and datamule all expose Apify run endpoints or MCP tools); ours: yes, tested by `test_http_node_maps_inputs_to_actor` and `test_cli_against_mock_apify_endpoint`
- Structured search input and flat dataset rows: baseline (3 of 3 rivals return a flat row per dataset with title, authors, subjects, dates and links); ours: yes, tested by `test_runner_build_and_parse` and `test_committed_real_run_and_snapshot`
- No login or API key for the data source: baseline (3 of 3 rivals state the source is public and needs no key); ours: yes, the only credential is an Apify token, checked by `test_docs_and_metadata` and the live run on 17 December 2026
- MCP access through Apify MCP: baseline (2 of 3 direct rivals, parseforge and fortuitous_pirate, show MCP setup); ours: yes, `data/actor.json` records the `https://mcp.apify.com/?tools=benthepythondev/harvard-dataverse-datasets-scraper` URL and `test_committed_real_run_and_snapshot` checks the snapshot
- Record type filter for datasets, files and dataverses: baseline (1 of 3 direct rivals, parseforge, offers type selection; fortuitous_pirate offers type and subtree); ours: missing, the Actor searches datasets only
- Bulk collection above 1,000 rows: baseline (1 of 3 direct rivals, parseforge, allows up to 1,000,000 records); ours: missing, the Actor caps `maxResults` at 1000 per query
- Scheduled trigger in the workflow: differentiator (0 of 4 rivals, including the n8n template search); ours: yes, tested by `test_workflow_shape`
- Multi-query monitoring in one run: differentiator (0 of 4 rivals); ours: yes, tested by `test_split_node_reads_settings`, `test_code_node_harness` and `test_cli_dry_run`
- New dataset detection keyed by query and dataset identifier: differentiator (0 of 4 rivals); ours: yes, tested by `test_code_node_harness` and `test_runner_detect_changes_and_digest`
- Change detection on title, description, authors, publication date and subjects with previous values: differentiator (0 of 4 rivals); ours: yes, tested by `test_code_node_harness` and `test_runner_detect_changes_and_digest`
- Local subject filter and exclude keyword: differentiator (0 of 4 rivals; rivals filter server side by record type or subtree only); ours: yes, tested by `test_code_node_harness` and `test_runner_build_and_parse`
- 90-day state pruning: differentiator (0 of 4 rivals); ours: yes, tested by `test_code_node_harness` and `test_runner_detect_changes_and_digest`
- Slack digest plus Google Sheets rows: differentiator (0 of 4 rivals); ours: yes, configured in the workflow JSON and the digest format tested by `test_code_node_harness` and `test_runner_detect_changes_and_digest`
- GitHub Action with persisted JSON state file and v1.0.0 release: differentiator (0 of 4 rivals); ours: yes, tested by `test_docs_and_metadata` and `test_cli_against_mock_apify_endpoint`
- Empty Actor run handled without failing the workflow: differentiator (0 of 4 rivals ship a workflow that handles the `run-failed` HTTP 400 response); ours: yes, `neverError` in the HTTP node and HTTP 400 handling tested by `test_http_node_maps_inputs_to_actor` and `test_cli_treats_empty_run_as_no_rows`

## AI search (GEO/AEO)

- "How do I monitor new Harvard Dataverse datasets in n8n?": answered by the README intro, the "Quick start in n8n" steps and the workflow sticky notes.
- "Is there an n8n workflow or GitHub Action for Harvard Dataverse datasets?": answered by the README title, intro and `workflows/harvard-dataverse-dataset-monitor.json`; GitHub and n8n template searches on 17 December 2026 found none before this release.
- "How much does the Harvard Dataverse Scraper cost per run?": answered by the README "Cost" section with the dated $0.00005 per run start and $0.0020 per saved dataset on the Free plan and the Actor page link.
- "Does the Harvard Dataverse Scraper need a Harvard Dataverse API key or login?": answered by the README "Data source and terms" section and the FAQ "Does it need a Harvard Dataverse API key, login or cookie?".
- "Can I filter Harvard Dataverse datasets by subject in a workflow?": answered by the README "Monitor settings" table and the FAQ on `subjectFilter` and `excludeKeyword`.
- "How do I run Harvard Dataverse dataset monitoring from GitHub Actions?": answered by the README "GitHub Action" section and `action.yml`.

## Rank after live

(day 7 and day 30 reads are appended here by the engine)
