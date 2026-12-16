# Lakeflow Connect — CMMS database source

**Status: documented, not executed.**

**Why it wasn't executed:** this is a fictional customer, so no CMMS database exists to connect to. A Lakeflow Connect SQL Server gateway needs a reachable SQL Server source with Change Tracking or CDC enabled, plus a UC connection that holds real credentials. Creating a dummy database only to "prove" ingestion would add cost and infrastructure without showing anything new.

**What runs today:** the CMMS is simulated as weekly CSV extracts. Auto Loader ingests them into `bronze.cmms_work_orders_raw` (see `src/pipelines/transformations/bronze.py`). The silver and gold contract (`silver.work_orders_clean`) is identical either way, so switching to Lakeflow Connect later only changes the bronze source.

## Pilot activation (week 1)

1. A metastore admin creates the secret scope and the UC connection (`create_cmms_connection.sql`).
2. Networking: Azure Private Link or ExpressRoute from the workspace to the CMMS SQL Server.
3. Enable Change Tracking on the four source tables.
4. Copy `cmms_sqlserver.lakeflow_connect.yml` into `resources/`, then run `databricks bundle deploy`.
5. In `silver.py`, read `bronze.cmms_work_orders_cdc` in place of the CSV bronze table. The column mapping is in `docs/data_contracts.md`.
