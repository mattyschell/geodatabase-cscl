import re


CHECKSQLS = ('zipcode', 'boroughcode', 'b7sc_actual', 'b7sc_vanity')


def fetchsql(whichsql, schema):
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_$#]*', schema, flags=re.ASCII):
        raise ValueError('schema must be an unquoted Oracle identifier')

    if whichsql == 'zipcode':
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
    else:
        raise ValueError(f'unsupported addresspoint QA check: {whichsql}')

    return (
        "select 'ADDRESSPOINTID ' || to_char(a.addresspointid, 'TM9') "
        "|| ' | MODIFIED_BY ' || a.modified_by "
        "|| ' | MODIFIED_DATE ' || to_char(a.modified_date, 'YYYY-MM-DD HH24:MI:SS.FF') "
        f"from {schema}.addresspoint_evw a "
        f"{condition}"
    )