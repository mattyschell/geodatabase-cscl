import argparse
import datetime
import logging
import os
from pathlib import Path
from urllib.parse import quote

import cx_sde

from qa import addresspoint


FEATURE_CLASSES = {'addresspoint': addresspoint}


def run_checks(sde, schema, version, feature_classes):
    if not version or not version.strip() or any(ord(char) < 32 or ord(char) == 127 for char in version):
        raise ValueError('version must be a nonempty name without control characters')
    escaped_version = version.replace("'", "''")
    setup_sql = f"CALL sde.version_util.set_current_version('{escaped_version}')"
    sections = []
    for name in feature_classes:
        module = FEATURE_CLASSES[name]
        for check in module.CHECKSQLS:
            sql = module.fetchsql(check, schema)
            findings = cx_sde.selectacolumn(sde, sql, setup_sql=setup_sql)
            if not all(isinstance(finding, str) for finding in findings):
                raise ValueError(f'{name} {check} returned a non-text QA result')
            if findings:
                sections.append(
                    f'invalid {check} for {name}:\n'
                    + '\n'.join(f'     {finding}' for finding in findings)
                )
    return '\n\n'.join(sections)


def main():
    parser = argparse.ArgumentParser(description='Run enterprise geodatabase QA.')
    parser.add_argument('schema', help='Unquoted Oracle schema owning the versioned views')
    parser.add_argument('version', help='Geodatabase version to query, for example SDE.DEFAULT')
    parser.add_argument(
        '--feature-class', action='append', choices=FEATURE_CLASSES,
        help='Feature class to check; repeat to select multiple (default: all)',
    )
    args = parser.parse_args()

    sde = os.environ.get('SDEFILE')
    logdir = os.environ.get('TARGETLOGDIR')
    if not sde or not logdir:
        parser.error('SDEFILE and TARGETLOGDIR must be set')

    report = run_checks(sde, args.schema, args.version, args.feature_class or FEATURE_CLASSES)
    timestamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    schema_name = quote(args.schema, safe='$#')
    version_name = quote(args.version, safe='$#')
    logfile = Path(logdir) / f'qa-{schema_name}-{version_name}-{timestamp}.log'
    logger = logging.getLogger('cscl_qa')
    logger.setLevel(logging.INFO)
    logger.propagate = False
    handler = logging.FileHandler(logfile, mode='x', encoding='utf-8')
    logger.addHandler(handler)
    try:
        logger.info('Data owner schema: %s\nVersion: %s', args.schema, args.version)
        if report:
            logger.error(report)
        else:
            logger.info('We love to see it. All checks passed.')
    finally:
        logger.removeHandler(handler)
        handler.close()

    print(f'QA log: {logfile}')


if __name__ == '__main__':
    main()
