import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('validation',ROOT/'benchmarks/validate.py')
v=importlib.util.module_from_spec(spec); spec.loader.exec_module(v)
s=v.shunt

class Benchmark(unittest.TestCase):
    def events(self, usage=None):
        return '\n'.join(map(json.dumps,[{'type':'item.completed','item':{'type':'agent_message','text':'{}'}},{'type':'turn.completed','usage':usage or {'input_tokens':100,'cached_input_tokens':40,'output_tokens':10}}]))
    def test_usage(self):
        answer,usage,commands=v.parse_events(self.events()); self.assertEqual(answer,'{}'); self.assertEqual(usage['input_tokens'],100); self.assertEqual(commands,[])
    def test_usage_absent(self):
        with self.assertRaises(ValueError): v.parse_events('{}')
    def test_usage_invalid(self):
        with self.assertRaises(ValueError): v.parse_events(self.events({'input_tokens':2,'cached_input_tokens':3,'output_tokens':1}))
    def test_failed_turn(self):
        with self.assertRaises(ValueError): v.parse_events(self.events()+'\n{"type":"turn.failed"}')
    def test_fixture(self):
        with tempfile.TemporaryDirectory() as t:
            source,expected=v.fixture(Path(t),1); self.assertGreater(len(source.splitlines()),350); self.assertEqual(expected['currency'],'EUR')
    def test_grade(self):
        self.assertTrue(v.grade('{"x":1}',{'x':1})); self.assertFalse(v.grade('{"x":true}',{'x':1})); self.assertFalse(v.grade('maybe',{'x':1}))
    def test_read_diagnostics(self):
        self.assertEqual(v.read_diagnostics('```json', {'x':1})['json_object'], False)
        self.assertEqual(v.read_diagnostics('{"x":true,"y":2}', {'x':1})['mismatched_fields'], ['x'])
        self.assertEqual(v.read_diagnostics('{"x":1}', {'x':1})['mismatched_fields'], [])
    def test_skill_diagnostics(self):
        skill = Path('/home/test/.agents/skills/shunt-codex/scripts/shunt.py')
        item = {'type':'command_execution','command':f'python3 {skill} read --root .','exit_code':1,'aggregated_output':'Operation not permitted'}
        result = v.skill_diagnostics([item],skill)
        self.assertTrue(result['attempted']); self.assertFalse(result['metrics_observed']); self.assertTrue(result['network_or_permission_error_hint'])
        item.update(status='completed',exit_code=0,aggregated_output=json.dumps({'content':'ok','metrics':{'worker_input_tokens':10,'worker_output_tokens':2}}))
        self.assertTrue(v.skill_diagnostics([item],skill)['metrics_observed'])
        self.assertFalse(v.skill_diagnostics([],skill)['attempted'])
    def test_draft(self):
        self.assertTrue(v.grade_draft('def test_helper():\n    assert helper_0(2) == 2')); self.assertFalse(v.grade_draft('def test_helper():\n    pass'))
    def rows(self):
        return [{'iteration':i//3,'case':i%3,'arm':a,'correct':True,'end_to_end_seconds':2,'codex':{'input_tokens':100 if a=='baseline' else 60,'cached_input_tokens':10,'output_tokens':10},'worker_input_tokens':0 if a=='baseline' else 200,'worker_output_tokens':0 if a=='baseline' else 10} for i in range(9) for a in ('baseline','shunt')]
    def test_gate(self):
        result=v.summarize(self.rows()); self.assertEqual(result['codex_input_reduction_pct'],40); self.assertTrue(result['synthetic_gate_pass'])
    def test_gate_quality(self):
        rows=self.rows(); rows[-1]['correct']=False; self.assertFalse(v.summarize(rows)['synthetic_gate_pass'])
    def test_gate_sample_size(self):
        self.assertFalse(v.summarize(self.rows()[:2])['synthetic_gate_pass'])
    def test_gate_missing_metrics(self):
        rows=self.rows(); rows[-1]['worker_input_tokens']=None; self.assertFalse(v.summarize(rows)['synthetic_gate_pass'])
    def test_incomplete(self):
        with self.assertRaises(ValueError): v.summarize(self.rows()[:-1])

class Cache(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.cache=s.ReadCache(Path(self.tmp.name)/'cache')
    def model(self,digest='a'):
        return {'models':[{'name':'local:7b','digest':digest}]}
    def response(self):
        return {'done':True,'message':{'content':'summary'},'prompt_eval_count':20,'eval_count':5}
    def call(self,content='x=1',mode='read'):
        return s.delegate(mode,'local:7b','summarize',[{'path':'a.py','content':content}],len(content),10,128,self.cache)
    @patch.object(s,'request')
    def test_hit(self,req):
        req.side_effect=[self.model(),self.response(),self.model()]; self.assertFalse(self.call()['metrics']['cache_hit']); hit=self.call(); self.assertTrue(hit['metrics']['cache_hit']); self.assertEqual(hit['metrics']['worker_input_tokens'],0); self.assertEqual(req.call_count,3)
    @patch.object(s,'request')
    def test_content_change(self,req):
        req.side_effect=[self.model(),self.response(),self.model(),self.response()]; self.call(); self.assertFalse(self.call('x=2')['metrics']['cache_hit'])
    @patch.object(s,'request')
    def test_digest_change(self,req):
        req.side_effect=[self.model('a'),self.response(),self.model('b'),self.response()]; self.call(); self.assertFalse(self.call()['metrics']['cache_hit'])
    @patch.object(s,'request')
    def test_draft_not_cached(self,req):
        req.side_effect=[self.model(),self.response(),self.model(),self.response()]; self.call(mode='draft'); self.assertFalse(self.call(mode='draft')['metrics']['cache_hit']); self.assertFalse(list(self.cache.directory.glob('*.json')))
    def test_corrupt_cache(self):
        key='a'*64; self.cache.put(key,'ok'); (self.cache.directory/(key+'.json')).write_text('not json'); self.assertIsNone(self.cache.get(key))
    def test_private_dir(self):
        public=Path(self.tmp.name)/'public'; public.mkdir(mode=0o755)
        with self.assertRaises(ValueError): s.ReadCache(public)
    def test_remote_models(self):
        self.assertEqual(s.local_models({'models':[{'name':'x:cloud'},{'name':'x:7b','remote_host':'example'},{'name':'y:7b'}]}),[{'name':'y:7b'}])

if __name__=='__main__': unittest.main()
