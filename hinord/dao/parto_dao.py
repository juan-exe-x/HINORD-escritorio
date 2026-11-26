"""Equivale a clases/Parto.java y clases/RegistroCriaDAO.java (y a lo que hacían mdiRegistroParto y mdiRegistrarCria).

Mejora principal: registrar un parto, marcar la gestación como «parto_registrado» y crear las crías (animal nuevo + fila
en cria) ocurre en UNA sola transacción. En Java eran pasos sueltos desde la pantalla, y si uno fallaba quedaban datos a medias
(para las crías había que borrar a mano el animal creado).
"""
import logging
from contextlib import closing
from datetime import date, datetime
from typing import List, Optional, Sequence

import pymysql

from ..conexion import conectar, transaccion
from ..modelos.reproduccion import CriaNueva
from ..reglas import ESTADOS_GESTACION_ACTIVA, TIPOS_PARTO, ReglaNegocioError, calcular_edad_y_clasificacion

log = logging.getLogger(__name__)


class PartoDAO:
    def registrar(self, id_gestacion: int, fecha_hora_parto: datetime, tipo_parto: str, duracion_trabajo: str,
                  estado_vaca_posparto: str, expulsion_placenta: str, calostro_suministrado: str, asistencia_veterinaria: bool,
                  medicamentos_aplicados: str, observaciones: str, crias: Sequence[CriaNueva] = ()) -> int:
        """Devuelve el id del parto, o -1 si falló la base de datos. Lanza ReglaNegocioError si algo no cumple las reglas."""
        if tipo_parto not in TIPOS_PARTO:
            raise ReglaNegocioError(f"Tipo de parto no válido: {tipo_parto!r}. Opciones: {', '.join(TIPOS_PARTO)}.")
        try:
            with transaccion() as cur:
                cur.execute("SELECT id_vaca, estado FROM gestacion WHERE id_gestacion = %s FOR UPDATE", (id_gestacion,))
                g = cur.fetchone()
                if not g:
                    raise ReglaNegocioError("La gestación no existe.")
                if g["estado"] not in ESTADOS_GESTACION_ACTIVA:
                    raise ReglaNegocioError(f"La gestación está en estado «{g['estado']}» y no admite registrar un parto.")
                cur.execute(
                    "INSERT INTO partos_reproductivo (id_gestacion, fecha_hora_parto, tipo_parto, duracion_trabajo, estado_vaca_posparto, "
                    "expulsion_placenta, calostro_suministrado, asistencia_veterinaria, medicamentos_aplicados, observaciones) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (id_gestacion, fecha_hora_parto, tipo_parto, duracion_trabajo, estado_vaca_posparto, expulsion_placenta,
                     calostro_suministrado, int(asistencia_veterinaria), medicamentos_aplicados, observaciones))
                id_parto = cur.lastrowid
                cur.execute("UPDATE gestacion SET estado = 'parto_registrado' WHERE id_gestacion = %s", (id_gestacion,))
                for cria in crias:
                    self._insertar_cria(cur, id_parto, g["id_vaca"], fecha_hora_parto.date(), cria)
            return id_parto
        except pymysql.MySQLError as e:
            log.error("Error al registrar parto: %s", e)
            return -1

    def agregar_cria(self, id_parto: int, cria: CriaNueva) -> int:
        """Agrega una cría a un parto ya registrado (por ejemplo, otro gemelo). Devuelve el id del animal nuevo, o -1."""
        try:
            with transaccion() as cur:
                cur.execute("SELECT g.id_vaca, p.fecha_hora_parto FROM partos_reproductivo p "
                            "JOIN gestacion g ON g.id_gestacion = p.id_gestacion WHERE p.id_parto = %s", (id_parto,))
                fila = cur.fetchone()
                if not fila:
                    raise ReglaNegocioError("El parto no existe.")
                return self._insertar_cria(cur, id_parto, fila["id_vaca"], fila["fecha_hora_parto"].date(), cria)
        except pymysql.MySQLError as e:
            log.error("Error al registrar cría: %s", e)
            return -1

    @staticmethod
    def _insertar_cria(cur, id_parto: int, id_madre: int, fecha_parto: date, c: CriaNueva) -> int:
        sexo = c.sexo.strip().upper()
        if sexo not in ("MACHO", "HEMBRA"):
            raise ReglaNegocioError("El sexo de la cría debe ser MACHO o HEMBRA.")
        if c.peso <= 0:
            raise ReglaNegocioError("El peso de la cría debe ser mayor a cero.")
        try:
            _, anios, clasificacion = calcular_edad_y_clasificacion(fecha_parto, sexo)
        except ValueError as e:
            raise ReglaNegocioError(str(e)) from e
        cur.execute("INSERT INTO registro (nombre, IDICA, fecnac, raza, sexo, edad, peso, clasificacion, estado_animal) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'Activo')", (c.nombre, c.idica, fecha_parto, c.raza, sexo, anios, c.peso, clasificacion))
        id_nuevo = cur.lastrowid
        cur.execute("INSERT INTO cria (id_parto, id_animal_nuevo, id_madre, id_padre_o_lote, sexo_cria, peso_nacimiento, condicion_nacimiento, observaciones) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", (id_parto, id_nuevo, id_madre, c.id_padre_o_lote, sexo, c.peso, c.condicion_nacimiento, c.observaciones))
        return id_nuevo

    def actualizar(self, id_parto: int, fecha_hora_parto: datetime, tipo_parto: str, duracion_trabajo: str, estado_vaca_posparto: str,
                   expulsion_placenta: str, calostro_suministrado: str, asistencia_veterinaria: bool, medicamentos_aplicados: str,
                   observaciones: str) -> bool:
        if tipo_parto not in TIPOS_PARTO:
            raise ReglaNegocioError(f"Tipo de parto no válido: {tipo_parto!r}.")
        return self._escribir(
            "UPDATE partos_reproductivo SET fecha_hora_parto=%s, tipo_parto=%s, duracion_trabajo=%s, estado_vaca_posparto=%s, expulsion_placenta=%s, "
            "calostro_suministrado=%s, asistencia_veterinaria=%s, medicamentos_aplicados=%s, observaciones=%s WHERE id_parto=%s",
            (fecha_hora_parto, tipo_parto, duracion_trabajo, estado_vaca_posparto, expulsion_placenta, calostro_suministrado,
             int(asistencia_veterinaria), medicamentos_aplicados, observaciones, id_parto))

    def eliminar(self, id_parto: int) -> bool:
        """Falla (False) si el parto ya tiene crías registradas: primero hay que resolver esas crías."""
        return self._escribir("DELETE FROM partos_reproductivo WHERE id_parto = %s", (id_parto,))

    def buscar_madre_y_crias(self, filtro: str = "") -> List[dict]:
        """Lista de partos con su madre y la cantidad REAL de crías (en Java la cantidad estaba fija en 1)."""
        patron = f"%{filtro.strip()}%"
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.execute(
                    "SELECT p.id_parto, r.nombre AS nombre_madre, p.fecha_hora_parto AS fecha_parto, p.tipo_parto, COUNT(c.id_cria) AS cantidad_crias, "
                    "p.estado_vaca_posparto AS condicion_madre, p.observaciones FROM partos_reproductivo p "
                    "JOIN gestacion g ON g.id_gestacion = p.id_gestacion JOIN registro r ON r.idregistro = g.id_vaca "
                    "LEFT JOIN cria c ON c.id_parto = p.id_parto WHERE r.nombre LIKE %s OR CAST(p.id_parto AS CHAR) LIKE %s "
                    "GROUP BY p.id_parto, r.nombre, p.fecha_hora_parto, p.tipo_parto, p.estado_vaca_posparto, p.observaciones "
                    "ORDER BY p.fecha_hora_parto DESC", (patron, patron))
                return list(cur.fetchall())
        except pymysql.MySQLError as e:
            log.error("Error al buscar partos: %s", e)
            raise ValueError("No se pudo consultar reproducción. Revise la conexión y las vistas SQL.") from e

    def _escribir(self, sql: str, params: tuple) -> bool:
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.execute(sql, params)
                return cur.rowcount > 0
        except pymysql.MySQLError as e:
            log.error("Error al escribir parto: %s", e)
            return False
