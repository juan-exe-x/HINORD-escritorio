"""Equivale a clases/registro.java: alta, cambio, baja y búsqueda de animales usando los
procedimientos almacenados insertar_animal, actualizar_animal y eliminar_animal."""
import logging
from contextlib import closing
from datetime import date
from typing import List, Optional

import pymysql

from ..conexion import conectar, transaccion
from ..modelos.registro import Registro

log = logging.getLogger(__name__)

# Dónde queda historial de un animal (tabla, columna) y cómo se le llama en la pantalla. Además se revisan todas las
# llaves foráneas que apunten a registro, por si la base tiene otras.
_HISTORIAL = [("prevenciones", "idregistro", "vacunaciones"), ("produccion_leche", "idregistro", "ordeños"),
              ("uso_insumo", "id_animal", "consumos de insumos"), ("gestacion", "id_vaca", "servicios reproductivos"),
              ("gestacion", "id_toro", "servicios reproductivos"), ("gestacion", "id_donante", "servicios reproductivos"),
              ("cria", "id_madre", "partos"), ("cria", "id_animal_nuevo", "registro de nacimiento"),
              ("venta_animal", "id_animal", "ventas")]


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
        """Devuelve el mensaje del procedimiento ('Animal eliminado correctamente' o 'ERROR: ...').

        No elimina un animal que tenga historial: en la base, sus vacunaciones y ordeños se borran en cascada junto con
        él (y la sincronización no se entera de esos borrados). En ese caso se pide cambiar su estado.
        """
        try:
            with transaccion() as cur:
                cur.execute("SELECT idregistro FROM registro WHERE idregistro = %s FOR UPDATE", (idregistro,))
                if not cur.fetchone():
                    return "ERROR: Animal no encontrado"
                historial = self._historial(cur, idregistro)
                if historial:
                    return (f"ERROR: El animal tiene historial ({', '.join(historial)}) y eliminarlo lo borraría. "
                            "Cambie su estado a «Inactivo» o «Muerto» en lugar de eliminarlo.")
                cur.callproc("eliminar_animal", (idregistro, ""))
                cur.execute("SELECT @_eliminar_animal_1 AS mensaje")   # el parámetro OUT
                return cur.fetchone()["mensaje"]
        except pymysql.MySQLError as e:
            log.error("Error al eliminar: %s", e)
            return f"ERROR: {e}"

    @staticmethod
    def _historial(cur, idregistro: int) -> List[str]:
        """Nombres de lo que el animal tiene registrado en otras tablas (vacío si no tiene nada)."""
        cur.execute("SELECT DISTINCT TABLE_NAME AS t, COLUMN_NAME AS c FROM information_schema.KEY_COLUMN_USAGE "
                    "WHERE TABLE_SCHEMA = DATABASE() AND REFERENCED_TABLE_NAME = 'registro' AND TABLE_NAME <> 'registro'")
        nombres = {(t, c): n for t, c, n in _HISTORIAL}
        pares = list(dict.fromkeys([(t, c) for t, c, _ in _HISTORIAL] + [(f["t"], f["c"]) for f in cur.fetchall()]))
        cur.execute("SELECT TABLE_NAME AS t, COLUMN_NAME AS c FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE()")
        existentes = {(f["t"], f["c"]) for f in cur.fetchall()}
        encontrado = []
        for t, c in pares:
            if (t, c) not in existentes:
                continue
            cur.execute(f"SELECT 1 FROM `{t.replace('`', '``')}` WHERE `{c.replace('`', '``')}` = %s LIMIT 1", (idregistro,))
            if cur.fetchone():
                nombre = nombres.get((t, c), t)
                if nombre not in encontrado:
                    encontrado.append(nombre)
        return encontrado
