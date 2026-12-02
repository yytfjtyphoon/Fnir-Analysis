import json
import os
from pathlib import Path
import tempfile
import time
import threading
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from local_gui import LocalApp, ROOT, make_server
from pipeline import analyze
from run_store import RunStore
from runtime_estimate import calibrate, estimate, workload
from test_pipeline import fixture


class RunFeaturesTests(unittest.TestCase):
    def setUp(self):
        scratch=ROOT/'.runtime'/'tests'
        scratch.mkdir(exist_ok=True,parents=True)
        self.temp=tempfile.TemporaryDirectory(dir=scratch)
        self.root=Path(self.temp.name)
        self.app=LocalApp(self.root)
        fixture(self.app.input/'a.nirs')
        fixture(self.app.input/'b.nirs',2)
        self.config={'groups':[{'name':'G','files':['a.nirs','b.nirs']}], 'foi':False}

    def tearDown(self):
        self.temp.cleanup()

    def test_legacy_results_survive_restart_and_preview_is_not_truncated(self):
        path=analyze(self.config,self.app.input,self.app.output,lambda _:None)
        original=path.read_bytes()
        first=self.app.store.listing()
        second=RunStore(self.root).listing()
        self.assertEqual(first,second)
        preview=self.app.store.preview(first[0]['id'])
        self.assertEqual(preview['totalRecordCount'],4)
        self.assertNotIn('records',preview['groups'][0])
        curve=self.app.store.curve(first[0]['id'],0,1,2,1,2)
        expected=json.loads(original)['groups'][0]['records'][1]
        self.assertEqual(curve,expected)
        self.assertEqual(path.read_bytes(),original)
        with self.assertRaises(ValueError):
            self.app.store.curve(first[0]['id'],0,1,2,999,1)

    def test_delete_only_recycles_result_and_metadata(self):
        path=analyze(self.config,self.app.input,self.app.output,lambda _:None)
        row=self.app.store.listing()[0]
        row['configFile']='gui_'+('a'*32)+'.local.json'
        config_path=self.root/'.runtime'/row['configFile']
        config_path.write_text('{}')
        self.app.store.save(row)
        source=(self.app.input/'a.nirs').read_bytes()
        with patch('run_store.recycle_file') as recycle:
            self.app.store.delete(row['id'])
            self.assertEqual([x.args[0] for x in recycle.call_args_list], [path.resolve(),config_path.resolve(),self.app.store.path(row['id'])])
        self.assertEqual((self.app.input/'a.nirs').read_bytes(),source)
        for value in ['../outside','../../input/a.nirs','x/y','C:\\outside']:
            with self.assertRaises(ValueError):
                self.app.store.delete(value)

    def test_running_record_protected_and_stale_record_interrupted(self):
        row={'id':'active','state':'running','ownerPid':os.getpid(),'createdAt':'2026-01-01'}
        self.app.store.save(row)
        with self.assertRaisesRegex(ValueError,'运行'):
            self.app.store.delete('active')
        with patch('run_store.process_alive',return_value=False):
            self.assertEqual(self.app.store.listing()[0]['state'],'interrupted')
        self.assertEqual(RunStore(self.root).get('active')['state'],'interrupted')

    def test_malformed_index_does_not_hide_other_runs(self):
        self.app.store.save({'id':'good','state':'failed','createdAt':'2026-01-01'})
        (self.app.store.folder/'damaged.json').write_text('{')
        self.assertEqual(len(self.app.store.listing()),1)

    def test_estimate_uses_file_dimensions_and_scales_with_work(self):
        _,groups=workload(self.config,self.app.input)
        self.assertEqual(groups[0]['records'],4)
        calibration={'samples':96,'prepareSeconds':.1,'pairSeconds':.05,'workers':1,
                     'frequencyCount':80,'cacheMB':100,'bytesPerSignal':2000,'measuredAt':time.time()}
        with patch('runtime_estimate.calibrate',return_value=calibration):
            first=estimate({**self.config,'channels':[1]},self.app.input,self.root/'.runtime',refresh=True)
            second=estimate(self.config,self.app.input,self.root/'.runtime',refresh=True)
        self.assertGreater(second['seconds'],first['seconds'])
        self.assertLess(first['lowSeconds'],first['seconds'])
        self.assertGreater(first['highSeconds'],first['seconds'])

    def test_history_calibration_does_not_transfer_to_another_device(self):
        calibration={'samples':96,'prepareSeconds':.1,'pairSeconds':.05,'workers':1,
                     'frequencyCount':80,'cacheMB':100,'bytesPerSignal':2000,'measuredAt':time.time()}
        with patch('runtime_estimate.calibrate',return_value=calibration):
            base=estimate(self.config,self.app.input,self.root/'.runtime',refresh=True)
            record={'state':'finished','estimate':base,'summary':{'elapsedSeconds':base['seconds']*2}}
            learned=estimate(self.config,self.app.input,self.root/'.runtime',[record])
            self.assertEqual(learned['historySamples'],1)
            self.assertEqual(learned['seconds'],base['seconds']*2)
            record['estimate']['device']['deviceKey']='another-device'
            separate=estimate(self.config,self.app.input,self.root/'.runtime',[record])
            self.assertEqual(separate['historySamples'],0)

    def test_live_remaining_updates_and_never_claims_completion(self):
        self.app.job={'state':'running','startedEpoch':time.time()-20,
                      'estimate':{'seconds':100,'foiSeconds':10,'groups':[{'name':'G','seconds':80}]},
                      'progress':{'phase':'ibc','group':'G','complete':20,'total':100,'elapsed':20}}
        status=self.app.snapshot()
        self.assertEqual(status['state'],'running')
        self.assertEqual(status['remainingSeconds'],[90*.65,90*1.5])
        self.app.job['progress']={'phase':'foi','startedEpoch':time.time()-1000}
        status=self.app.snapshot()
        self.assertNotIn('remainingSeconds',status)
        self.assertIn('超过预估',status['etaSource'])

    def test_mac_estimate_measures_reference_cost_for_every_pair(self):
        with patch('runtime_estimate.sys.platform', 'darwin'), \
                patch('runtime_estimate._pair', side_effect=AssertionError('Wrong benchmark engine')):
            measured = calibrate(96, .128, (.0099, 2.01), 1024)
        self.assertEqual(measured['engine'], 'reference-uncached')
        self.assertEqual(measured['prepareSeconds'], 0)
        self.assertEqual(measured['workers'], 1)
        self.assertGreater(measured['pairSeconds'], 0)

    def test_http_history_preview_curve_export_and_protection(self):
        path=analyze(self.config,self.app.input,self.app.output,lambda _:None)
        server=make_server(self.app)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        base=f'http://127.0.0.1:{server.server_port}'
        headers={'X-Local-Token':self.app.token}
        def get(route):
            with urlopen(Request(base+route,headers=headers),timeout=5) as response:
                return json.load(response)
        try:
            with urlopen(base+'/assets/results.js') as response:
                self.assertIn(b'lineChart',response.read())
            with self.assertRaises(HTTPError):
                urlopen(base+'/api/runs')
            row=get('/api/runs')[0]
            self.assertEqual(get('/api/results/'+row['id'])['totalRecordCount'],4)
            curve=get('/api/curve/'+row['id']+'?group=0&a=1&b=2&x=2&y=1')
            self.assertEqual(curve['channelPair'],[2,1])
            self.assertEqual(get('/api/export/'+row['id']),json.loads(path.read_text()))
            self.app.job={'id':row['id'],'state':'running','lines':[],'result':None}
            with self.assertRaises(HTTPError):
                urlopen(Request(base+'/api/delete',data=json.dumps({'id':row['id']}).encode(),headers=headers))
            self.app.job={'state':'idle','lines':[],'result':None}
            with self.assertRaises(HTTPError):
                urlopen(Request(base+'/api/delete',data=b'[]',headers=headers))
            with self.assertRaises(HTTPError):
                urlopen(Request(base+'/api/delete',data=b'{"id":"../outside"}',headers=headers))
            self.assertTrue(path.exists())
        finally:
            server.shutdown();thread.join(timeout=5);server.server_close()


if __name__=='__main__':
    unittest.main()
