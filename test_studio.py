"""Offline integration checks. Run with python -m unittest -v test_studio."""
import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from studio import app


class StudioTest(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env=patch.dict(os.environ,STUDIO_DB=os.path.join(folder.name,'demo.db'))
        env.start()
        self.addCleanup(env.stop)
        self.client=TestClient(app)
        self.base='/studio/'+self.client.post('/studio').json()['id']
        self.claim=dict(entity='Server A',property='python_version',context='production',
                        value='3.12',effective='2026-11-20',source='Deployment',quality='direct',
                        excerpt='Python 3.12 completed rollout',kind='migration')

    def send(self,path,**kwargs):
        response=self.client.post(self.base+'/'+path,json={**self.claim,**kwargs})
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    def ask(self,**kwargs):
        params=dict(entity='Server A',property='python_version',context='production',day='2026-11-22')
        return self.client.get(self.base+'/answer',params={**params,**kwargs}).json()

    def test_preview_commit_time_and_impact(self):
        preview=self.send('preview')
        self.assertEqual(preview['decision'],'REPLACE')
        self.assertEqual(len(preview['impact']),2)
        self.assertEqual(self.ask()['values'],['3.10'])
        self.send('save',revision=preview['revision'])
        self.assertEqual(self.ask()['values'],['3.12'])
        self.assertEqual(self.ask(known='2026-11-02')['values'],['3.10'])
        self.assertEqual(self.ask(day='2026-11-19')['values'],['3.10'])
        self.assertTrue(self.ask(property='deployment')['needs_reassessment'])
        self.assertEqual(self.client.post(self.base+'/save',json={**self.claim,'revision':3}).status_code,409)

    def test_dispute_review_context_and_history(self):
        r=self.send('save',kind='observation')
        self.assertEqual(r['decision'],'DISPUTED')
        self.assertEqual(self.ask()['values'],['3.10','3.12'])
        result=self.client.post(self.base+'/review',json=dict(event=r['id'],accept=False,context='staging',reason='Verified scan label'))
        self.assertEqual(result.status_code,200)
        self.assertEqual(self.ask()['values'],['3.10'])
        self.assertEqual(self.ask(context='staging')['values'],['3.12'])
        self.assertFalse(self.ask(property='deployment')['needs_reassessment'])

    def test_provenance_and_confidence(self):
        r=self.client.get(self.base).json()[0]
        a=self.send('save',value='3.10',kind='observation',source='Wiki',copied_from=r['id'])
        b=self.send('save',value='3.10',kind='observation',source='Probe')
        self.assertEqual(a['decision'],'DUPLICATE')
        self.assertEqual(a['origin'],r['source'])
        self.assertEqual(len(a['corroborating_origins']),1)
        self.assertGreater(b['score'],a['score'])
        self.assertEqual(self.send('save',quality='hearsay',kind='observation')['decision'],'REJECT')
        self.assertEqual(self.ask()['values'],['3.10'])

    def test_planned_then_completed(self):
        plan=self.send('save',kind='plan')
        self.assertEqual(self.ask()['values'],['3.10'])
        self.assertEqual(self.ask()['plans'][0]['id'],plan['id'])
        self.send('save',confirms=plan['id'])
        self.assertFalse(self.ask()['plans'])
        self.assertEqual(self.ask()['values'],['3.12'])

    def test_ranges_refinement_and_shared_property(self):
        self.assertEqual(self.send('save',value='3.10',kind='refinement')['decision'],'MODIFY')
        self.assertEqual(self.send('save',context='staging',until='2026-11-22')['decision'],'COEXIST')
        self.assertFalse(self.ask(context='staging')['values'])
        self.assertEqual(self.send('save',kind='observation',multiple=True)['decision'],'COEXIST')
        self.assertEqual(self.ask()['values'],['3.10','3.12'])

    def test_late_earlier_record(self):
        self.send('save')
        self.send('save',effective='2026-10-01',until='2026-11-01',value='3.9',kind='observation')
        self.assertEqual(self.ask(day='2026-10-10')['values'],['3.9'])
        self.assertEqual(self.ask()['values'],['3.12'])

    def test_workspace_isolation_import_and_static_assets(self):
        raw=self.client.get(self.base).json()
        imported='/studio/'+self.client.post('/studio-import',json={'events':raw}).json()['id']
        self.send('save')
        self.assertEqual(self.client.get(imported).json(),raw)
        self.assertIn('Conflict simulator',self.client.get('/').text)
        self.assertEqual(self.client.get('/assets/app.js').status_code,200)

    def test_version_components_in_decisions_history_and_plans(self):
        self.send('save',value='3.1.2',effective='2026-11-10',source='Legacy inventory')
        plan = self.send('save',kind='plan')
        invalid = self.client.post(self.base+'/save', json={
            **self.claim, 'value':'3.1.2', 'confirms':plan['id']
        })
        self.assertEqual(invalid.status_code, 422)
        preview = self.send('preview', confirms=plan['id'])
        self.assertEqual(preview['decision'], 'REPLACE')
        self.assertEqual(preview['corroborating_origins'], ['deployment'])
        self.send('save', confirms=plan['id'], revision=preview['revision'])
        self.assertEqual(self.ask(day='2026-11-19')['values'], ['3.1.2'])
        self.assertEqual(self.ask()['values'], ['3.12'])
        self.assertEqual(self.send('preview')['decision'], 'DUPLICATE')

    def test_review_excludes_rejected_report_and_copies_but_keeps_independent_evidence(self):
        dispute = self.send('save',kind='observation',source='Inventory')
        copy = self.send('save',kind='observation',source='Wiki',copied_from=dispute['id'])
        self.send('save',kind='observation',source='Mirror',copied_from=copy['id'])
        self.send('save',kind='observation',source='Other probe')
        result = self.client.post(self.base+'/review',json={
            'event':dispute['id'], 'accept':False, 'reason':'Wrong server'
        })
        self.assertEqual(result.status_code, 200, result.text)
        evidence = self.send('preview',kind='observation',source='New probe')
        self.assertEqual(evidence['corroborating_origins'], ['newprobe','otherprobe'])
        self.assertEqual(evidence['score_details']['corroboration_bonus'], 0.075)
        later_copy = self.send('preview',kind='observation',source='Another wiki',copied_from=copy['id'])
        self.assertEqual(later_copy['corroborating_origins'], ['otherprobe'])

    def test_reviewed_rival_is_still_evidence_outside_the_reviewed_period(self):
        dispute = self.send('save',kind='observation',until='2026-11-25')
        result = self.client.post(self.base+'/review',json={
            'event':dispute['id'], 'accept':True, 'reason':'Verified temporary rollout'
        })
        self.assertEqual(result.status_code, 200, result.text)
        def origins(start, end):
            return self.send('preview',kind='observation',value='3.10',source='Probe',
                             effective=start,until=end)['corroborating_origins']
        self.assertEqual(origins('2026-11-20','2026-11-25'), ['probe'])
        self.assertEqual(origins('2026-11-05','2026-11-10'), ['probe','runtimeinventory'])
        self.assertEqual(origins('2026-11-25','2026-11-30'), ['probe','runtimeinventory'])
        self.assertEqual(origins('2026-11-22','2026-11-28'), ['probe','runtimeinventory'])

    def test_context_correction_supports_only_the_corrected_context(self):
        dispute = self.send('save',kind='observation',source='Inventory')
        result = self.client.post(self.base+'/review',json={
            'event':dispute['id'], 'accept':False, 'context':'staging', 'reason':'Wrong label'
        })
        self.assertEqual(result.status_code, 200, result.text)
        corrected = self.client.get(self.base).json()[-1]
        self.assertEqual(corrected['corroborating_origins'], ['inventory'])
        for context, expected in [('production',['probe']), ('staging',['inventory','probe'])]:
            decision = self.send('preview',kind='observation',source='Probe',context=context)
            self.assertEqual(decision['corroborating_origins'], expected)

    def test_copy_cannot_reintroduce_rejected_evidence(self):
        dispute = self.send('save',kind='observation',source='Scanner')
        result = self.client.post(self.base+'/review',json={
            'event':dispute['id'], 'accept':False, 'reason':'Incorrect host'
        })
        self.assertEqual(result.status_code, 200, result.text)
        rejected = self.send('save', source='Wiki', copied_from=dispute['id'])
        self.assertEqual(rejected['decision'], 'REJECT')
        self.assertEqual(rejected['score'], 0)
        self.assertEqual(rejected['score_details']['origin_names'], [])
        self.assertEqual(rejected['score_details']['corroboration_bonus'], 0)
        self.assertEqual(self.ask()['values'], ['3.10'])
        independent = self.send('preview',source='Runner log')
        self.assertEqual(independent['decision'], 'REPLACE')
        self.assertEqual(independent['score_details']['origin_names'], ['Runner log'])
        rumor = self.send('save',source='Chat',quality='hearsay',kind='observation')
        self.assertEqual(rumor['decision'], 'REJECT')
        self.assertEqual(self.send('preview',source='Copy',copied_from=rumor['id'])['score'], 0)
