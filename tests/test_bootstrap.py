import json
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import bootstrap
from run_store import recycle_file


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        scratch = bootstrap.ROOT / '.runtime/tests'
        scratch.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.venv = self.root / '.venv'
        self.venv.mkdir()
        (self.root / 'requirements.txt').write_text('numpy==2.2.6\nscipy==1.15.3\nh5py==3.15.1\n')
        self.info = {'version': [3, 11], 'bits': 64, 'gilDisabled': False, 'prefix': str(self.venv)}
        self.ready = [{'name': n, 'expected': v, 'state': 'ready'} for n, v in
                      bootstrap.requirements(self.root / 'requirements.txt')]
        self.addCleanup(patch.stopall)
        patch.dict(os.environ).start()

    def prepare(self, first):
        reports = iter([first, self.ready])
        calls = []

        def command(args, **kwargs):
            args = [str(arg) for arg in args]
            calls.append(args)
            output = json.dumps(next(reports)) if bootstrap.DEPENDENCIES in args else ''
            return subprocess.CompletedProcess(args, 0, output, '')

        with patch('bootstrap.inspect_python', return_value=self.info), \
                patch('bootstrap.run', side_effect=command), \
                patch('bootstrap.ensure_installer'):
            bootstrap.prepare_environment(self.root)
        return calls

    def test_ready_environment_never_installs_or_contacts_package_index(self):
        calls = self.prepare(self.ready)
        self.assertFalse(any('install' in args for args in calls))
        self.assertFalse(any('venv' in args for args in calls))
        self.assertTrue(any('check' in args for args in calls))

    def test_only_missing_and_mismatched_packages_are_installed(self):
        report = [dict(item) for item in self.ready]
        report[0]['state'] = 'version'
        report[2]['state'] = 'missing'
        installs = [args for args in self.prepare(report) if 'install' in args]
        self.assertEqual(len(installs), 1)
        self.assertIn('numpy==2.2.6', installs[0])
        self.assertIn('h5py==3.15.1', installs[0])
        self.assertNotIn('scipy==1.15.3', installs[0])
        self.assertNotIn('--force-reinstall', installs[0])

    def test_broken_package_is_reinstalled_without_replacing_ready_packages(self):
        report = [dict(item) for item in self.ready]
        report[1]['state'] = 'broken'
        installs = [args for args in self.prepare(report) if 'install' in args]
        self.assertEqual(len(installs), 1)
        self.assertIn('--force-reinstall', installs[0])
        self.assertIn('--no-deps', installs[0])
        self.assertEqual(installs[0][-1], 'scipy==1.15.3')

    def test_broken_environment_is_preserved_and_data_untouched(self):
        (self.venv / 'marker').write_text('previous environment')
        (self.root / 'input').mkdir()
        source = self.root / 'input/source.nirs'
        source.write_bytes(b'untouched')
        reports = iter([None, self.info])

        def command(args, **kwargs):
            if 'venv' in args:
                Path(args[-1]).mkdir()
            return subprocess.CompletedProcess(args, 0, json.dumps(self.ready), '')

        with patch('bootstrap.inspect_python', side_effect=lambda _: next(reports)), \
                patch('bootstrap.run', side_effect=command), \
                patch('bootstrap.ensure_installer'):
            bootstrap.prepare_environment(self.root)
        backups = list((self.root / '.runtime').glob('venv-backup-*'))
        self.assertEqual(len(backups), 1)
        self.assertEqual((backups[0] / 'marker').read_text(), 'previous environment')
        self.assertEqual(source.read_bytes(), b'untouched')

    def test_second_installer_is_rejected_until_lock_released(self):
        with bootstrap.setup_lock(self.root):
            with self.assertRaisesRegex(RuntimeError, 'Another launcher'):
                with bootstrap.setup_lock(self.root):
                    self.fail('Concurrent installer acquired the lock')
        with bootstrap.setup_lock(self.root):
            pass

    def test_refuses_redirected_environment_folder(self):
        with patch.object(Path, 'is_symlink', return_value=True):
            with self.assertRaisesRegex(RuntimeError, 'redirected'):
                bootstrap.managed_folder(self.root, '.venv')

    def test_ready_packages_do_not_trigger_pip_upgrade_download(self):
        with patch('bootstrap.subprocess.run', return_value=subprocess.CompletedProcess([], 0)), \
                patch('bootstrap.urlopen') as download:
            bootstrap.ensure_installer('python', self.root, False)
            download.assert_not_called()

    def test_rejects_tampered_installer_wheel_before_execution(self):
        with patch('bootstrap.subprocess.run', return_value=subprocess.CompletedProcess([], 0)), \
                patch('bootstrap.run', return_value=subprocess.CompletedProcess([], 0, '21.2.3')) as command, \
                patch('bootstrap.urlopen', return_value=io.BytesIO(b'not the official wheel')):
            with self.assertRaisesRegex(RuntimeError, 'checksum mismatch'):
                bootstrap.ensure_installer('python', self.root, True)
            self.assertEqual(command.call_count, 1)  # Version read only; no installer executed.

    @unittest.skipUnless(os.name == 'nt', 'Windows registry proxy settings')
    def test_system_https_destination_proxy_uses_http_connect_transport(self):
        with patch.dict(os.environ, {}, clear=True), \
                patch('bootstrap.getproxies', return_value={'https': 'https://proxy.invalid:8080'}), \
                patch('winreg.OpenKey'), \
                patch('winreg.QueryValueEx', side_effect=[(1, 0), ('https=proxy.invalid:8080', 0)]):
            self.assertEqual(bootstrap.package_environment()['HTTPS_PROXY'], 'http://proxy.invalid:8080')

    def test_macos_trash_passes_filename_as_argument_and_propagates_failure(self):
        path = self.root / 'quote" and space.json'
        with patch('run_store.sys.platform', 'darwin'), patch('run_store.subprocess.run') as command:
            recycle_file(path)
            self.assertEqual(command.call_args.args[0][-1], str(path.resolve()))
            self.assertNotIn(path.name, command.call_args.args[0][2])
            command.side_effect = subprocess.CalledProcessError(1, 'osascript')
            with self.assertRaises(ValueError):
                recycle_file(path)


if __name__ == '__main__':
    unittest.main()
