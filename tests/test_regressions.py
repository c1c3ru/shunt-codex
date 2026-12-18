import concurrent.futures
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmarks'))
import validate as v
import resources as sensors
import worker_eval
s = v.shunt


def cache_writer(directory, index):
    cache = s.ReadCache(directory)
    key = hashlib.sha256(str(index).encode()).hexdigest()
    cache.put(key, str(index))
    return key


class Events(unittest.TestCase):
    def lines(self, *events):
        return '\n'.join(json.dumps(e) for e in events)

    def successful(self):
        return [{'type':'item.completed', 'item':{'type':'agent_message','text':'{}'}},
                {'type':'turn.completed','usage':{'input_tokens':20,'cached_input_tokens':4,'output_tokens':2}}]

    def test_started_completed_correlation_even_without_repeated_type(self):
        output = self.lines({'type':'item.started','item':{'id':'x','type':'command_execution','command':'python3 skill read'}},
                            {'type':'item.completed','item':{'id':'x','status':'completed','exit_code':0}}, *self.successful())
        _, usage, commands, report = v.event_report(output)
        self.assertEqual(len(commands), 1)
        self.assertEqual(commands[0]['command'], 'python3 skill read')
        self.assertEqual(report['commands'][0]['status'], 'completed')
        self.assertEqual(usage['uncached_input_tokens'], 16)

    def test_null_exit_stays_unknown(self):
        self.assertEqual(v.command_status({'status':'completed','exit_code':None}), 'unknown')
        self.assertEqual(v.command_status({'status':'failed','exit_code':None}), 'failed')
        self.assertEqual(v.command_status({'status':'interrupted','exit_code':None}), 'interrupted')

    def test_approval_failure_is_not_network_or_timeout(self):
        output = self.lines({'type':'item.completed','item':{'id':'x','type':'command_execution','status':'failed',
                                 'exit_code':None,'aggregated_output':'client approval request failed: Rejected("approval request failed")'}}, *self.successful())
        report = v.event_report(output)[3]
        self.assertEqual(report['status'], 'approval_rejected')
        self.assertEqual(report['commands'][0]['status'], 'approval_rejected')
        self.assertNotIn('network_error', report['hints'])

    def test_partial_usage_survives_failure_without_private_text(self):
        output = self.lines(*self.successful(), {'type':'turn.failed','error':{'message':'/home/private-name confidential prompt'}})
        report = v.event_report(output, stderr='credential /home/private-name Connection refused')[3]
        self.assertEqual(report['usage']['input_tokens'], 20)
        self.assertEqual(report['status'], 'failed')
        self.assertIn('network_error', report['hints'])
        self.assertNotIn('private-name', json.dumps(report))
        self.assertNotIn('credential', json.dumps(report))

    def test_malformed_missing_and_multiple_turns_fail_closed(self):
        for output in ('not json', '{}', self.lines(*self.successful())+'\nnot json',
                       self.lines(*self.successful(), self.successful()[-1])):
            with self.assertRaises(ValueError):
                v.parse_events(output)

    def test_command_text_is_insufficient_success_evidence(self):
        skill=Path('/synthetic/shunt.py')
        command={'type':'command_execution','status':'completed','command':f'python3 {skill} read', 'exit_code':0,
                 'aggregated_output':'worker_input_tokens: success!'}
        self.assertFalse(v.skill_diagnostics([command],skill)['metrics_observed'])
        command['aggregated_output']=json.dumps({'content':'{}','metrics':{'worker_input_tokens':True,'worker_output_tokens':2}})
        self.assertFalse(v.skill_diagnostics([command],skill)['metrics_observed'])

    @patch.object(v.subprocess, 'Popen', side_effect=OSError('private path'))
    def test_subprocess_start_failure(self, popen):
        with self.assertRaises(v.EvaluationFailure) as caught:
            v.run_codex('prompt','model',ROOT,30)
        self.assertEqual(caught.exception.report['cause'],'subprocess_start_failed')
        self.assertNotIn('private path',str(caught.exception.report))

    @patch.object(v.os, 'killpg')
    def test_stop_group_even_after_parent_exits(self, kill):
        process=MagicMock();process.pid=123;process.poll.return_value=0
        v.stop_process(process)
        self.assertEqual([call.args[1] for call in kill.call_args_list],[v.signal.SIGTERM,v.signal.SIGKILL])
        kill.reset_mock()
        process.wait.side_effect=[subprocess.TimeoutExpired('codex',2),None]
        v.stop_process(process)
        self.assertEqual(kill.call_count,2)

    @patch.object(v, 'stop_process')
    @patch.object(v.subprocess, 'Popen')
    def test_codex_timeout_keeps_partial_usage_and_stops_children(self, popen, stop):
        process=popen.return_value
        process.returncode=-15
        process.communicate.side_effect=[subprocess.TimeoutExpired('codex',30), (self.lines(*self.successful()),'')]
        with self.assertRaises(v.EvaluationFailure) as caught:
            v.run_codex('prompt','model',ROOT,30)
        stop.assert_called_once_with(process)
        self.assertEqual(caught.exception.report['cause'],'codex_timeout')
        self.assertEqual(caught.exception.report['usage']['input_tokens'],20)
        self.assertTrue(popen.call_args.kwargs['start_new_session'])

    @patch.object(v, 'stop_process')
    @patch.object(v.subprocess, 'Popen')
    def test_cancellation(self, popen, stop):
        popen.return_value.communicate.side_effect=[KeyboardInterrupt, ('','')]
        with self.assertRaises(v.EvaluationFailure) as caught:
            v.run_codex('prompt','model',ROOT,30)
        self.assertEqual(caught.exception.report['cause'],'cancelled')
        stop.assert_called_once()

    def test_timeout_propagation_and_quoting(self):
        args=SimpleNamespace(timeout=600,ollama_model='local:7b')
        prompt=v.smoke_prompt(args,Path('/tmp/synthetic space'),Path('/tmp/skill space/shunt.py'))
        self.assertIn('--timeout 600',prompt)
        self.assertIn("'/tmp/skill space/shunt.py'",prompt)
        self.assertIn('Preserve the sandbox',prompt)

    @patch.object(v, 'run_codex')
    @patch.object(s, 'delegate')
    def test_smoke_preserves_worker_results_after_codex_failure(self, delegate, run):
        expected={'currency':'BRL','max_items':17,'retry_limit':3,'status':'queued'}
        delegate.side_effect=[{'content':json.dumps(expected),'metrics':{'worker_input_tokens':42}},
                              {'content':'def test_x():\n    assert helper_0(2) == 2'}]
        run.side_effect=v.EvaluationFailure({'status':'approval_rejected','usage':None})
        args=SimpleNamespace(ollama_model='local:7b',codex_model='model',timeout=300,codex_timeout=900,
                             skill_script=ROOT/'skills/shunt-codex/scripts/shunt.py')
        with tempfile.TemporaryDirectory() as directory:
            result=v.smoke(args,Path(directory))
        self.assertTrue(result['direct_read_correct'])
        self.assertEqual(result['worker_metrics']['worker_input_tokens'],42)
        self.assertFalse(result['skill_execution_observed'])

    def test_real_field_log_stays_closed(self):
        path=ROOT/'doctor-codex.jsonl'
        if not path.is_file():
            self.skipTest('Local private field log not in source distribution')
        report=v.event_report(path.read_text())[3]
        # The private JSONL has a failed command with null exit, but approval errors were on stderr.
        # Do not infer the approval cause from the agent's final message.
        self.assertTrue(any(c['exit_code'] is None and c['status']=='failed' for c in report['commands']))
        self.assertNotEqual(report['status'], 'approval_rejected')
        report=v.event_report(path.read_text(), stderr='client approval request failed: Rejected(approval request failed)')[3]
        self.assertEqual(report['status'], 'approval_rejected')

    @patch.object(s, 'request')
    def test_timeout_limits_rejected_before_network(self, request):
        for argv in (['smoke','--timeout','0'], ['smoke','--timeout','601'],
                     ['smoke','--timeout','600','--codex-timeout','639'],
                     ['smoke','--startup-margin','0'], ['smoke','--codex-timeout','3601']):
            with patch.object(sys,'argv',['validate.py',*argv]), patch('sys.stderr'), self.assertRaises(SystemExit) as caught:
                v.main()
            self.assertEqual(caught.exception.code,2)
        request.assert_not_called()

    def test_benchmark_incomplete_cache_and_duplicate_pairs_fail(self):
        rows=[{'iteration':i//3,'case':i%3,'arm':arm,'correct':True,'end_to_end_seconds':1,
               'codex':{'input_tokens':100 if arm=='baseline' else 60,'cached_input_tokens':10,'output_tokens':2},
               'worker_input_tokens':10,'worker_output_tokens':2} for i in range(9) for arm in ('baseline','shunt')]
        self.assertTrue(v.summarize(rows)['synthetic_gate_pass'])
        missing_identity=[{k:value for k,value in row.items() if k != 'case'} for row in rows]
        with self.assertRaises(ValueError):v.summarize(missing_identity)
        single_case=[{**row,'iteration':i//2,'case':0} for i,row in enumerate(rows)]
        self.assertFalse(v.summarize(single_case)['synthetic_gate_pass'])
        rows[-1]['codex']['cached_input_tokens']=None
        self.assertFalse(v.summarize(rows)['synthetic_gate_pass'])
        rows[-1]=rows[1].copy()
        with self.assertRaises(ValueError):v.summarize(rows)


class CacheAndMetrics(unittest.TestCase):
    def test_ttl_future_and_unsafe_entries(self):
        with tempfile.TemporaryDirectory() as temporary:
            cache=s.ReadCache(Path(temporary)/'cache');key='a'*64
            path=cache.directory/(key+'.json')
            for age in (86401,-30):
                cache.put(key,'summary'); stamp=time.time()-age; os.utime(path,(stamp,stamp))
                self.assertIsNone(cache.get(key))
            cache.put(key,'summary');path.chmod(0o644)
            self.assertIsNone(cache.get(key))

    def test_multiprocess_atomicity_and_bounded_count(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory=Path(temporary)/'cache'
            directory.mkdir(mode=0o700)
            with concurrent.futures.ProcessPoolExecutor(max_workers=4) as pool:
                keys=list(pool.map(cache_writer,[directory]*140,range(140)))
            paths=list(directory.glob('*.json'))
            self.assertEqual(len(paths),128)
            self.assertTrue(all(isinstance(json.loads(path.read_text())['content'],str) for path in paths))
            self.assertTrue(any(s.ReadCache(directory).get(key) is not None for key in keys))

    def test_cache_key_model_version_and_configuration(self):
        with tempfile.TemporaryDirectory() as temporary:
            cache=s.ReadCache(Path(temporary)/'cache')
            first=cache.key({'model':'a','options':{'num_ctx':4096}},'digest')
            for payload,digest in (({'model':'b','options':{'num_ctx':4096}},'digest'),
                                   ({'model':'a','options':{'num_ctx':8192}},'digest'),
                                   ({'model':'a','options':{'num_ctx':4096}},'other')):
                self.assertNotEqual(first,cache.key(payload,digest))
            with patch.object(s,'VERSION','future'):
                self.assertNotEqual(first,cache.key({'model':'a','options':{'num_ctx':4096}},'digest'))

    @patch.object(s,'request')
    def test_cache_write_failure_does_not_drop_worker_response(self, request):
        request.side_effect=[{'models':[{'name':'local:7b','digest':'a'}]},
                             {'done':True,'message':{'content':'ok'},'prompt_eval_count':20,'eval_count':2}]
        cache=MagicMock();cache.get.return_value=None;cache.put.side_effect=OSError('full')
        result=s.delegate('read','local:7b','summarize',[],0,10,128,cache)
        self.assertEqual(result['content'],'ok')
        self.assertTrue(result['metrics']['cache_write_failed'])

    def test_metrics_nan_bool_negative_and_missing(self):
        metrics=s.response_metrics({'prompt_eval_count':True,'eval_count':-1,'total_duration':2_000_000_000,
                                    'load_duration':float('nan')})
        self.assertIsNone(metrics['worker_input_tokens']);self.assertIsNone(metrics['worker_output_tokens'])
        self.assertEqual(metrics['total_seconds'],2)
        self.assertIsNone(metrics['load_seconds']);self.assertIsNone(metrics['eval_seconds'])

    @patch('urllib.request.build_opener')
    def test_inference_timeout_normalized(self, opener):
        import urllib.error
        for error in (TimeoutError(),urllib.error.URLError(TimeoutError())):
            opener.return_value.open.side_effect=error
            with self.assertRaisesRegex(TimeoutError,'inference_timeout'):
                s.request('/api/chat',{},1)


class Sensors(unittest.TestCase):
    def test_parsers(self):
        self.assertEqual(sensors.cpu_ticks('cpu 10 0 5 80 5 0 0 0 20 0'),(100,85))
        self.assertEqual(sensors.memory_bytes('MemTotal: 100 kB\nMemAvailable: 40 kB'),60*1024)
        self.assertEqual(sensors.gpu_values('20, 100\n40, 200')['gpu_memory_bytes'],300*1024*1024)
        for text in ('nan,100','20,nan','120,1','bad',''):
            with self.assertRaises(ValueError):sensors.gpu_values(text)

    @patch.object(sensors.subprocess,'run',side_effect=FileNotFoundError)
    def test_missing_sensors_are_null(self, run):
        values,_=sensors.snapshot(proc=Path('/nonexistent/synthetic'),pid=1)
        self.assertTrue(all(value is None for value in values.values()))
        result=sensors.aggregate([values])
        self.assertIsNone(result['gpu_memory_bytes']['mean'])
        self.assertEqual(result['gpu_memory_bytes']['available_samples'],0)

    @patch.object(sensors.subprocess,'run',side_effect=subprocess.TimeoutExpired('sensor',2))
    def test_sensor_timeout_is_safe(self, run):
        self.assertIsNone(sensors.snapshot()[0]['gpu_memory_bytes'])


class LocalExperiments(unittest.TestCase):
    def test_consecutive_repetitions_and_interleaved_control(self):
        args=SimpleNamespace(models=['a','b'],tasks=['read','draft'],repeats=3,sequence='grouped')
        plan=worker_eval.schedule(args)
        self.assertEqual(len(plan),12)
        self.assertEqual(plan[:3],[('a','read',0),('a','read',1),('a','read',2)])
        args.sequence='interleaved'
        self.assertEqual(set(plan),set(worker_eval.schedule(args)))
        self.assertNotEqual(plan,worker_eval.schedule(args))


class Distribution(unittest.TestCase):
    def test_isolated_install_refuses_overwrite_and_removes_cleanly(self):
        with tempfile.TemporaryDirectory() as temporary:
            target=Path(temporary)/'skills'
            command=['bash',str(ROOT/'install.sh'),'--target-dir',str(target)]
            first=subprocess.run(command,capture_output=True,text=True)
            self.assertEqual(first.returncode,0,first.stderr)
            content=(target/'shunt-codex/SKILL.md').read_bytes()
            second=subprocess.run(command,capture_output=True,text=True)
            self.assertNotEqual(second.returncode,0)
            self.assertEqual((target/'shunt-codex/SKILL.md').read_bytes(),content)
            import shutil
            shutil.rmtree(target/'shunt-codex')
            self.assertFalse((target/'shunt-codex').exists())
            self.assertEqual(subprocess.run(command,capture_output=True).returncode,0)

    def test_packages_reproducible_allowlisted_and_checksums(self):
        import zipfile
        spec=importlib.util.spec_from_file_location('package',ROOT/'scripts/package.py')
        package=importlib.util.module_from_spec(spec);spec.loader.exec_module(package)
        with tempfile.TemporaryDirectory() as temporary:
            first=package.build(Path(temporary)/'first')
            second=package.build(Path(temporary)/'second')
            self.assertEqual([p.read_bytes() for p in first],[p.read_bytes() for p in second])
            for path in first[:2]:
                self.assertIn(hashlib.sha256(path.read_bytes()).hexdigest(),first[2].read_text())
                with zipfile.ZipFile(path) as archive:
                    self.assertFalse(any('doctor-codex' in name or '__pycache__' in name for name in archive.namelist()))
            with zipfile.ZipFile(first[1]) as archive:
                manifest=json.loads(archive.read('plugins/shunt-codex/plugin.json'))
                self.assertEqual(manifest['version'],s.VERSION)
                marketplace=json.loads(archive.read('.agents/plugins/marketplace.json'))
                self.assertEqual(marketplace['plugins'][0]['source']['path'],'./plugins/shunt-codex')


if __name__ == '__main__':
    unittest.main()
