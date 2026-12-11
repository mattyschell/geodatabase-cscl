import builtins
import datetime
import importlib
import io
import os
import runpy
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from qa import addresspoint


class AddresspointSqlTests(unittest.TestCase):
    def test_zipcode_check_uses_schema_and_reports_editor_details(self):
        sql = addresspoint.fetchsql('zipcode', 'CSCL')
        self.assertIn('from CSCL.addresspoint_evw a', sql)
        self.assertIn('where a.zipcode is null', sql)
        self.assertIn("to_char(a.addresspointid, 'TM9')", sql)
        self.assertIn('a.modified_by', sql)
        self.assertIn("to_char(a.modified_date, 'YYYY-MM-DD HH24:MI:SS.FF')", sql)

    def test_rejects_unsafe_schema_and_unknown_check(self):
        for schema in ('', 'a.b', 'a;drop table x', '"CSCL"', 'a b', '1abc'):
            with self.subTest(schema=schema), self.assertRaises(ValueError):
                addresspoint.fetchsql('zipcode', schema)
        with self.assertRaises(ValueError):
            addresspoint.fetchsql('unknown', 'CSCL')


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.cx_sde = types.ModuleType('cx_sde')
        self.cx_sde.selectacolumn = mock.Mock()
        with mock.patch.dict(sys.modules, {'cx_sde': self.cx_sde}):
            sys.modules.pop('run_qa', None)
            self.runner = importlib.import_module('run_qa')
        self.addCleanup(sys.modules.pop, 'run_qa', None)

    def test_runs_selected_modules_and_groups_findings(self):
        other = types.SimpleNamespace(CHECKSQLS=('other_check',), fetchsql=mock.Mock(return_value='other sql'))
        self.cx_sde.selectacolumn.side_effect = [['ADDRESSPOINTID 123 | MODIFIED_BY editor'], ['other finding']]
        with mock.patch.dict(self.runner.FEATURE_CLASSES, {'other': other}):
            report = self.runner.run_checks('test.sde', 'CSCL', 'CSCL.EDIT', ['addresspoint', 'other'])

        calls = self.cx_sde.selectacolumn.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].args[0], 'test.sde')
        self.assertIn('from CSCL.addresspoint_evw', calls[0].args[1])
        self.assertEqual(calls[0].kwargs, {'setup_sql': "CALL sde.version_util.set_current_version('CSCL.EDIT')"})
        other.fetchsql.assert_called_once_with('other_check', 'CSCL')
        self.assertEqual(calls[1].args, ('test.sde', 'other sql'))
        self.assertEqual(calls[1].kwargs, calls[0].kwargs)
        self.assertIn('invalid zipcode for addresspoint:', report)
        self.assertIn('ADDRESSPOINTID 123', report)
        self.assertIn('invalid other_check for other:', report)

    def test_no_findings_produces_empty_report(self):
        self.cx_sde.selectacolumn.return_value = []
        self.assertEqual(self.runner.run_checks('test.sde', 'CSCL', 'SDE.DEFAULT', ['addresspoint']), '')

    def test_errors_are_not_reported_as_clean(self):
        self.cx_sde.selectacolumn.side_effect = RuntimeError('database failure')
        with self.assertRaisesRegex(RuntimeError, 'database failure'):
            self.runner.run_checks('test.sde', 'CSCL', 'SDE.DEFAULT', ['addresspoint'])
        self.cx_sde.selectacolumn.side_effect = None
        for result in ([None], [False]):
            self.cx_sde.selectacolumn.return_value = result
            with self.subTest(result=result), self.assertRaisesRegex(ValueError, 'non-text'):
                self.runner.run_checks('test.sde', 'CSCL', 'SDE.DEFAULT', ['addresspoint'])

    def test_version_is_escaped_and_invalid_names_are_rejected(self):
        self.cx_sde.selectacolumn.return_value = []
        self.runner.run_checks('test.sde', 'CSCL', "CSCL.O'BRIEN", ['addresspoint'])
        self.assertEqual(
            self.cx_sde.selectacolumn.call_args.kwargs['setup_sql'],
            "CALL sde.version_util.set_current_version('CSCL.O''BRIEN')",
        )
        self.cx_sde.selectacolumn.reset_mock()
        for version in ('', ' ', 'CSCL.EDIT\x00', 'CSCL.EDIT\n'):
            with self.subTest(version=version), self.assertRaises(ValueError):
                self.runner.run_checks('test.sde', 'CSCL', version, ['addresspoint'])
        self.cx_sde.selectacolumn.assert_not_called()

    def test_main_writes_findings_to_log(self):
        self.cx_sde.selectacolumn.return_value = ['ADDRESSPOINTID 123']
        with tempfile.TemporaryDirectory() as logdir:
            with mock.patch.dict(os.environ, {'SDEFILE': 'test.sde', 'TARGETLOGDIR': logdir}), \
                    mock.patch.object(sys, 'argv', ['run_qa.py', 'CSCL', 'SDE.DEFAULT', '--feature-class', 'addresspoint']), \
                    redirect_stdout(io.StringIO()):
                self.runner.main()
            logs = list(Path(logdir).glob('qa-*.log'))
            self.assertEqual(len(logs), 1)
            self.assertRegex(logs[0].name, r'^qa-CSCL-SDE\.DEFAULT-\d{8}-\d{6}\.log$')
            log = logs[0].read_text(encoding='utf-8')
            self.assertIn('Data owner schema: CSCL\nVersion: SDE.DEFAULT\n', log)
            self.assertIn('ADDRESSPOINTID 123', log)

    def test_main_writes_schema_and_version_when_no_findings(self):
        self.cx_sde.selectacolumn.return_value = []
        with tempfile.TemporaryDirectory() as logdir:
            with mock.patch.dict(os.environ, {'SDEFILE': 'test.sde', 'TARGETLOGDIR': logdir}), \
                    mock.patch.object(sys, 'argv', ['run_qa.py', 'NYCSCL', 'CSCL.EDIT']), \
                    redirect_stdout(io.StringIO()):
                self.runner.main()
            logs = list(Path(logdir).glob('qa-*.log'))
            self.assertEqual(len(logs), 1)
            self.assertRegex(logs[0].name, r'^qa-NYCSCL-CSCL\.EDIT-\d{8}-\d{6}\.log$')
            self.assertEqual(
                logs[0].read_text(encoding='utf-8'),
                'Data owner schema: NYCSCL\nVersion: CSCL.EDIT\nNo QA findings.\n',
            )

    def test_log_filename_escapes_version_path_characters(self):
        self.cx_sde.selectacolumn.return_value = []
        version = 'CSCL.EDIT/../test:version'
        with tempfile.TemporaryDirectory() as logdir:
            with mock.patch.dict(os.environ, {'SDEFILE': 'test.sde', 'TARGETLOGDIR': logdir}), \
                    mock.patch.object(sys, 'argv', ['run_qa.py', 'CSCL', version]), \
                    redirect_stdout(io.StringIO()):
                self.runner.main()
            logs = list(Path(logdir).glob('qa-*.log'))
            self.assertEqual(len(logs), 1)
            self.assertTrue(logs[0].name.startswith('qa-CSCL-CSCL.EDIT%2F..%2Ftest%3Aversion-'))
            self.assertIn(f'Version: {version}\n', logs[0].read_text(encoding='utf-8'))

    def test_existing_log_is_not_overwritten_or_appended(self):
        self.cx_sde.selectacolumn.return_value = []
        clock = types.SimpleNamespace(datetime=types.SimpleNamespace(
            now=lambda: datetime.datetime(2026, 12, 10, 11, 31, 47)
        ))
        with tempfile.TemporaryDirectory() as logdir:
            log = Path(logdir) / 'qa-CSCL-SDE.DEFAULT-20261210-113147.log'
            log.write_text('existing report', encoding='utf-8')
            with mock.patch.dict(os.environ, {'SDEFILE': 'test.sde', 'TARGETLOGDIR': logdir}), \
                    mock.patch.object(sys, 'argv', ['run_qa.py', 'CSCL', 'SDE.DEFAULT']), \
                    mock.patch.object(self.runner, 'datetime', clock), \
                    self.assertRaises(FileExistsError):
                self.runner.main()
            self.assertEqual(log.read_text(encoding='utf-8'), 'existing report')

    def test_script_handles_datetime_binding_changed_during_cx_sde_import(self):
        self.cx_sde.selectacolumn.return_value = ['ADDRESSPOINTID 123']
        original_import = builtins.__import__

        def import_with_arcpy_side_effect(name, *args, **kwargs):
            if name == 'cx_sde':
                sys.modules['__main__'].datetime = datetime
            return original_import(name, *args, **kwargs)

        with tempfile.TemporaryDirectory() as logdir:
            with mock.patch.dict(os.environ, {'SDEFILE': 'test.sde', 'TARGETLOGDIR': logdir}), \
                    mock.patch.dict(sys.modules, {'cx_sde': self.cx_sde}), \
                    mock.patch.object(sys, 'argv', ['run_qa.py', 'CSCL', 'SDE.DEFAULT']), \
                    mock.patch('builtins.__import__', side_effect=import_with_arcpy_side_effect), \
                    redirect_stdout(io.StringIO()):
                runpy.run_path(str(Path(__file__).resolve().parents[1] / 'run_qa.py'), run_name='__main__')
            logs = list(Path(logdir).glob('qa-*.log'))
            self.assertEqual(len(logs), 1)
            self.assertIn('ADDRESSPOINTID 123', logs[0].read_text(encoding='utf-8'))

    def test_main_does_not_create_clean_log_on_query_failure(self):
        self.cx_sde.selectacolumn.side_effect = RuntimeError('database failure')
        with tempfile.TemporaryDirectory() as logdir:
            with mock.patch.dict(os.environ, {'SDEFILE': 'test.sde', 'TARGETLOGDIR': logdir}), \
                    mock.patch.object(sys, 'argv', ['run_qa.py', 'CSCL', 'SDE.DEFAULT']), \
                    self.assertRaisesRegex(RuntimeError, 'database failure'):
                self.runner.main()
            self.assertEqual(list(Path(logdir).glob('qa-*.log')), [])


if __name__ == '__main__':
    unittest.main()
