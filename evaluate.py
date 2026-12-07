"""Run labeled offline scenarios through the Studio API and print a Markdown report."""
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from studio import app


def evaluate(client):
    results = []
    default = dict(entity='Build runner', property='agent_version', context='production',
                   value='1.2.4', source='Runner log', quality='direct', kind='observation',
                   excerpt='The runner reported its installed agent version.', effective='2026-03-02')

    def workspace():
        response = client.post('/studio', params={'demo': False})
        response.raise_for_status()
        return '/studio/' + response.json()['id']

    def submit(path='save', **fields):
        response = client.post(base + '/' + path, json={**default, **fields})
        response.raise_for_status()
        return response.json()

    def lookup(day, **fields):
        params = {key: default[key] for key in ('entity', 'property', 'context')}
        response = client.get(base + '/answer', params={**params, 'day': day, **fields})
        response.raise_for_status()
        return response.json()

    def check(case, expected, actual):
        results.append((case, expected, actual))

    base = workspace()
    original = submit()
    check('First build-runner inventory', 'NEW', original['decision'])
    copy = submit(source='Handbook', copied_from=original['id'])
    check('Handbook repeats the inventory', 'DUPLICATE', copy['decision'])
    check('Copied handbook has one origin', 1, copy['score_details']['independent_origins'])
    probe = submit(source='Host probe')
    check('Independent probe confirms the value', 2, probe['score_details']['independent_origins'])
    check('Refine the inventory excerpt', 'MODIFY',
          submit(kind='refinement', excerpt='Agent binary verified on disk.')['decision'])
    check('Different version on staging', 'COEXIST', submit(context='staging', value='1.24')['decision'])
    check('Production query excludes staging', ['1.2.4'], lookup('2026-03-03')['values'])
    plan = submit(kind='plan', value='1.24', effective='2026-03-08')
    check('Record a future release plan', 'PLANNED', plan['decision'])
    check('Plan alone leaves installed version unchanged', ['1.2.4'], lookup('2026-03-09')['values'])
    invalid = client.post(base + '/save', json={**default, 'kind':'migration',
                           'effective':'2026-03-08', 'confirms':plan['id']})
    check('Block confirmation with a different version', 422, invalid.status_code)
    release = submit(kind='migration', value='1.24', effective='2026-03-08', confirms=plan['id'])
    check('Completed 1.2.4 to 1.24 migration', 'REPLACE', release['decision'])
    check('Historical lookup before upgrade', ['1.2.4'], lookup('2026-03-07')['values'])
    check('Effective-day lookup returns upgraded version', ['1.24'], lookup('2026-03-08')['values'])
    submit(kind='observation', value='1.0', effective='2026-02-01', until='2026-03-02')
    check('Late February inventory applies in February', ['1.0'], lookup('2026-02-14')['values'])

    base = workspace()
    runtime = submit()
    test = submit(property='integration_test', value='passed', depends_on=[runtime['id']])
    approval = submit(property='release', value='approved', depends_on=[test['id']])
    rumor = submit(value='2.0', quality='hearsay', source='Chat message')
    check('Weak rumor against direct inventory', 'REJECT', rumor['decision'])
    disputed = submit(value='2.0', source='Field scanner')
    check('Direct reports disagree in production', 'DISPUTED', disputed['decision'])
    check('Review reaches the CI result and release approval', True,
          set(disputed['impact']) == {test['id'], approval['id']})
    submit(value='2.0', source='Wiki mirror', copied_from=disputed['id'])
    resolution = client.post(base + '/review', json={
        'event':disputed['id'], 'accept':False, 'context':'staging',
        'reason':'Asset tag belongs to the staging runner.'})
    resolution.raise_for_status()
    check('Context correction leaves production on its original value',
          ['1.2.4'], lookup('2026-03-03')['values'])
    check('Corrected scanner report is retrievable in staging', ['2.0'],
          lookup('2026-03-03', context='staging')['values'])
    preview = submit('preview', value='2.0', source='Shell probe')
    check('Corrected report and its mirror give no production bonus',
          0, preview['score_details']['corroboration_bonus'])
    return results


def main():
    with TemporaryDirectory() as folder, patch.dict(os.environ, STUDIO_DB=str(Path(folder) / 'eval.db')):
        with TestClient(app) as client:
            # Stable receipt date for all claims, independent of the machine clock.
            with patch('studio.datetime', wraps=datetime) as clock:
                clock.now.return_value = datetime(2026, 3, 20, tzinfo=timezone.utc)
                results = evaluate(client)
    print('# MemoryMesh Studio evaluation\n')
    print('Synthetic scenarios with predefined expected outcomes, run through the local FastAPI endpoints in a temporary SQLite database. '
          'Each row is one expected behavior. Rows within each workspace share earlier evidence.\n')
    print('| Scenario | Expected | Observed | Result |\n|---|---|---|---|')
    for name, expected, actual in results:
        print(f"| {name} | {expected} | {actual} | {'Pass' if actual == expected else 'Fail'} |")
    passed = sum(actual == expected for _, expected, actual in results)
    print(f'\n**{passed}/{len(results)} checks passed.**\n')
    print('Reproduce from the project folder with `python evaluate.py`. Install '
          '`requirements-studio.txt` and `httpx` first. The scenarios cover the rules engine and Studio API.')
    return int(passed != len(results))


if __name__ == '__main__':
    raise SystemExit(main())
