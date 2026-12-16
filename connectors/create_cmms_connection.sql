-- One-time setup by a metastore admin (pilot week 1). Secrets are read from the secret scope, never inlined.
-- databricks secrets create-scope cordillera-apm
-- databricks secrets put-secret cordillera-apm cmms_user   (interactive)
-- databricks secrets put-secret cordillera-apm cmms_password
CREATE CONNECTION IF NOT EXISTS cmms_sqlserver TYPE sqlserver
OPTIONS (
  host 'cmms-sql.cordillera.internal',   -- placeholder: customer CMMS host via Private Link / ExpressRoute
  port '1433',
  user secret('cordillera-apm', 'cmms_user'),
  password secret('cordillera-apm', 'cmms_password'),
  trustServerCertificate 'false'
)
COMMENT 'Cordillera CMMS (SQL Server) for Lakeflow Connect CDC ingestion';
