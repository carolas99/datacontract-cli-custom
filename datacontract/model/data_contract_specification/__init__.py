from datacontract_specification.model import *
from datacontract_specification.model import DataContractSpecification as _DataContractSpecification
import pydantic as pyd
from typing import  Dict, Any

class DataContractSpecification(_DataContractSpecification):
    model_config = pyd.ConfigDict(extra="allow")  # Permitir campos adicionales
    db_objects: Dict[str, Any] = {}  # Agregar campo para objetos de base de datos
