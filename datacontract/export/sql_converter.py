from datacontract.export.exporter import Exporter, _check_models_for_export, _determine_sql_server_type
from datacontract.export.sql_type_converter import convert_to_sql_type
from datacontract.model.data_contract_specification import DataContractSpecification, Model


class SqlExporter(Exporter):
    def export(self, data_contract, model, server, sql_server_type, export_args) -> str:
        server_type = _determine_sql_server_type(
            data_contract,
            sql_server_type,
        )
        return to_sql_ddl(data_contract, server_type, export_args.get("server"))


class SqlQueryExporter(Exporter):
    def export(self, data_contract, model, server, sql_server_type, export_args) -> str:
        model_name, model_value = _check_models_for_export(data_contract, model, self.export_format)
        server_type = _determine_sql_server_type(data_contract, sql_server_type, export_args.get("server"))
        return to_sql_query(
            data_contract,
            model_name,
            model_value,
            server_type,
        )


def to_sql_query(
    data_contract_spec: DataContractSpecification, model_name: str, model_value: Model, server_type: str = "snowflake"
) -> str:
    if data_contract_spec is None:
        return ""
    if data_contract_spec.models is None or len(data_contract_spec.models) == 0:
        return ""

    result = ""
    result += f"-- Data Contract: {data_contract_spec.id}\n"
    result += f"-- SQL Dialect: {server_type}\n"
    result += _to_sql_query(model_name, model_value, server_type)

    return result


def _to_sql_query(model_name, model_value, server_type) -> str:
    columns = []
    for field_name, field in model_value.fields.items():
        # TODO escape SQL reserved key words, probably dependent on server type
        columns.append(field_name)

    result = "select\n"
    current_column_index = 1
    number_of_columns = len(columns)
    for column in columns:
        result += f"    {column}"
        if current_column_index < number_of_columns:
            result += ","
        result += "\n"
        current_column_index += 1
    result += f"from {model_name}\n"
    return result


def to_sql_ddl(
    data_contract_spec: DataContractSpecification, server_type: str = "snowflake", server: str = None
) -> str:
    if data_contract_spec is None:
        return ""

    table_prefix = ""

    if server is None:
        servers = data_contract_spec.servers
    else:
        servers = {server: data_contract_spec.servers[server]}

    for server_name, server in iter(servers.items()):
        if server.type == "snowflake":
            server_type = "snowflake"
            break
        if server.type == "postgres":
            server_type = "postgres"
            break
        if server.type == "databricks":
            server_type = "databricks"
            if server.catalog is not None and server.schema_ is not None:
                table_prefix = server.catalog + "." + server.schema_ + "."
            break
        if server.type == server_type:
            break

    result = ""
    result += f"-- Data Contract: {data_contract_spec.id}\n"
    result += f"-- SQL Dialect: {server_type}\n"

    # ← NUEVO: genera DDL de db_objects si existe
    db_objects = data_contract_spec.db_objects if hasattr(data_contract_spec, "db_objects") else None
    if db_objects:
        result += _to_sql_db_objects(db_objects, table_prefix, server_type)

    # ← EXISTENTE: genera DDL de models si existe
    if data_contract_spec.models:
        for model_name, model in iter(data_contract_spec.models.items()):
            result += _to_sql_table(table_prefix + model_name, model, server_type, server) + "\n\n"
    if not result.strip():
        result += "-- No models defined in the data contract.\n"
    return result.strip()

def convert_type_with_nested_comments(field, indent=4):
    space = " " * indent

    def escape_comment(text):
        return text.replace("\"", "\\\"")

    def struct_type(f, inner_indent):
        inner = []
        for name, subfield in f.fields.items():
            line = f"{name} {parse_type(subfield, inner_indent + 2)}"
            if getattr(subfield, "description", None):
                line += f' COMMENT "{escape_comment(subfield.description)}"'
            inner.append(line)
        return f"STRUCT<\n{space + (' ' * 2)}" + f",\n{space + (' ' * 2)}".join(inner) + f"\n{space}>"

    def array_type(f, inner_indent):
        if f.items and f.items.type == "struct":
            return f"ARRAY<{struct_type(f.items, inner_indent + 2)}>"
        elif f.items:
            return f"ARRAY<{f.items.type.upper()}>"
        else:
            return f"ARRAY<{f.type.upper()}>"

    def parse_type(f, inner_indent):
        if f.type == "struct":
            return struct_type(f, inner_indent)
        elif f.type == "array":
            return array_type(f, inner_indent)
        else:
            return convert_to_sql_type(f, "databricks")

    sql_type = parse_type(field, indent)
    if getattr(field, "description", None):
        sql_type += f' COMMENT "{escape_comment(field.description)}"'
    return sql_type


def _to_sql_db_objects(db_objects: dict, table_prefix: str, server_type: str) -> str:
    """
    Genera DDL para todos los objetos DB del contrato
    """
    if server_type != "databricks":
        raise ValueError("db_objects solo esta soportado para Databricks")

    result = ""
    for obj_name, obj_def in db_objects.items():
        object_type = obj_def.get("object_type")

        if object_type == "function":
            result += _to_sql_function(obj_name, obj_def, table_prefix) + "\n\n"
        elif object_type == "procedure":
            result += _to_sql_procedure(obj_name, obj_def, table_prefix) + "\n\n"
        else:
            raise ValueError(f"object_type '{object_type}' no soportado para '{obj_name}'")

    return result

