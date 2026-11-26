"""Equivale a clases/HistorialReproductivoDAO.java: estado actual de cada vaca e historial completo de un animal."""
import logging
from contextlib import closing
from typing import List

import pymysql

from ..conexion import conectar
from ..modelos.reproduccion import EstadoReproductivo, FilaHistorial

log = logging.getLogger(__name__)


class HistorialDAO:
    def buscar_estado_actual(self, filtro: str = "") -> List[EstadoReproductivo]:
        sql = "SELECT idregistro, IDICA, nombre, estado_reproductivo, ultimo_parto FROM v_estado_reproductivo_actual "
        params: tuple = ()
        if filtro.strip():
            sql += "WHERE nombre LIKE %s OR CAST(IDICA AS CHAR) LIKE %s "
            params = (f"%{filtro.strip()}%",) * 2
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.execute(sql + "ORDER BY nombre", params)
                return [EstadoReproductivo(int(f["idregistro"]), str(f["IDICA"]), f["nombre"], f["estado_reproductivo"], f["ultimo_parto"])
                        for f in cur.fetchall()]
        except pymysql.MySQLError as e:
            log.error("Error al buscar estado reproductivo: %s", e)
            raise ValueError("No se pudo consultar reproducción. Revise la conexión y las vistas SQL.") from e

    def obtener_historial_por_animal(self, id_vaca: int) -> List[FilaHistorial]:
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.execute("SELECT * FROM v_historial_reproductivo WHERE id_vaca = %s ORDER BY fecha_servicio", (id_vaca,))
                filas = []
                for f in cur.fetchall():
                    f["idica_vaca"] = str(f["idica_vaca"])
                    if f["asistencia_veterinaria"] is not None:
                        f["asistencia_veterinaria"] = bool(f["asistencia_veterinaria"])
                    if f["peso_nacimiento"] is not None:
                        f["peso_nacimiento"] = float(f["peso_nacimiento"])
                    filas.append(FilaHistorial(**f))
                return filas
        except pymysql.MySQLError as e:
            log.error("Error al obtener historial: %s", e)
            raise ValueError("No se pudo consultar reproducción. Revise la conexión y las vistas SQL.") from e
