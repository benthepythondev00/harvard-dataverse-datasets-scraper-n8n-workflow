import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const workflow = JSON.parse(
  fs.readFileSync(path.join(root, 'workflows', 'harvard-dataverse-dataset-monitor.json'), 'utf8')
);
const detectNode = workflow.nodes.find((item) => item.name === 'Detect dataset changes');
const splitNode = workflow.nodes.find((item) => item.name === 'Split search queries');
const httpNode = workflow.nodes.find((item) => item.name === 'Run Harvard Dataverse Scraper');
assert.ok(detectNode, 'workflow must contain the Detect dataset changes Code node');
assert.ok(splitNode, 'workflow must contain the Split search queries Code node');
assert.ok(httpNode, 'workflow must contain the Run Harvard Dataverse Scraper HTTP node');
const detectCode = detectNode.parameters.jsCode;
const splitCode = splitNode.parameters.jsCode;
const sampleRows = JSON.parse(
  fs.readFileSync(path.join(root, 'examples', 'real-run.json'), 'utf8')
);

const settings = {
  queries: 'climate',
  maxResults: 5,
  subjectFilter: '',
  excludeKeyword: '',
  stateDays: 90,
  slackWebhookUrl: 'https://hooks.slack.com/services/REPLACE/WITH/YOUR/WEBHOOK',
};

function runSplit(config) {
  const $ = (name) => {
    assert.equal(name, 'Set monitor settings');
    return { first: () => ({ json: config }) };
  };
  const fn = new Function('$', splitCode);
  return fn($);
}

function runDetect(input, staticData, config = settings, requests = [{ json: { query: 'climate' } }]) {
  const $input = { all: () => input.map((json) => ({ json })) };
  const $getWorkflowStaticData = (scope) => {
    assert.equal(scope, 'global');
    return staticData;
  };
  const $ = (name) => {
    if (name === 'Set monitor settings') return { first: () => ({ json: config }) };
    if (name === 'Split search queries') return { all: () => requests };
    throw new Error(`unexpected node lookup: ${name}`);
  };
  const fn = new Function('$input', '$getWorkflowStaticData', '$', detectCode);
  return fn($input, $getWorkflowStaticData, $);
}

// Split node turns comma and newline separated queries into one Actor request per query.
const split = runSplit({
  queries: 'climate, public health\nclimate',
  maxResults: 7,
  subjectFilter: 'Medicine',
  excludeKeyword: 'survey, replication',
  stateDays: 90,
  slackWebhookUrl: settings.slackWebhookUrl,
});
assert.equal(split.length, 2);
assert.equal(split[0].json.query, 'climate');
assert.equal(split[1].json.query, 'public health');
assert.equal(split[0].json.maxResults, 7);
assert.equal(split[0].json.subjectFilter, 'Medicine');
assert.equal(split[0].json.excludeKeyword, 'survey, replication');
assert.equal(split[0].json.stateDays, 90);
assert.equal(split[0].json.slackWebhookUrl, settings.slackWebhookUrl);
assert.throws(() => runSplit({ queries: ' , ', maxResults: 5 }), /at least one search query/i);
assert.throws(() => runSplit({ queries: 'x'.repeat(121), maxResults: 5 }), /120 characters/i);

// First run: every returned dataset is new, ranked by publication date, with real facts.
const state = {};
let out = runDetect([sampleRows], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 5);
assert.equal(out[0].json.new_count, 5);
assert.equal(out[0].json.updated_count, 0);
assert.equal(out[0].json.subject, 'Harvard Dataverse dataset monitor: 5 new');
assert.equal(out[0].json.slackWebhookUrl, settings.slackWebhookUrl);
const first = out[0].json.datasets[0];
assert.equal(first.global_id, 'doi:10.7910/DVN/DUWBBU');
assert.equal(first.name, 'Climatic characterization of the sites in Argentina (Córdoba y Santiago del Estero)');
assert.equal(first.change_type, 'new');
assert.equal(first.doi, '10.7910/DVN/DUWBBU');
assert.ok(first.authors.includes('Leandro Díaz'));
assert.ok(first.subjects.includes('Earth and Environmental Sciences'));
assert.ok(first.published_date.startsWith('2025-'));
assert.ok(first.dataset_url.startsWith('https://doi.org/'));
assert.equal(first.search, 'climate');
assert.ok(out[0].json.digest.includes('1. Climatic characterization of the sites in Argentina'));
assert.ok(out[0].json.digest.includes('(new)'));
assert.ok(out[0].json.digest.includes('query climate'));
assert.ok(out[0].json.digest.includes('authors: '));
assert.ok(out[0].json.digest.includes('https://doi.org/10.7910/DVN/DUWBBU'));
assert.ok(out[0].json.digest.includes('Powered by https://apify.com/benthepythondev/harvard-dataverse-datasets-scraper'));
assert.equal(Object.keys(state.harvardDataverseSeen).length, 5);
const firstKey = 'climate||doi:10.7910/DVN/DUWBBU';
assert.ok(state.harvardDataverseSeen[firstKey].first_seen);
assert.ok(state.harvardDataverseSeen[firstKey].last_seen);

