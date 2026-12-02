import json
from html.parser import HTMLParser
from pathlib import Path
import re
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from local_gui import LANGUAGES, LocalApp, ROOT, make_server


class LocalizationTests(unittest.TestCase):
    def test_all_languages_have_same_nonempty_keys_and_placeholders(self):
        locales=json.loads((ROOT/'web/locales.json').read_text(encoding='utf-8'))
        self.assertEqual(set(locales),LANGUAGES)
        reference=locales['en']
        for language,catalog in locales.items():
            self.assertEqual(set(catalog),set(reference),language)
            for key,value in catalog.items():
                self.assertTrue(isinstance(value,str) and value.strip(),(language,key))
                self.assertEqual(set(re.findall(r'\{\w+\}',value)),
                                 set(re.findall(r'\{\w+\}',reference[key])),(language,key))
                if language in ('en','th','ko'):
                    self.assertIsNone(re.search(r'[\u4e00-\u9fff]',value),(language,key))

    def test_all_ui_translation_references_exist(self):
        catalog=json.loads((ROOT/'web/locales.json').read_text(encoding='utf-8'))['en']
        for path in [ROOT/'web/index.html',*(ROOT/'web').glob('*.js')]:
            text=path.read_text(encoding='utf-8')
            keys=re.findall(r"\bt\('([^']+)'",text)+re.findall(r'data-i18n(?:-[\w-]+)?="([^"]+)"',text)
            for key in keys:
                self.assertIn(key,catalog,(path.name,key))

    def test_static_chinese_copy_has_translation_markers(self):
        class Parser(HTMLParser):
            def __init__(self):
                super().__init__();self.stack=[];self.unmarked=[]
            def handle_starttag(self,tag,attrs):
                attrs=dict(attrs)
                if tag not in ('input','meta','link','br','hr'):
                    self.stack.append((tag,attrs))
            def handle_endtag(self,tag):
                for index in range(len(self.stack)-1,-1,-1):
                    if self.stack[index][0]==tag:
                        del self.stack[index:];break
            def handle_data(self,text):
                if not re.search(r'[\u4e00-\u9fff]',text):return
                if any(tag in ('style','script') or 'data-i18n' in attrs or attrs.get('id')=='language-picker' for tag,attrs in self.stack):return
                self.unmarked.append(text)
        parser=Parser();parser.feed((ROOT/'web/index.html').read_text(encoding='utf-8'))
        self.assertEqual(parser.unmarked,[])

    def test_language_preference_persists_and_invalid_values_rejected(self):
        scratch=ROOT/'.runtime/tests';scratch.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as temporary:
            root=Path(temporary)
            app=LocalApp(root)
            server=make_server(app)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            base=f'http://127.0.0.1:{server.server_port}'
            headers={'X-Local-Token':app.token,'Content-Type':'application/json'}
            try:
                for language in sorted(LANGUAGES):
                    with urlopen(Request(base+'/api/preferences',data=json.dumps({'language':language}).encode(),headers=headers)) as response:
                        self.assertEqual(json.load(response)['language'],language)
                    self.assertEqual(LocalApp(root).language,language)
                    with urlopen(base+'/') as response:
                        self.assertIn(f'lang="{language}"',response.read().decode('utf-8'))
                with self.assertRaises(HTTPError):
                    urlopen(Request(base+'/api/preferences',data=b'{"language":"en"}'))
                for value in ['unknown','../en',[],None]:
                    with self.assertRaises(HTTPError):
                        urlopen(Request(base+'/api/preferences',data=json.dumps({'language':value}).encode(),headers=headers))
                with urlopen(base+'/assets/locales.js') as response:
                    self.assertIn(b'window.FNIRS_LOCALES',response.read())
            finally:
                server.shutdown();thread.join(timeout=5);server.server_close()
            (root/'.runtime/preferences.json').write_text('{"language":[]}',encoding='utf-8')
            self.assertEqual(LocalApp(root).language,'zh-CN')


if __name__=='__main__':
    unittest.main()
