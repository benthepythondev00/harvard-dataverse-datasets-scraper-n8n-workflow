# Launch week: Harvard Dataverse Dataset Monitor with n8n, Slack and Google Sheets (github)

Date: 2026-12-17

## Day 1

- Engine job publishes `benthepythondev00/harvard-dataverse-datasets-scraper-n8n-workflow`, pushes the verified bundle, creates the `v1.0.0` release for the GitHub Action, reads back the raw README, workflow JSON, `action.yml` and `llms.txt`, and records the verified live URL in `ecosystem_dist` and `organic`.
- Engine job adds repository topics for `n8n`, `n8n-workflow`, `harvard-dataverse`, `dataverse`, `research-datasets`, `open-science`, `apify`, `github-actions` and `workflow-automation`.

## Day 2-3

- Engine job reads GitHub repository traffic (views, clones), stars, forks and release downloads for `harvard-dataverse-datasets-scraper-n8n-workflow`.
- Draft for Ben only: one short factual reply in an n8n community, r/dataverse or research-data thread where someone asks how to monitor newly published datasets or metadata changes, disclosing authorship and linking the repository. No unsolicited posts and no n8n template submission, since n8n template submissions are skipped.
- Engine job watches Apify Actor runs for `harvard-dataverse-datasets-scraper` and refreshes the real-run example and README run date after later successful runs.

## Day 4-7

- Engine job compares the Apify Actor run count for `harvard-dataverse-datasets-scraper` with the day 1 baseline to check for referral runs.
- Engine job refreshes `data/actor.json` if Apify pricing or metadata drifts.
- Engine job answers any GitHub issue with setup problems and fixes the workflow JSON if a real import error is reported.

## Measure

- GitHub repository views: at least 40 by day 7
- GitHub clones and release downloads: at least 8 by day 7
- New Apify runs for `harvard-dataverse-datasets-scraper`: at least 1 attributable to the repository by day 7
- Workflow import or CLI failures reported: 0 unresolved by day 7
