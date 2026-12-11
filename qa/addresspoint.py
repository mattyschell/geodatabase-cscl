import re


CHECKSQLS = ('zipcode',)


def fetchsql(whichsql, schema):
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_$#]*', schema, flags=re.ASCII):
        raise ValueError('schema must be an unquoted Oracle identifier')

    if whichsql == 'zipcode':
        return (
            "select 'ADDRESSPOINTID ' || to_char(a.addresspointid, 'TM9') "
            "|| ' | MODIFIED_BY ' || a.modified_by "
            "|| ' | MODIFIED_DATE ' || to_char(a.modified_date, 'YYYY-MM-DD HH24:MI:SS.FF') "
            f"from {schema}.addresspoint_evw a "
            "where a.zipcode is null"
        )

    raise ValueError(f'unsupported addresspoint QA check: {whichsql}')