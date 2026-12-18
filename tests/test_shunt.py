import importlib.util
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('shunt', Path(__file__).resolve().parents[1] / 'skills/shunt-codex/scripts/shunt.py')
shunt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shunt)

class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
    def create(self, name, text='print(1)'):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p
    def test_read(self):
        self.create('src/main.py')
        files, size = shunt.collect(self.root, ['src/main.py'])
        self.assertEqual(files[0]['content'], 'print(1)')
        self.assertEqual(size, 8)
    def test_escape(self):
        for name in ('../main.py', '/etc/example.txt'):
            with self.assertRaises(ValueError): shunt.collect(self.root, [name])
    def test_hidden(self):
        with self.assertRaises(ValueError): shunt.collect(self.root, ['.env.txt'])
    def test_secret_name(self):
        with self.assertRaises(ValueError): shunt.collect(self.root, ['credentials.py'])
    def test_secret_content(self):
        self.create('main.py', 'password = "123456789"')
        with self.assertRaises(ValueError): shunt.collect(self.root, ['main.py'])
    def test_symlink(self):
        self.create('main.py'); (self.root/'link.py').symlink_to('main.py')
        with self.assertRaises(OSError): shunt.collect(self.root, ['link.py'])
    def test_directory_symlink(self):
        self.create('src/main.py'); (self.root/'link').symlink_to('src', target_is_directory=True)
        with self.assertRaises(OSError): shunt.collect(self.root, ['link/main.py'])
    def test_hardlink(self):
        p=self.create('main.py'); os.link(p,self.root/'link.py')
        with self.assertRaises(ValueError): shunt.collect(self.root, ['main.py'])
    def test_limit(self):
        self.create('large.py', 'x' * (shunt.MAX_BYTES+1))
        with self.assertRaises(ValueError): shunt.collect(self.root, ['large.py'])
    def test_binary(self):
        self.create('main.py', '\x00')
        with self.assertRaises(ValueError): shunt.collect(self.root, ['main.py'])
    def test_duplicate(self):
        self.create('main.py')
        with self.assertRaises(ValueError): shunt.collect(self.root, ['main.py','main.py'])
    def test_extension(self):
        with self.assertRaises(ValueError): shunt.collect(self.root, ['main.exe'])

class Worker(unittest.TestCase):
    def call(self, model='local:7b', mode='read'):
        return shunt.delegate(mode,model,'Describe this file',[{'path':'a.py','content':'x=1'}],3,10,128)
    @patch.object(shunt,'request')
    def test_metrics(self, req):
        req.side_effect=[{'models':[{'name':'local:7b'}]},{'done':True,'message':{'content':'x is 1'},'prompt_eval_count':42,'eval_count':5}]
        result=self.call()
        self.assertEqual(result['metrics']['worker_input_tokens'],42)
        self.assertFalse(req.call_args.args[1]['stream'])
    @patch.object(shunt,'request')
    def test_json_output_context(self, req):
        req.side_effect=[{'models':[{'name':'local:7b'}]},{'done':True,'message':{'content':'{"x":1}'}}]
        shunt.delegate('read','local:7b','Return JSON',[{'path':'a.py','content':'x=1'}],3,10,128,json_output=True,num_ctx=16384)
        payload=req.call_args.args[1]
        self.assertEqual(payload['format'],'json'); self.assertEqual(payload['options']['num_ctx'],16384)
        self.assertEqual(payload['options']['temperature'],0)
    @patch.object(shunt,'request')
    def test_draft(self, req):
        req.side_effect=[{'models':[{'name':'local:7b'}]},{'done':True,'message':{'content':'def test_x(): pass'}}]
        self.assertIn('def test_x',self.call(mode='draft')['content'])
    @patch.object(shunt,'request')
    def test_no_model(self, req):
        req.return_value={'models':[]}
        with self.assertRaises(ValueError): self.call()
        self.assertEqual(req.call_count,1)
    @patch.object(shunt,'request')
    def test_cloud_rejected(self, req):
        with self.assertRaises(ValueError): self.call('some:cloud')
        req.assert_not_called()
    @patch.object(shunt,'request')
    def test_truncation(self, req):
        req.side_effect=[{'models':[{'name':'local:7b'}]},{'done':True,'done_reason':'length','message':{'content':'partial'}}]
        with self.assertRaises(ValueError): self.call()
    @patch.object(shunt,'request')
    def test_empty(self, req):
        req.side_effect=[{'models':[{'name':'local:7b'}]},{'done':True,'message':{'content':''}}]
        with self.assertRaises(ValueError): self.call()
    @patch.object(shunt,'request')
    def test_doctor(self, req):
        req.return_value={'models':[{'name':'local:7b'}]}
        with patch('builtins.print'): self.assertEqual(shunt.main(['doctor','--model','local:7b']),0)
    @patch.object(shunt,'request',side_effect=OSError('offline'))
    def test_offline(self, req):
        with patch('builtins.print'): self.assertEqual(shunt.main(['doctor']),1)

if __name__ == '__main__': unittest.main()
