"""Equivale a clases/Animal.java. En Python los atributos son públicos: no hacen falta getters ni setters."""
from dataclasses import dataclass


@dataclass
class Animal:
    idregistro: int = 0
    nombre: str = ""
    idica: int = 0
    raza: str = ""
    sexo: str = ""
    edad: int = 0
    estado_animal: str = ""

    def __str__(self) -> str:          # el toString() de Java
        return f"{self.idica} · {self.nombre} · {self.raza}"
