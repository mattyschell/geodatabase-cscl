Code and helpers for maintaining New York City's Citywide Street Centerline (CSCL) enterprise geodatabase. Friends, this is our CSCL maintenance, our rules, the trick is never to be afraid.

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
