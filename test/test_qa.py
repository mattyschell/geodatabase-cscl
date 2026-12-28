import builtins
import datetime
import importlib
import io
import os
import re
import runpy
import sqlite3
import subprocess
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from qa import addresspoint


class AddresspointSqlTests(unittest.TestCase):
    def test_addresspointid_check_finds_null_out_of_range_and_non_integer_ids(self):
        values = [None, 0, 1, 100000000, 100000001, -1, 1234.5]
        with sqlite3.connect(':memory:') as connection:
            connection.execute("attach database ':memory:' as CSCL")
            connection.execute(
                'create table CSCL.addresspoint_evw '
                '(addresspointid real, modified_by text, modified_date text)'
            )
            connection.executemany(
                'insert into CSCL.addresspoint_evw values (?, ?, ?)',
                [(value, 'editor', 'date') for value in values],
            )
            connection.create_function(
                'mod', 2,
                lambda value, divisor: None if value is None else value % divisor,
            )
            connection.create_function(
                'to_char', 2,
                lambda value, fmt: 'None' if value is None else str(value),
            )
            findings = connection.execute(addresspoint.fetchsql('addresspointid', 'CSCL')).fetchall()

        self.assertEqual(
            {finding[0] for finding in findings},
            {
                'ADDRESSPOINTID None | MODIFIED_BY editor | MODIFIED_DATE date',
                'ADDRESSPOINTID 0.0 | MODIFIED_BY editor | MODIFIED_DATE date',
                'ADDRESSPOINTID 100000001.0 | MODIFIED_BY editor | MODIFIED_DATE date',
                'ADDRESSPOINTID -1.0 | MODIFIED_BY editor | MODIFIED_DATE date',
                'ADDRESSPOINTID 1234.5 | MODIFIED_BY editor | MODIFIED_DATE date',
            },
        )

    def test_zipcode_check_uses_schema_and_reports_editor_details(self):
        sql = addresspoint.fetchsql('zipcode', 'CSCL')
        self.assertIn('from CSCL.addresspoint_evw a', sql)
        self.assertIn('where a.zipcode is null', sql)
        self.assertIn("to_char(a.addresspointid, 'TM9')", sql)
        self.assertIn('a.modified_by', sql)
        for check in addresspoint.CHECKSQLS:
            with self.subTest(check=check):
                self.assertIn(
                    "to_char(a.modified_date, 'YYYY-MM-DD HH24:MI:SS')",
                    addresspoint.fetchsql(check, 'CSCL'),
                )

    def test_zipcode_check_finds_null_and_invalid_formats(self):
        values = [None, '', '12345', '10000', '19999', '02345', '22345',
                  '1234', '123456', '1a345', '1 345', '12345\n', '1１２３４']
        with sqlite3.connect(':memory:') as connection:
            connection.execute("attach database ':memory:' as CSCL")
            connection.execute(
                'create table CSCL.addresspoint_evw '
                '(addresspointid integer, zipcode text, modified_by text, modified_date text)'
            )
            connection.executemany(
                'insert into CSCL.addresspoint_evw values (?, ?, ?, ?)',
                [(index, value, 'editor', 'date') for index, value in enumerate(values)],
            )
            connection.create_function('to_char', 2, lambda value, fmt: str(value))
            connection.create_function(
                'regexp_like', 2,
                lambda value, pattern: None if value is None else bool(re.search(pattern, value)),
            )
            findings = connection.execute(addresspoint.fetchsql('zipcode', 'CSCL')).fetchall()

        self.assertEqual(
            {finding[0].split(' | ')[0] for finding in findings},
            {f'ADDRESSPOINTID {index}' for index in (0, 1, 5, 6, 7, 8, 9, 10, 11, 12)},
        )

    def test_boroughcode_check_compares_both_prefixes(self):
        values = [
            ('1', '1234567', '1234567'),
            ('1', '2234567', '1234567'),
            ('1', '1234567', '2234567'),
            ('1', '2234567', '2234567'),
            ('1', None, '1234567'),
            ('1', None, '2234567'),
            (None, '2234567', '2234567'),
        ]
        with sqlite3.connect(':memory:') as connection:
            connection.execute("attach database ':memory:' as CSCL")
            connection.execute(
                'create table CSCL.addresspoint_evw '
                '(addresspointid integer, boroughcode text, bin text, b7sc_actual text, '
                'modified_by text, modified_date text)'
            )
            connection.executemany(
                'insert into CSCL.addresspoint_evw values (?, ?, ?, ?, ?, ?)',
                [(index, *value, 'editor', 'date') for index, value in enumerate(values)],
            )
            connection.create_function('to_char', 2, lambda value, fmt: str(value))
            connection.create_function(
                'substr', 3,
                lambda value, start, length: None if value is None else value[max(start - 1, 0):][:length],
            )
            findings = connection.execute(addresspoint.fetchsql('boroughcode', 'CSCL')).fetchall()

        self.assertEqual(
            {finding[0] for finding in findings},
            {f'ADDRESSPOINTID {index} | MODIFIED_BY editor | MODIFIED_DATE date' for index in (1, 2, 3, 5)},
        )

    def test_bin_check_finds_null_out_of_range_and_second_digit_eight(self):
        values = [None, 0, 999999, 1000000, 1799999, 1800000, 1899999,
                  1900000, 2800000, 5800000, 5899999, 5900000, 5999999, 6000000]
        with sqlite3.connect(':memory:') as connection:
            connection.execute("attach database ':memory:' as CSCL")
            connection.execute(
                'create table CSCL.addresspoint_evw '
                '(addresspointid integer, bin integer, modified_by text, modified_date text)'
            )
            connection.executemany(
                'insert into CSCL.addresspoint_evw values (?, ?, ?, ?)',
                [(index, value, 'editor', 'date') for index, value in enumerate(values)],
            )
            connection.create_function('to_char', 2, lambda value, fmt: None if value is None else str(value))
            findings = connection.execute(addresspoint.fetchsql('bin', 'CSCL')).fetchall()

        self.assertEqual(
            {finding[0] for finding in findings},
            {f'ADDRESSPOINTID {index} | MODIFIED_BY editor | MODIFIED_DATE date'
             for index in (0, 1, 2, 5, 6, 8, 9, 10, 13)},
        )

    def test_modified_by_checks_only_dates_within_last_year(self):
        now = '2026-12-15 12:00:00'
        values = [
            (None, None),
            ('editor', None),
            (None, '2025-12-15 11:59:59'),
            (None, '2025-12-15 12:00:00'),
            (None, '2026-06-15 12:00:00'),
            ('editor', '2026-06-15 12:00:00'),
            (None, now),
            (None, '2026-12-15 12:00:01'),
        ]
        with sqlite3.connect(':memory:') as connection:
            connection.execute("attach database ':memory:' as CSCL")
            connection.execute(
                'create table CSCL.addresspoint_evw '
                '(addresspointid integer, modified_by text, modified_date text, sysdate text)'
            )
            connection.executemany(
                'insert into CSCL.addresspoint_evw values (?, ?, ?, ?)',
                [(index, editor, date, now) for index, (editor, date) in enumerate(values)],
            )
            connection.create_function('add_months', 2, lambda date, months: '2025-12-15 12:00:00')
            sql = addresspoint.fetchsql('modified_by', 'CSCL')
            findings = connection.execute('select a.addresspointid ' + sql[sql.index('from CSCL.'):]).fetchall()

        self.assertEqual(findings, [(3,), (4,), (6,)])

    def test_created_date_check_finds_missing_creation_metadata(self):
        values = [
            ('2000-01-01', 'creator'),
            (None, 'creator'),
            ('2000-01-01', None),
            (None, None),
        ]
        with sqlite3.connect(':memory:') as connection:
            connection.execute("attach database ':memory:' as CSCL")
            connection.execute(
                'create table CSCL.addresspoint_evw '
                '(addresspointid integer, created_date text, created_by text)'
            )
            connection.executemany(
                'insert into CSCL.addresspoint_evw values (?, ?, ?)',
                [(index, *value) for index, value in enumerate(values)],
            )
            sql = addresspoint.fetchsql('created_date', 'CSCL')
            findings = connection.execute('select a.addresspointid ' + sql[sql.index('from CSCL.'):]).fetchall()

        self.assertEqual(findings, [(1,), (2,), (3,)])

    def test_b7sc_actual_check_finds_null_and_invalid_formats(self):
        values = [None, '', '12345678', '00000000', '1234567', '123456789',
                  '1234a678', '1234 678', '12345678\n', '１２３４５６７８']
        with sqlite3.connect(':memory:') as connection:
            connection.execute("attach database ':memory:' as CSCL")
            connection.execute(
                'create table CSCL.addresspoint_evw '
                '(addresspointid integer, b7sc_actual text, modified_by text, modified_date text)'
            )
            connection.executemany(
                'insert into CSCL.addresspoint_evw values (?, ?, ?, ?)',
                [(index, value, 'editor', 'date') for index, value in enumerate(values)],
            )
            connection.create_function('to_char', 2, lambda value, fmt: str(value))
            connection.create_function(
                'regexp_like', 2,
                lambda value, pattern: None if value is None else bool(re.search(pattern, value)),
            )
            findings = connection.execute(addresspoint.fetchsql('b7sc_actual', 'CSCL')).fetchall()

        self.assertEqual(
            {finding[0] for finding in findings},
            {f'ADDRESSPOINTID {index} | MODIFIED_BY editor | MODIFIED_DATE date'
             for index in (0, 1, 4, 5, 6, 7, 8, 9)},
        )

    def test_b7sc_vanity_check_allows_null_and_finds_invalid_formats(self):
        values = [None, '12345678', '00000000', '1234567', '123456789',
                  '1234a678', '1234 678', '12345678\n', '１２３４５６７８']
        with sqlite3.connect(':memory:') as connection:
            connection.execute("attach database ':memory:' as CSCL")
            connection.execute(
                'create table CSCL.addresspoint_evw '
                '(addresspointid integer, b7sc_vanity text, modified_by text, modified_date text)'
            )
            connection.executemany(
                'insert into CSCL.addresspoint_evw values (?, ?, ?, ?)',
                [(index, value, 'editor', 'date') for index, value in enumerate(values)],
            )
            connection.create_function('to_char', 2, lambda value, fmt: str(value))
            connection.create_function(
                'regexp_like', 2,
                lambda value, pattern: None if value is None else bool(re.search(pattern, value)),
            )
            findings = connection.execute(addresspoint.fetchsql('b7sc_vanity', 'CSCL')).fetchall()

        self.assertEqual(
            {finding[0] for finding in findings},
            {f'ADDRESSPOINTID {index} | MODIFIED_BY editor | MODIFIED_DATE date'
             for index in (3, 4, 5, 6, 7, 8)},
        )

    def test_rejects_unsafe_schema_and_unknown_check(self):
        for schema in ('', 'a.b', 'a;drop table x', '"CSCL"', 'a b', '1abc'):
            with self.subTest(schema=schema), self.assertRaises(ValueError):
                addresspoint.fetchsql('zipcode', schema)
        with self.assertRaises(ValueError):
            addresspoint.fetchsql('unknown', 'CSCL')


