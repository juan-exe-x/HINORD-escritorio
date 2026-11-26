"""Equivale a clases/registro.java: alta, cambio, baja y búsqueda de animales usando los
procedimientos almacenados insertar_animal, actualizar_animal y eliminar_animal."""
import logging
from contextlib import closing
from datetime import date
from typing import List, Optional

import pymysql

from ..conexion import conectar
from ..modelos.registro import Registro

log = logging.getLogger(__name__)


class RegistroDAO:
    def guardar(self, nombre: str, idica: int, fecnac: Optional[date], raza: str, sexo: str,
                edad: int, peso: float, clasificacion: str, estado_animal: str) -> int:
        """Devuelve el id nuevo, o -1 si falló (igual que en Java)."""
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.callproc("insertar_animal", (nombre, idica, fecnac, raza, sexo, edad, peso, clasificacion, estado_animal))
                fila = cur.fetchone()
                return int(fila["nuevo_idregistro"]) if fila else -1
        except pymysql.MySQLError as e:
            log.error("Error al guardar: %s", e)
            return -1

    def actualizar(self, idregistro: int, nombre: str, idica: int, fecnac: Optional[date], raza: str, sexo: str,
                   edad: int, peso: float, clasificacion: str, estado_animal: str) -> bool:
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.callproc("actualizar_animal", (idregistro, nombre, idica, fecnac, raza, sexo, edad, peso, clasificacion, estado_animal))
                fila = cur.fetchone()
                return bool(fila) and int(fila["filas_afectadas"]) > 0
        except pymysql.MySQLError as e:
            log.error("Error al actualizar: %s", e)
            return False

    def listar(self, texto: str = "", limite: int = 500) -> List[Registro]:
        """Lista animales (para la tabla de la pantalla), filtrando por nombre o IDICA si se escribe algo."""
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                patron = f"%{texto.strip()}%"
                cur.execute("SELECT * FROM registro WHERE nombre LIKE %s OR CAST(IDICA AS CHAR) LIKE %s ORDER BY nombre LIMIT %s",
                            (patron, patron, limite))
                return [self._a_registro(f) for f in cur.fetchall()]
        except pymysql.MySQLError as e:
            log.error("Error al listar: %s", e)
            return []

    @staticmethod
    def _a_registro(f: dict) -> Registro:
        return Registro(
            idregistro=int(f["idregistro"]), nombre=f["nombre"], idica=int(f["IDICA"]), fecnac=f["fecnac"],
            raza=f["raza"] or "", sexo=f["sexo"] or "", edad=int(f["edad"] or 0), peso=float(f["peso"] or 0),
            clasificacion=f["clasificacion"] or "", estado_animal=f["estado_animal"] or "",
        )

    def buscar_idica(self, idica: int) -> List[Registro]:
        """En Java el parámetro era int (límite de ~2.100 millones); en Python no hay ese límite."""
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.execute("SELECT * FROM registro WHERE IDICA = %s", (idica,))
                return [Registro(
                    idregistro=int(f["idregistro"]), nombre=f["nombre"], idica=int(f["IDICA"]), fecnac=f["fecnac"],
                    raza=f["raza"] or "", sexo=f["sexo"] or "", edad=int(f["edad"] or 0), peso=float(f["peso"] or 0),
                    clasificacion=f["clasificacion"] or "", estado_animal=f["estado_animal"] or "",
                ) for f in cur.fetchall()]
        except pymysql.MySQLError as e:
            log.error("Error al buscar datos: %s", e)
            return []

    def eliminar(self, idregistro: int) -> str:
        """Devuelve el mensaje del procedimiento ('Animal eliminado correctamente' o 'ERROR: ...')."""
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.callproc("eliminar_animal", (idregistro, ""))
                cur.execute("SELECT @_eliminar_animal_1 AS mensaje")   # el parámetro OUT
                return cur.fetchone()["mensaje"]
        except pymysql.MySQLError as e:
            log.error("Error al eliminar: %s", e)
            return f"ERROR: {e}"
