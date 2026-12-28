Code and helpers for maintaining New York City's Citywide Street Centerline (CSCL) enterprise geodatabase. Friends, this is our centerline maintenance, our rules, the trick is to never be afraid.

## You Will Need

* ESRI ArcGIS Pro arcpy
* An .sde connection to the database
* [geodatabase-toiler](https://github.com/mattyschell/geodatabase-toiler) on PYTHONPATH


## CSCL QA

Copy geodatabase-scripts\sample-qa.bat and update the environmentals. By default all known CSCL QA will run. This QA executes SQL against the database versioned views.

```bat
.\geodatabase-scripts\sample-qa.bat
```
The required arguments to run_qa.py are:

* the unquoted Oracle schema owning the versioned views 
* the geodatabase version name (ex `CSCL.EDIT`)
* to qa a single featureclass use the --feature-class option (ex `--feature-class addresspoint`)

After a successful QA run we always send the QA log regardless of contents.

### Addresspoint QA

| Attribute | QA triggered when |
| --- | --- |
| addresspointid | Null, less than 1, greater than 100000000, or not an integer. |
| b7sc_actual | Null or not exactly eight digits. |
| b7sc_vanity | Not null and not exactly eight digits. |
| bin | Null, less than 1000000, at least 6000000, or has `8` as its second digit. |
| boroughcode | Does not match the first digit of `bin` or `b7sc_actual`. |
| created_date | `created_date` or `created_by` is null. |
| modified_by | `modified_by` is null and `modified_date` is within the last year. |
| zipcode | Null, not exactly five digits, or does not start with `1`. |

