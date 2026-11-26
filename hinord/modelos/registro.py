"""Ficha completa de un animal (las 10 columnas de la tabla registro).

En Java, registro.buscarIDICA devolvía un Object[][]; aquí devuelve una lista de objetos Registro.
"""
from dataclasses import dataclass
from datetime import date
from typing import Optional


@dataclass
class Registro:
    idregistro: int = 0
    nombre: str = ""
    idica: int = 0
    fecnac: Optional[date] = None
    raza: str = ""
    sexo: str = ""
    edad: int = 0
    peso: float = 0.0
    clasificacion: str = ""
    estado_animal: str = ""
