-- Data Contract: urn:core.shr.v_userpruebaview_slv-latest
-- SQL Dialect: databricks
CREATE OR REPLACE VIEW core.shr.v_userpruebaview_slv
COMMENT "Contiene la informacion de los usuarios (personas o empresas) del aplicativo Yape Personas.
La tabla se encuentra al nivel de detalle de usuario o IDC (aunque actualmente debido a un incidente de data, existe un grupo de registros duplicados por este campo)"
AS
select userId, fullFile, accountId, emailName, registeredBCPFlg, recordUpdateTs, changeFeedTs
from core.silver.m_account_slv
;
ALTER TABLE core.shr.v_userpruebaview_slv SET TAGS ('Domain'='core', 'Layer'='shr', 'TypeTable'='view');
ALTER TABLE core.shr.v_userpruebaview_slv ALTER COLUMN fullFile SET TAGS ('dac');