class NotificationTests(unittest.TestCase):
    def test_sends_clean_and_failing_qa_logs(self):
        with tempfile.TemporaryDirectory() as logdir:
            logfile = Path(logdir) / 'qa-CSCL-SDE.DEFAULT-20261214-120000.log'
            env = {'TARGETLOGDIR': logdir, 'NOTIFYFROM': 'sender@example.test', 'SMTPFROM': 'smtp.example.test'}
            argv = ['notify.py', 'CSCL QA', 'recipient@example.test', 'qa-CSCL-SDE.DEFAULT-']
            for content in ('We love to see it. All checks passed.\n', 'invalid zipcode for addresspoint:\n'):
                with self.subTest(content=content):
                    logfile.write_text(content, encoding='utf-8')
                    with mock.patch.dict(os.environ, env), mock.patch.object(sys, 'argv', argv), \
                            mock.patch('smtplib.SMTP') as smtp:
                        runpy.run_path(str(Path(__file__).resolve().parents[1] / 'notify.py'), run_name='__main__')
                    sendmail = smtp.return_value.__enter__.return_value.sendmail
                    sendmail.assert_called_once()
                    self.assertIn(content.strip(), sendmail.call_args.args[2])

    def test_rejects_obsolete_log_filter_argument(self):
        argv = ['notify.py', 'CSCL QA', 'recipient@example.test', 'qa-CSCL-SDE.DEFAULT-', 'ERROR']
        with mock.patch.object(sys, 'argv', argv), self.assertRaisesRegex(SystemExit, 'Usage:'):
            runpy.run_path(str(Path(__file__).resolve().parents[1] / 'notify.py'), run_name='__main__')


