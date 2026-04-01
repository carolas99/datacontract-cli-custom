from datacontract.model.data_contract_specification import DataContractSpecification
from datacontract.export.sql_converter import to_sql_ddl


# Simulás el contrato como YAML o dict completo
contract_dict = {
    "dataContractSpecification": "0.9.3",
    "id": "urn:ops.develop.mask_cellphone-latest",
    "info": {
        "title": "mask_cellphone",
        "version": "1.0.0"
    },
    "servers": {
        "prd": {
            "type": "databricks",
            "catalog": "develop",
            "schema": "ops"
        }
    },
    "db_objects": {
        "mask_cellphone": {
            "object_type": "function",
            "function_type": "masking",
            "description": "Mascara celular",
            "input_type": "STRING",
            "masked_value": "regexp_replace(val, '\\d(?=\\d{3})', '*')"
        }
    }
}

spec = DataContractSpecification(**contract_dict)
print(to_sql_ddl(spec))