def _to_sql_function(fn_name: str, fn_def: dict, table_prefix: str) -> str:
    """
    Router para tipos de función
    """
    function_type = fn_def.get("function_type")
    full_fn_name = f"{table_prefix}{fn_name}"

    if function_type == "masking":
        return _to_masking_function(full_fn_name, fn_def)
    elif function_type == "scalar":
        return _to_scalar_function(full_fn_name, fn_def)
    elif function_type == "table":
        return _to_table_function(full_fn_name, fn_def)
    else:
        raise ValueError(f"function_type '{function_type}' no soportado para '{fn_name}'")


def _to_masking_function(fn_name: str, fn_def: dict) -> str:
    masked_value = fn_def.get("body", "'***'")
    description = fn_def.get("description", "")
    comment = _escape_sql_string(description)
    parameters = fn_def.get("parameters", [])

    if len(parameters) < 2:
        raise ValueError(f"La función masking '{fn_name}' debe tener al menos 2 parámetros: val y rol")

    # genera lista de parametros
    params_str = ", ".join([
        f"{p['name']} {p['type'].upper()}" for p in parameters
    ])

    # val y rol siempre son los dos primeros por convención
    val_name = parameters[0]["name"]   # 👈 dinámico
    rol_name = parameters[1]["name"]   # 👈 dinámico

    return (
        f"-- {description}\n"
        f"CREATE OR REPLACE FUNCTION {fn_name}({params_str})\n"
        f"COMMENT '{comment}'\n"
        f"RETURN IF(\n"
        f"  is_account_group_member({rol_name}),\n"
        f"  {val_name},\n"
        f"  {masked_value}\n"
        f");\n"
    )


def _to_scalar_function(fn_name: str, fn_def: dict) -> str:
    """
    Genera DDL para scalar function
    """
    parameters = fn_def.get("parameters", [])
    return_type = fn_def.get("return_type", "STRING")
    body = fn_def.get("body", "")
    description = fn_def.get("description", "")
    comment = _escape_sql_string(description)

    # genera lista de parametros
    params_str = ", ".join([
        f"{p['name']} {p['type']}" for p in parameters
    ])

    return (
        f"-- {description}\n"
        f"CREATE OR REPLACE FUNCTION {fn_name}({params_str})\n"
        f"RETURNS {return_type}\n"
        f"COMMENT '{comment}'\n"
        f"RETURN {body};\n"
    )


def _to_table_function(fn_name: str, fn_def: dict) -> str:
    """
    Genera DDL para table function
    """
    parameters = fn_def.get("parameters", [])
    body = fn_def.get("body", "")
    description = fn_def.get("description", "")
    comment = _escape_sql_string(description)

    # genera lista de parametros
    params_str = ", ".join([
        f"{p['name']} {p['type']}" for p in parameters
    ])

    return (
        f"-- {description}\n"
        f"CREATE OR REPLACE FUNCTION {fn_name}({params_str})\n"
        f"RETURNS TABLE\n"
        f"COMMENT '{comment}'\n"
        f"RETURN {body};\n"
    )


def _to_sql_procedure(proc_name: str, proc_def: dict, table_prefix: str) -> str:
    """
    Genera DDL para stored procedure
    """
    parameters = proc_def.get("parameters", [])
    body = proc_def.get("body", "")
    description = proc_def.get("description", "")
    comment = _escape_sql_string(description)
    full_proc_name = f"{table_prefix}{proc_name}"

    # genera lista de parametros
    params_str = ", ".join([
        f"{p['name']} {p['type']}" for p in parameters
    ])

    return (
        f"-- {description}\n"
        f"CREATE OR REPLACE PROCEDURE {full_proc_name}({params_str})\n"
        f"COMMENT '{comment}'\n"
        f"BEGIN\n"
        f"  {body}\n"
        f"END;\n"
    )


def _escape_sql_string(text: str | None) -> str:
    if text is None:
        return ""
    return text.replace("'", "''")

