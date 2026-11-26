"""Equivale a dao/AnimalDAO.java: consultas de animales activos para llenar listas (vacas, toros)."""
import logging
from contextlib import closing
from typing import List, Optional

import pymysql

from ..conexion import conectar
from ..modelos.animal import Animal

log = logging.getLogger(__name__)

_COLUMNAS = "idregistro, nombre, IDICA, raza, sexo, edad, estado_animal"


class AnimalDAO:
    def obtener_vacas_activas(self) -> List[Animal]:
        sql = f"SELECT {_COLUMNAS} FROM registro WHERE UPPER(sexo) = 'HEMBRA' AND UPPER(estado_animal) = 'ACTIVO' ORDER BY nombre ASC"
        return self._listar(sql, "obtener vacas")

    def obtener_toros_activos(self) -> List[Animal]:
        sql = f"SELECT {_COLUMNAS} FROM registro WHERE UPPER(sexo) = 'MACHO' AND UPPER(estado_animal) = 'ACTIVO' ORDER BY IDICA ASC"
        return self._listar(sql, "obtener toros")

    def obtener_por_id(self, idregistro: int) -> Optional[Animal]:
        sql = f"SELECT {_COLUMNAS} FROM registro WHERE idregistro = %s"
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.execute(sql, (idregistro,))
                fila = cur.fetchone()
                return self._mapear(fila) if fila else None
        except pymysql.MySQLError as e:
            log.error("Error al obtener animal por ID: %s", e)
            return None

    def _listar(self, sql: str, que: str) -> List[Animal]:
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.execute(sql)
                return [self._mapear(f) for f in cur.fetchall()]
        except pymysql.MySQLError as e:
            log.error("Error al %s: %s", que, e)
            return []

    @staticmethod
    def _mapear(fila: dict) -> Animal:
        return Animal(
            idregistro=int(fila["idregistro"]), nombre=fila["nombre"], idica=int(fila["IDICA"]),
            raza=fila["raza"] or "", sexo=fila["sexo"] or "", edad=int(fila["edad"] or 0),
            estado_animal=fila["estado_animal"] or "",
        )