// Second run with the same rows returns no items, so Slack and Sheets are skipped.
assert.deepEqual(runDetect([sampleRows], state), []);

// A description change is reported as updated with changed_fields and previous values.
const edited = sampleRows.map((row, index) => (
  index === 0 ? { ...row, description: 'Revised description for the climate monitor.' } : row
));
out = runDetect([edited], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.updated_count, 1);
assert.equal(out[0].json.subject, 'Harvard Dataverse dataset monitor: 1 updated');
assert.equal(out[0].json.datasets[0].change_type, 'updated');
assert.deepEqual(out[0].json.datasets[0].changed_fields, ['description']);
assert.equal(out[0].json.datasets[0].previous.description, sampleRows[0].description);
assert.ok(out[0].json.digest.includes('updated: description'));
assert.deepEqual(runDetect([edited], state), []);

// A subject change is reported as updated without losing prior values.
const retagged = edited.map((row, index) => (
  index === 0 ? { ...row, subjects: ['Earth and Environmental Sciences', 'Climate'] } : row
));
out = runDetect([retagged], state);
assert.equal(out.length, 1);
assert.deepEqual(out[0].json.datasets[0].changed_fields, ['subjects']);
assert.ok(out[0].json.digest.includes('updated: subjects'));
assert.deepEqual(runDetect([retagged], state), []);

// An author change is reported as updated.
const recoauthor = retagged.map((row, index) => (
  index === 0 ? { ...row, authors: [...row.authors, 'New Contributor'] } : row
));
out = runDetect([recoauthor], state);
assert.deepEqual(out[0].json.datasets[0].changed_fields, ['authors']);

// Local subject filter and exclude keyword run before snapshot updates.
const subjectFiltered = runDetect([sampleRows], {}, { ...settings, subjectFilter: 'Medicine' });
assert.equal(subjectFiltered.length, 1);
assert.equal(subjectFiltered[0].json.count, 1);
assert.ok(subjectFiltered[0].json.datasets.every((row) => row.subjects_text.includes('Medicine')));

const excluded = runDetect([sampleRows], {}, { ...settings, excludeKeyword: 'replication data' });
assert.equal(excluded.length, 1);
assert.equal(excluded[0].json.count, 2);

// The Actor's empty-result marker, HTTP error objects, empty arrays and malformed rows are ignored.
assert.deepEqual(runDetect([{ status: 'no_results' }], {}), []);
assert.deepEqual(runDetect([{ error: { type: 'run-failed', message: 'Actor run did not succeed' } }], {}), []);
assert.deepEqual(runDetect([], {}), []);
assert.deepEqual(runDetect([[{ description: 'No identifier' }]], {}), []);

// A single object response from the HTTP Request node is accepted.
out = runDetect([sampleRows[0]], {});
assert.equal(out.length, 1);
assert.equal(out[0].json.new_count, 1);

// Full-response items from the HTTP node (statusCode, headers, body) keep one item per query.
const fullState = {};
const full = runDetect(
  [sampleRows, sampleRows.slice(0, 2)],
  fullState,
  { ...settings, queries: 'climate, public health' },
  [{ json: { query: 'climate' } }, { json: { query: 'public health' } }]
);
assert.equal(full.length, 1);
assert.equal(full[0].json.count, 7);
assert.equal(full[0].json.datasets[0].search, 'climate');
assert.ok(full[0].json.datasets.some((row) => row.search === 'public health'));
assert.deepEqual(runDetect([{ statusCode: 400, headers: {}, body: { error: { type: 'run-failed' } } }], {}), []);
assert.deepEqual(runDetect([{ statusCode: 400, headers: {}, body: { error: { type: 'run-failed' } } }], {}, settings), []);

// Two queries return separate dataset entries and fall back to the request query.
const multiState = {};
const multi = runDetect(
  [
    { statusCode: 201, headers: {}, body: [{ ...sampleRows[0], search: 'climate' }] },
    { statusCode: 201, headers: {}, body: [{ ...sampleRows[1], search: '' }] },
  ],
  multiState,
  { ...settings, queries: 'climate, public health' },
  [{ json: { query: 'climate' } }, { json: { query: 'public health' } }]
);
assert.equal(multi.length, 1);
assert.equal(multi[0].json.count, 2);
assert.equal(multi[0].json.datasets[0].search, 'climate');
assert.equal(multi[0].json.datasets[1].search, 'public health');

// State entries older than 90 days are pruned.
const stale = Date.now() - 100 * 24 * 60 * 60 * 1000;
const staleState = {
  harvardDataverseSeen: {
    'old||doi:10.7910/DVN/OLD': {
      global_id: 'doi:10.7910/DVN/OLD',
      name: 'Old',
      search: 'old',
      last_seen: new Date(stale).toISOString(),
    },
  },
};
out = runDetect([sampleRows[0]], staleState);
assert.equal(out.length, 1);
assert.ok(!('old||doi:10.7910/DVN/OLD' in staleState.harvardDataverseSeen));
assert.ok('climate||doi:10.7910/DVN/DUWBBU' in staleState.harvardDataverseSeen);

console.log('workflow code harness: all checks passed');
