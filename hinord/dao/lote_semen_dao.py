"""Equivale a dao/LoteSemenDAO.java: inventario de dosis de semen."""
import logging
from contextlib import closing
from typing import List, Optional

import pymysql

from ..conexion import conectar
from ..modelos.reproduccion import LoteSemen

log = logging.getLogger(__name__)
_COLS = "id_lote, codigo_lote, raza_toro, nombre_toro, proveedor, fecha_ingreso, dosis_disponibles, activo"
DOSIS_STOCK_BAJO = 10        # obtenerStockBajo() en Java: lotes activos con 10 dosis o menos


def _a_lote(f: dict) -> LoteSemen:
    return LoteSemen(int(f["id_lote"]), f["codigo_lote"], f["raza_toro"] or "", f["nombre_toro"] or "", f["proveedor"] or "",
                     f["fecha_ingreso"], int(f["dosis_disponibles"]), bool(f["activo"]))


class LoteSemenDAO:
    def _consultar(self, sql: str, params: tuple = ()) -> List[LoteSemen]:
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.execute(sql, params)
                return [_a_lote(f) for f in cur.fetchall()]
        except pymysql.MySQLError as e:
            log.error("Error al consultar lotes: %s", e)
            raise ValueError("No se pudo consultar reproducción. Revise la conexión y las vistas SQL.") from e

    def obtener_disponibles(self) -> List[LoteSemen]:
        return self._consultar(f"SELECT {_COLS} FROM lote_semen WHERE activo = 1 AND dosis_disponibles > 0 ORDER BY codigo_lote DESC")

    def obtener_todos(self) -> List[LoteSemen]:
        return self._consultar(f"SELECT {_COLS} FROM lote_semen ORDER BY codigo_lote DESC")

    def buscar_por_codigo(self, codigo: str) -> List[LoteSemen]:
        return self._consultar(f"SELECT {_COLS} FROM lote_semen WHERE codigo_lote LIKE %s ORDER BY codigo_lote DESC", (f"%{codigo}%",))

    def obtener_por_id(self, id_lote: int) -> Optional[LoteSemen]:
        lotes = self._consultar(f"SELECT {_COLS} FROM lote_semen WHERE id_lote = %s", (id_lote,))
        return lotes[0] if lotes else None

    def insertar(self, lote: LoteSemen) -> bool:
        """False si el código ya existe o hay un error (igual que en Java)."""
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.execute("INSERT INTO lote_semen (codigo_lote, raza_toro, nombre_toro, proveedor, fecha_ingreso, dosis_disponibles, activo) "
                            "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                            (lote.codigo_lote, lote.raza_toro, lote.nombre_toro, lote.proveedor, lote.fecha_ingreso, lote.dosis_disponibles, int(lote.activo)))
                return cur.rowcount > 0
        except pymysql.IntegrityError:
            log.error("El código de lote ya existe: %s", lote.codigo_lote)
        except pymysql.MySQLError as e:
            log.error("Error al insertar lote: %s", e)
        return False

    def actualizar(self, lote: LoteSemen) -> bool:
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.execute("UPDATE lote_semen SET codigo_lote=%s, raza_toro=%s, nombre_toro=%s, proveedor=%s, fecha_ingreso=%s, "
                            "dosis_disponibles=%s, activo=%s WHERE id_lote=%s",
                            (lote.codigo_lote, lote.raza_toro, lote.nombre_toro, lote.proveedor, lote.fecha_ingreso,
                             lote.dosis_disponibles, int(lote.activo), lote.id_lote))
                return cur.rowcount > 0
        except pymysql.MySQLError as e:
            log.error("Error al actualizar lote: %s", e)
            return False

    def desactivar(self, id_lote: int) -> bool:
        return self._escribir("UPDATE lote_semen SET activo = 0 WHERE id_lote = %s", (id_lote,))

    def descontar_dosis(self, id_lote: int) -> bool:
        """Resta una dosis si queda alguna. (Al registrar una inseminación esto se hace dentro de GestacionDAO.insertar.)"""
        return self._escribir("UPDATE lote_semen SET dosis_disponibles = dosis_disponibles - 1 WHERE id_lote = %s AND dosis_disponibles > 0", (id_lote,))

    def _escribir(self, sql: str, params: tuple) -> bool:
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.execute(sql, params)
                return cur.rowcount > 0
        except pymysql.MySQLError as e:
            log.error("Error al escribir en lote_semen: %s", e)
            return False

    def _escalar(self, sql: str) -> int:
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.execute(sql)
                return int(list(cur.fetchone().values())[0] or 0)
        except pymysql.MySQLError as e:
            log.error("Error en totales de lotes: %s", e)
            return 0

    def total_lotes(self) -> int:
        return self._escalar("SELECT COUNT(*) FROM lote_semen")

    def total_dosis(self) -> int:
        return self._escalar("SELECT SUM(dosis_disponibles) FROM lote_semen")

    def stock_bajo(self) -> int:
        return self._escalar(f"SELECT COUNT(*) FROM lote_semen WHERE dosis_disponibles <= {DOSIS_STOCK_BAJO} AND activo = 1")
