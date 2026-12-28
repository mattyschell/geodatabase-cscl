import re


CHECKSQLS = ('addresspointid', 'zipcode', 'boroughcode', 'b7sc_actual',
             'b7sc_vanity', 'bin', 'modified_by', 'created_date')


def fetchsql(whichsql, schema):
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_$#]*', schema, flags=re.ASCII):
        raise ValueError('schema must be an unquoted Oracle identifier')

    if whichsql == 'addresspointid':
        condition = (
            "where a.addresspointid is null "
            "or a.addresspointid < 1 "
            "or a.addresspointid > 100000000 "
            "or mod(a.addresspointid, 1) <> 0"
        )
    elif whichsql == 'zipcode':
        condition = (
            "where a.zipcode is null "
            "or length(a.zipcode) <> 5 "
            "or not regexp_like(a.zipcode, '^1[0-9]{4}$')"
        )
    elif whichsql == 'boroughcode':
        condition = (
            "where a.boroughcode <> substr(a.bin, 0, 1) "
            "or a.boroughcode <> substr(a.b7sc_actual, 0, 1)"
        )
    elif whichsql == 'b7sc_actual':
        condition = (
            "where a.b7sc_actual is null "
            "or length(a.b7sc_actual) <> 8 "
            "or not regexp_like(a.b7sc_actual, '^[0-9]{8}$')"
        )
    elif whichsql == 'b7sc_vanity':
        condition = (
            "where a.b7sc_vanity is not null "
            "and (length(a.b7sc_vanity) <> 8 "
            "or not regexp_like(a.b7sc_vanity, '^[0-9]{8}$'))"
        )
    elif whichsql == 'bin':
        condition = (
            "where a.bin is null "
            "or a.bin < 1000000 "
            "or a.bin >= 6000000 "
            "or substr(to_char(a.bin, 'TM9'), 2, 1) = '8'"
        )
    elif whichsql == 'modified_by':
        condition = (
            "where a.modified_date >= add_months(sysdate, -12) "
            "and a.modified_date <= sysdate "
            "and a.modified_by is null"
        )
    elif whichsql == 'created_date':
        condition = (
            "where a.created_date is null "
            "or a.created_by is null"
        )
    else:
        raise ValueError(f'unsupported addresspoint QA check: {whichsql}')

    return (
        "select 'ADDRESSPOINTID ' || to_char(a.addresspointid, 'TM9') "
        "|| ' | MODIFIED_BY ' || a.modified_by "
        "|| ' | MODIFIED_DATE ' || to_char(a.modified_date, 'YYYY-MM-DD HH24:MI:SS') "
        f"from {schema}.addresspoint_evw a "
        f"{condition}"
    )