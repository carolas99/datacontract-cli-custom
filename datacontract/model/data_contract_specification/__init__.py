from typing import Any, Dict

import pydantic as pyd
from datacontract_specification.model import *
from datacontract_specification.model import DataContractSpecification as _DataContractSpecification


class DataContractSpecification(_DataContractSpecification):
    model_config = pyd.ConfigDict(extra="allow")  # Permitir campos adicionales
    db_objects: Dict[str, Any] = {}  # Agregar campo para objetos de base de datos