def _to_sql_table(model_name, model, server_type="snowflake", server=None):
    # SOPORTE PARA VISTAS
    model_type = (getattr(model, "type", "") or "").lower()
    sql_logic = getattr(model, "sql", None)
    description = (getattr(model, "description", "") or "").replace('"', '\\"')

    if model_type == "view":

        if not sql_logic:
            raise ValueError(
                f"El modelo {model_name} es type=view pero no tiene bloque 'sql:' "
            )

        # Determinar tipo de vista: virtual o materialized
        table_type = (getattr(model, "tableType", "") or "").lower()

        if table_type == "materialized":
            create_stmt = "CREATE OR REPLACE MATERIALIZED VIEW"
        else:
            # default: virtual
            create_stmt = "CREATE OR REPLACE VIEW"

        result = (
            f"{create_stmt} {model_name}\n"
            f'COMMENT "{description}"\n'
            f"AS\n"
            f"{sql_logic.strip()}\n;"
        )

    else:

        if server_type == "databricks":
            # Databricks recommends to use the CREATE OR REPLACE statement for unity managed tables
            # https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-create-table-using.html
            result = f"CREATE OR REPLACE TABLE {model_name} (\n"
        else:
            result = f"CREATE TABLE {model_name} (\n"

        field_lines = []

        for field_name, field in iter(model.fields.items()):
            if server_type == "databricks":
                type = convert_type_with_nested_comments(field)
            else:
                type = convert_to_sql_type(field, server_type)
            #result += f"  {field_name} {type}"
            line = f"  {field_name} {type}"
            if field.required:
                line += " not null"
            #if field.primaryKey or field.primary:
            if server_type == "snowflake" and field.description is not None:
                line += f" COMMENT '{_escape(field.description)}'"
            field_lines.append(line)
        
        # Agregar PRIMARY KEY y FOREIGN KEYS como constraint solo en Databricks
        constraint_lines = []
        if server_type == "databricks":
            primary_keys = [name for name, field in model.fields.items() if getattr(field, "primaryKey", False) or getattr(field, "primary", False)]
            if primary_keys:
                constraint_name = f"{model_name.split('.')[-1]}_pk"
                constraint_lines.append(f"  CONSTRAINT {constraint_name} PRIMARY KEY ({', '.join(primary_keys)})")
            
            for field_name, field in model.fields.items():
                ref = getattr(field, "references", None)
                if ref:
                    # Extraer tabla de destino sin el campo
                    ref_table, sep, field = ref.rpartition('.')
                    constraint_name = f"{model_name.split('.')[-1]}_{field_name}_fk"
                    constraint_lines.append(f"  CONSTRAINT {constraint_name} FOREIGN KEY ({field_name}) REFERENCES {ref_table}({field})")

        # Unir ambos bloques con coma y salto de línea
        lines = field_lines + constraint_lines
        result += ",\n".join(lines)
        result += "\n)"

        # Agrega CLUSTER BY (...) o CLUSTER BY AUTO
        clustering_fields = []
        if hasattr(model, "config") and model.config:
            clustering = model.config.get("clustering")
            if isinstance(clustering, dict):
                clustering_fields = clustering.get("fields", [])

        if server_type == "databricks":
            if clustering_fields:
                result += f"\nCLUSTER BY ({', '.join(clustering_fields)})"
            else:
                result += "\nCLUSTER BY AUTO"

        if server_type == "databricks" and model.description is not None:
            result += f'\nCOMMENT "{_escape(model.description)}"\n'
        if server_type == "snowflake" and model.description is not None:
            result += f" COMMENT='{_escape(model.description)}'"

        # Agrega TBLPROPERTIES si el modelo tiene config.tableProperties
        table_props = model.config.get("tableProperties") if hasattr(model, "config") and model.config else None
        if server_type == "databricks" and table_props:
            result += " TBLPROPERTIES (\n"
            prop_items = [f"  '{k}' = '{v}'" for k, v in table_props.items()]
            result += ",\n".join(prop_items)
            result += "\n);"
        else:
            result += ";"
    
    # Generar bloque ALTER TABLE ... SET TAGS si existe catalog, schema y tableType
    if server_type == "databricks":
        tags = []
        if hasattr(server, "catalog") and server.catalog:
            tags.append(f"'Domain'='{server.catalog}'")

        if hasattr(server, "schema_"):
            schema = server.schema_() if callable(server.schema_) else server.schema_
            if schema:
                tags.append(f"'Layer'='{schema}'")

        if hasattr(model, "tableType") and model.tableType:
            tags.append(f"'TypeTable'='{model.tableType}'")

        if tags:
            result += f"\nALTER TABLE {model_name} SET TAGS ({', '.join(tags)});\n"



    # DATA MASKING
        for field_name, field in model.fields.items():
            if (
                getattr(field, "masking", None)
            ):
                mask_fn = field.masking
                masking_rol = getattr(field, "masking_rol", None)
                masking_using_columns = getattr(field, "masking_using_columns", []) or []

                # construir USING COLUMNS
                using_columns = []
                if masking_rol:
                    using_columns.append(f"'{masking_rol}'")
                using_columns.extend(masking_using_columns)
                using_str = f" USING COLUMNS ({', '.join(using_columns)})" if using_columns else ""


                result += (
                    f"ALTER TABLE {model_name} "
                    f"ALTER COLUMN {field_name} "
                    f"SET MASK {mask_fn}{using_str};\n"
                )

                result += (
                    f"ALTER TABLE {model_name} "
                    f"ALTER COLUMN {field_name} "
                    f"SET TAGS ('sensitive');\n"
                )
    # Agregar ALTER COLUMN ... SET TAGS ('dac') si field.pii = true
        for field_name, field in model.fields.items():
            if getattr(field, "pii", False):
                result += f"ALTER TABLE {model_name} ALTER COLUMN {field_name} SET TAGS ('dac');\n"

    return result


def _escape(text: str | None) -> str | None:
    if text is None:
        return None
    return text.replace('"', '\\"')
