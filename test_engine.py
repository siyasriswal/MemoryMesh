import unittest

from engine import answer, decide


class EngineTests(unittest.TestCase):
    def test_migration_and_conflict(self):
        rows = []

        def add(value, day, kind):
            claim = dict(entity='Server A', property='python_version', context='production',
                         value=value, effective=day, kind=kind, source='log', origin='log', depends_on=[])
            result = decide(rows, claim)
            rows.append(dict(result, id=str(len(rows)), recorded=day, excerpt=value))
            return result['decision']

        self.assertEqual(add('3.10', '2026-11-01', 'observation'), 'NEW')
        self.assertEqual(add('3.12', '2026-11-20', 'migration'), 'REPLACE')
        self.assertEqual(answer(rows, rows[0], '2026-11-10', '2026-11-30')['values'], ['3.10'])
        self.assertEqual(add('3.10', '2026-11-22', 'observation'), 'DISPUTED')
        self.assertEqual(answer(rows, rows[0], '2026-11-23', '2026-11-30')['values'], ['3.10','3.12'])

    def test_scoring_accepts_legacy_review_without_closure_metadata(self):
        # Early journals identify the dispute and verdict but have no explicit closures.
        first = dict(id='a', entity='Server A', property='runtime', context='prod',
                     value='1.0', effective='2026-01-01', kind='observation', decision='NEW',
                     source='Log', origin='Log', parents=[], depends_on=[])
        rival = dict(first, id='b', value='2.0', source='Probe', origin='Probe',
                     decision='DISPUTED', parents=['a'])
        review = dict(rival, id='c', decision='REVIEW', verified=False, review_of='b')
        incoming = {k:v for k,v in rival.items() if k not in ('id','decision','parents')}
        incoming.update(source='New inventory', origin='New inventory')
        result = decide([first, rival, review], incoming)
        self.assertEqual(result['corroborating_origins'], ['newinventory'])