@unittest.skipUnless(sys.platform == 'win32', 'requires Windows batch execution')
class BatchTests(unittest.TestCase):
    def test_completion_and_notification_failure_are_logged(self):
        batch = Path(__file__).resolve().parents[1] / 'geodatabase-scripts' / 'sample-qa.bat'
        commands = batch.read_text().split('set BATLOG=', 1)[1]
        with tempfile.TemporaryDirectory(prefix='qa batch ') as directory:
            root = Path(directory)
            scripts = root / 'scripts'
            scripts.mkdir()
            (scripts / 'run_qa.py').write_text('print("QA finished")\n', encoding='utf-8')
            (scripts / 'notify.py').write_text(
                'import os, sys\nprint("notification output")\n'
                'sys.exit(int(os.environ["NOTIFY_EXIT"]))\n',
                encoding='utf-8',
            )
            test_batch = root / 'test.bat'
            test_batch.write_text('set BATLOG=' + commands, encoding='utf-8')
            logdir = root / 'logs'
            logdir.mkdir()
            env = dict(os.environ, TARGETLOGDIR=str(logdir), CSCL=str(scripts) + os.sep,
                       PROPY=sys.executable, QASCHEMA='CSCL', QAVERSION='CSCL.EDIT',
                       MYSCHEMA='QA', NOTIFY='recipient@example.test')
            for exit_code in (0, 1):
                with self.subTest(notification_exit=exit_code):
                    env['NOTIFY_EXIT'] = str(exit_code)
                    result = subprocess.run(
                        [os.environ['COMSPEC'], '/d', '/c', str(test_batch)],
                        cwd=root, env=env, capture_output=True, text=True,
                    )
                    log = (logdir / 'cscl_qa.log').read_text()
                    self.assertEqual(result.returncode, exit_code, result.stderr)
                    self.assertIn('notification output', log)
                    if exit_code:
                        self.assertIn('Notification failed.', log)
                        self.assertNotIn('completed QA', log)
                    else:
                        self.assertIn('completed QA of CSCL version CSCL.EDIT', log)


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
        self.cx_sde.selectacolumn.side_effect = [
            ['addresspointid finding'], ['ADDRESSPOINTID 123 | MODIFIED_BY editor'], ['borough finding'],
            ['b7sc finding'], ['vanity finding'], ['bin finding'], ['editor finding'], ['creation finding'],
            ['other finding'],
        ]
        with mock.patch.dict(self.runner.FEATURE_CLASSES, {'other': other}):
            report = self.runner.run_checks('test.sde', 'CSCL', 'CSCL.EDIT', ['addresspoint', 'other'])

        calls = self.cx_sde.selectacolumn.call_args_list
        self.assertEqual(len(calls), 9)
        self.assertEqual(calls[0].args[0], 'test.sde')
        self.assertIn('from CSCL.addresspoint_evw', calls[0].args[1])
        self.assertEqual(calls[0].kwargs, {'setup_sql': "CALL sde.version_util.set_current_version('CSCL.EDIT')"})
        other.fetchsql.assert_called_once_with('other_check', 'CSCL')
        self.assertIn('where a.addresspointid is null', calls[0].args[1])
        self.assertIn('where a.zipcode is null', calls[1].args[1])
        self.assertEqual(calls[1].kwargs, calls[0].kwargs)
        self.assertIn('where a.boroughcode <> substr(a.bin, 0, 1)', calls[2].args[1])
        self.assertEqual(calls[2].kwargs, calls[0].kwargs)
        self.assertIn('where a.b7sc_actual is null', calls[3].args[1])
        self.assertEqual(calls[3].kwargs, calls[0].kwargs)
        self.assertIn('where a.b7sc_vanity is not null', calls[4].args[1])
        self.assertEqual(calls[4].kwargs, calls[0].kwargs)
        self.assertIn('where a.bin is null', calls[5].args[1])
        self.assertEqual(calls[5].kwargs, calls[0].kwargs)
        self.assertIn('where a.modified_date >= add_months(sysdate, -12)', calls[6].args[1])
        self.assertEqual(calls[6].kwargs, calls[0].kwargs)
        self.assertIn('where a.created_date is null or a.created_by is null', calls[7].args[1])
        self.assertEqual(calls[7].kwargs, calls[0].kwargs)
        self.assertEqual(calls[8].args, ('test.sde', 'other sql'))
        self.assertEqual(calls[8].kwargs, calls[0].kwargs)
        self.assertIn('invalid addresspointid for addresspoint:', report)
        self.assertIn('addresspointid finding', report)
        self.assertIn('invalid zipcode for addresspoint:', report)
        self.assertIn('ADDRESSPOINTID 123', report)
        self.assertIn('invalid boroughcode for addresspoint:\n     borough finding', report)
        self.assertIn('invalid b7sc_actual for addresspoint:\n     b7sc finding', report)
        self.assertIn('invalid b7sc_vanity for addresspoint:\n     vanity finding', report)
        self.assertIn('invalid bin for addresspoint:\n     bin finding', report)
        self.assertIn('invalid modified_by for addresspoint:\n     editor finding', report)
        self.assertIn('invalid created_date for addresspoint:\n     creation finding', report)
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
                'Data owner schema: NYCSCL\nVersion: CSCL.EDIT\nWe love to see it. All checks passed.\n',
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
