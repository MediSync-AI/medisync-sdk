// Billing codes (EBM, GOÄ, UV-GOÄ) under client.coding.billing: paths, bodies and answers.
import assert from 'node:assert/strict';
import { describe, test } from 'node:test';
import { json, mockApi } from './support.ts';

const SPOKEN = 'Patientin klagt seit drei Wochen über Rückenschmerzen';

describe('coding.billing', () => {
  test('search posts the words in the body, never in the URL', async () => {
    const { client, calls } = mockApi([json(200, { system: 'ebm', version: '2027Q1', kv: null, results: [] })]);
    const res = await client.coding.billing.search({ system: 'ebm', q: SPOKEN, kv: '52', limit: 5 });
    assert.equal(res.version, '2027Q1');
    const req = calls[0] as Request;
    assert.equal(req.method, 'POST');
    assert.equal(req.url, 'https://api.example.test/v1/coding/billing/search');
    assert.deepEqual(await req.json(), { system: 'ebm', q: SPOKEN, kv: '52', limit: 5 });
    assert.ok(req.headers.get('idempotency-key'));
  });

  test('get puts system and code in the path and kv in the query', async () => {
    const { client, calls } = mockApi([
      json(200, { system: 'goae', version: '2023-07-19', kv: null, entry: { code: '1' }, rules: [] }),
    ]);
    const res = await client.coding.billing.get('goae', '1', { kv: '52' });
    assert.equal(res.entry.code, '1');
    assert.equal(calls[0]?.method, 'GET');
    assert.equal(calls[0]?.url, 'https://api.example.test/v1/coding/billing/goae/1?kv=52');
  });

  test('base fees, specialties and catalogues are GETs with their query', async () => {
    const { client, calls } = mockApi([
      json(200, { system: 'ebm', version: '2027Q1', kv: '52', results: [] }),
      json(200, { results: [{ code: '010', name: 'Allgemeinmedizin', obsolete: false }] }),
      json(200, { catalogues: [] }),
    ]);
    await client.coding.billing.baseFees({ kv: '52', specialty: '010', age_years: 54 });
    const groups = await client.coding.billing.specialties({ include_obsolete: true });
    await client.coding.billing.catalogues();
    assert.equal(groups.results[0]?.name, 'Allgemeinmedizin');
    assert.deepEqual(
      calls.map((c) => c.url),
      [
        'https://api.example.test/v1/coding/billing/base-fees?kv=52&specialty=010&age_years=54',
        'https://api.example.test/v1/coding/billing/specialties?include_obsolete=true',
        'https://api.example.test/v1/coding/billing/catalogues',
      ],
    );
  });

  test('check sends the history window and reads each status', async () => {
    const { client, calls } = mockApi([
      json(200, {
        system: 'ebm',
        version: '2027Q1',
        kv: '52',
        manifest: 'sha256:abc',
        items: [{ code: '03230', status: 'check_in_pvs', quantity: 1, factor: null, amount_eur: 15.71, entry: {}, checks: [] }],
        warnings: [],
      }),
    ]);
    const res = await client.coding.billing.check({
      system: 'ebm',
      kv: '52',
      items: [{ code: '03230', minutes: 12 }],
      history: [{ code: '03000', date: '2027-01-02' }],
      history_from: '2027-01-01',
      history_to: '2027-01-14',
    });
    assert.equal(res.items[0]?.status, 'check_in_pvs');
    const body = await (calls[0] as Request).json();
    assert.equal(body.history_from, '2027-01-01');
    assert.equal(body.history_to, '2027-01-14');
  });

  test('suggest posts one consultation and returns codes with evidence', async () => {
    const answer = {
      system: 'ebm',
      catalogue: { system: 'ebm', version: '2027Q1', kv: '52', manifest: 'sha256:abc' },
      suggestions: [
        {
          suggestion_id: 'bs_4f1c2a9e0b7d3c18',
          system: 'ebm',
          code: '03230',
          title: 'Problemorientiertes ärztliches Gespräch',
          quantity: 1,
          amount_eur: 15.71,
          amount_basis: 'ebm_orientation_value',
          status: 'ready',
          evidence: ['e1'],
          requirements: [{ item: 'Gespräch von mindestens 10 Minuten Dauer', met: true, evidence: ['e1'] }],
          checks: [],
          alternatives: [],
        },
      ],
      hints: [],
      services: [],
      evidence: [{ id: 'e1', kind: 'transcript_span', source: 'conversation', quote: SPOKEN, start: 0, end: 52 }],
      warnings: [],
    };
    const { client, calls } = mockApi([json(200, answer)]);
    const res = await client.coding.billing.suggest({ payer: 'gkv', kv: '52', transcript: SPOKEN, session_id: 's_1' });
    const first = res.suggestions[0];
    assert.equal(first?.status, 'ready');
    assert.equal(first?.amount_basis, 'ebm_orientation_value');
    assert.equal(res.evidence.find((e) => e.id === first?.evidence[0])?.kind, 'transcript_span');
    const req = calls[0] as Request;
    assert.equal(req.url, 'https://api.example.test/v1/coding/billing/suggest');
    assert.deepEqual(await req.json(), { payer: 'gkv', kv: '52', transcript: SPOKEN, session_id: 's_1' });
  });

  test('code posts the mentions and reads a result per mention', async () => {
    const answer = {
      results: [
        { mention_id: 'm1', status: 'accepted', code: '03330', title: 'Spirographische Untersuchung', score: 0.95,
          quantity: 1, factor: null, points: 53, amount_eur: 6.9, amount_basis: 'ebm_orientation_value',
          rule_status: 'ok', checks: [], reason: null, other_mention_id: null, alternatives: [] },
        { mention_id: 'm2', status: 'rejected', code: null, title: null, score: null, quantity: null, factor: null,
          points: null, amount_eur: null, amount_basis: null, rule_status: null, checks: [],
          reason: 'included_in_base_fee', other_mention_id: null, alternatives: [] },
        { mention_id: 'm3', status: 'rejected', code: null, title: null, score: null, quantity: null, factor: null,
          points: null, amount_eur: null, amount_basis: null, rule_status: null, checks: [],
          reason: 'same_code_as', other_mention_id: 'm1', alternatives: [] },
      ],
      added: [
        { mention_id: null, basis: 'base_fee', status: 'suggested', code: '03004', title: 'ab Beginn des 55. bis zum vollendeten 75. Lebensjahr',
          score: 0.8, quantity: 1, factor: null, points: 148, amount_eur: 19.27, amount_basis: 'ebm_orientation_value',
          rule_status: 'check_in_pvs', checks: [] },
      ],
      check: { status: 'check_in_pvs', conflicts: [], missing_context: [], check_in_pvs: [] },
      catalogue: { system: 'ebm', version: '2027Q1', kv: '52', manifest: 'sha256:abc' },
      took_ms: 412.6,
    };
    const { client, calls } = mockApi([json(200, answer)]);
    const body = {
      system: 'ebm' as const,
      kv: '52',
      specialty: '010',
      service_date: '2027-01-14',
      patient: { age_years: 64 },
      contact: { mode: 'in_person' as const, time: '10:30' },
      mentions: [
        { id: 'm1', text: 'Spirometrie', kind: 'spirometry' as const },
        { id: 'm2', text: 'Ruhe-EKG', kind: 'ecg' as const },
      ],
    };
    const res = await client.coding.billing.code(body);
    assert.equal(res.results[0]?.status, 'accepted');
    assert.equal(res.results[1]?.reason, 'included_in_base_fee');
    assert.equal(res.results[2]?.reason, 'same_code_as');
    assert.equal(res.results[2]?.other_mention_id, 'm1');
    assert.equal(res.added[0]?.basis, 'base_fee');
    assert.equal(res.check.status, 'check_in_pvs');
    const req = calls[0] as Request;
    assert.equal(req.method, 'POST');
    assert.equal(req.url, 'https://api.example.test/v1/coding/billing/code');
    assert.deepEqual(await req.json(), body);
    assert.ok(req.headers.get('idempotency-key'));
  });
});
