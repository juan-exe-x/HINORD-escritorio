"""Equivale a dao/GestacionDAO.java: servicios (monta, inseminación, trasplante), confirmación y consulta de gestaciones."""
import logging
from contextlib import closing
from datetime import date
from typing import List, Optional

import pymysql

from ..conexion import conectar, transaccion
from ..modelos.reproduccion import Gestacion
from ..reglas import (ESTADOS_FUERA_DEL_HATO, ESTADOS_GESTACION_ACTIVA, TIPOS_FECUNDACION, ReglaNegocioError, calcular_fecha_parto,
                      estado_por_confirmacion)

log = logging.getLogger(__name__)

# Condición SQL (con alias r = registro de la vaca) para dejar fuera las gestaciones de vacas vendidas o muertas.
# La vista v_gestaciones_activas no lo filtra; se aplica aquí, en el panel y en los reportes. Parámetros: ESTADOS_FUERA_DEL_HATO.
EN_EL_HATO = f"COALESCE(r.estado_animal, '') NOT IN ({', '.join(['%s'] * len(ESTADOS_FUERA_DEL_HATO))})"
_ACTIVA = f"g.estado IN ({', '.join(['%s'] * len(ESTADOS_GESTACION_ACTIVA))})"

_ORIGEN = """CASE WHEN g.tipo_fecundacion = 'Monta Natural' THEN CONCAT(rt.nombre, ' (', rt.IDICA, ')')
             WHEN g.tipo_fecundacion = 'Inseminacion Artificial' THEN CONCAT('IA: ', ls.codigo_lote)
             ELSE CONCAT('TE: ', rd.nombre) END"""
_JOINS = """FROM gestacion g JOIN registro r ON r.idregistro = g.id_vaca
            LEFT JOIN registro rt ON rt.idregistro = g.id_toro
            LEFT JOIN lote_semen ls ON ls.id_lote = g.id_lote_semen
            LEFT JOIN registro rd ON rd.idregistro = g.id_donante"""


def _a_gestacion(f: dict) -> Gestacion:
    return Gestacion(
        id_gestacion=int(f["id_gestacion"]), id_vaca=int(f.get("id_vaca") or 0), tipo_fecundacion=f.get("tipo_fecundacion") or "",
        id_toro=f.get("id_toro"), id_lote_semen=f.get("id_lote_semen"), id_donante=f.get("id_donante"),
        fecha_servicio=f.get("fecha_servicio"), fecha_parto_estimada=f.get("fecha_parto_estimada"),
        fecha_confirmacion=f.get("fecha_confirmacion"), tipo_confirmacion=f.get("tipo_confirmacion"),
        estado=f.get("estado") or "", observaciones=f.get("observaciones") or "", numero_servicio=int(f.get("numero_servicio") or 0),
        nombre_vaca=f.get("nombre_vaca") or "", idica_vaca=int(f.get("idica_vaca") or 0), origen_genetico=f.get("origen_genetico") or "",
        dias_para_parto=int(f.get("dias_para_parto") or 0), alerta=f.get("alerta") or "",
    )


class GestacionDAO:
    def insertar(self, g: Gestacion) -> int:
        """Registra un servicio y devuelve el id de la gestación, o -1 si hubo un error de base de datos.

        Calcula la fecha de parto (+283 días) y el número de servicio. Si es inseminación con lote, descuenta la dosis
        en la MISMA operación (en Java eran dos pasos y, si no quedaban dosis, igual se guardaba la gestación).
        Lanza ReglaNegocioError si el lote no tiene dosis, si el tipo de fecundación no existe, si la vaca no es una
        hembra activa o si ya tiene un servicio abierto (antes se aceptaba y quedaban dos gestaciones activas a la vez).
        """
        if g.tipo_fecundacion not in TIPOS_FECUNDACION:
            raise ReglaNegocioError("El tipo de fecundación no es válido.")
        g.fecha_parto_estimada = calcular_fecha_parto(g.fecha_servicio)
        try:
            with transaccion() as cur:
                cur.execute("SELECT nombre, sexo, estado_animal FROM registro WHERE idregistro = %s FOR UPDATE", (g.id_vaca,))
                vaca = cur.fetchone()
                if not vaca:
                    raise ReglaNegocioError("La vaca no existe.")
                if str(vaca["sexo"] or "").strip().upper() != "HEMBRA":
                    raise ReglaNegocioError(f"{vaca['nombre']} no está registrada como hembra.")
                if vaca["estado_animal"] != "Activo":
                    raise ReglaNegocioError(f"{vaca['nombre']} no está activa (estado: {vaca['estado_animal'] or 'sin estado'}).")
                cur.execute(f"SELECT g.id_gestacion FROM gestacion g WHERE g.id_vaca = %s AND {_ACTIVA} LIMIT 1",
                            (g.id_vaca, *ESTADOS_GESTACION_ACTIVA))
                abierta = cur.fetchone()
                if abierta:
                    raise ReglaNegocioError(f"{vaca['nombre']} ya tiene un servicio abierto (n.º {abierta['id_gestacion']}). Si no quedó preñada, "
                                            "confírmelo como «No Gestante»; si ya parió, registre el parto. Después registre el nuevo servicio.")
                if g.numero_servicio <= 0:
                    cur.execute("SELECT COUNT(*) AS n FROM gestacion WHERE id_vaca = %s", (g.id_vaca,))
                    g.numero_servicio = int(cur.fetchone()["n"]) + 1
                cur.execute(
                    "INSERT INTO gestacion (id_vaca, tipo_fecundacion, id_toro, id_lote_semen, id_donante, fecha_servicio, fecha_parto_estimada, "
                    "fecha_confirmacion, tipo_confirmacion, estado, observaciones, numero_servicio) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (g.id_vaca, g.tipo_fecundacion, g.id_toro, g.id_lote_semen, g.id_donante, g.fecha_servicio, g.fecha_parto_estimada,
                     g.fecha_confirmacion, g.tipo_confirmacion, g.estado or "pendiente_confirmacion", g.observaciones, g.numero_servicio))
                g.id_gestacion = cur.lastrowid
                if g.tipo_fecundacion == "Inseminacion Artificial" and g.id_lote_semen:
                    cur.execute("UPDATE lote_semen SET dosis_disponibles = dosis_disponibles - 1 WHERE id_lote = %s AND dosis_disponibles > 0 AND activo = 1",
                                (g.id_lote_semen,))
                    if cur.rowcount == 0:
                        raise ReglaNegocioError("El lote de semen no tiene dosis disponibles.")
            return g.id_gestacion
        except pymysql.MySQLError as e:
            log.error("Error al insertar gestación: %s", e)
            return -1

    def contar_servicios_vaca(self, id_vaca: int) -> int:
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.execute("SELECT COUNT(*) AS n FROM gestacion WHERE id_vaca = %s", (id_vaca,))
                return int(cur.fetchone()["n"])
        except pymysql.MySQLError as e:
            log.error("Error al contar servicios: %s", e)
            return 0

    def _consultar(self, sql: str, params: tuple = ()) -> List[Gestacion]:
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.execute(sql, params)
                return [_a_gestacion(f) for f in cur.fetchall()]
        except pymysql.MySQLError as e:
            log.error("Error al consultar gestaciones: %s", e)
            raise ValueError("No se pudo consultar reproducción. Revise la conexión y las vistas SQL.") from e

    def obtener_activas(self) -> List[Gestacion]:
        """Gestaciones abiertas de vacas que siguen en la finca (las de vacas vendidas o muertas ya no se muestran)."""
        return self._consultar(f"SELECT v.* FROM v_gestaciones_activas v JOIN registro r ON r.idregistro = v.id_vaca "
                               f"WHERE {EN_EL_HATO} ORDER BY v.dias_para_parto ASC", ESTADOS_FUERA_DEL_HATO)

    def obtener_por_vaca(self, id_vaca: int) -> List[Gestacion]:
        return self._consultar(
            f"SELECT g.*, r.IDICA AS idica_vaca, r.nombre AS nombre_vaca, {_ORIGEN} AS origen_genetico, "
            f"DATEDIFF(g.fecha_parto_estimada, CURDATE()) AS dias_para_parto {_JOINS} WHERE g.id_vaca = %s ORDER BY g.fecha_servicio DESC", (id_vaca,))

    def obtener_por_id(self, id_gestacion: int) -> Optional[Gestacion]:
        r = self._consultar(
            f"SELECT g.*, r.IDICA AS idica_vaca, r.nombre AS nombre_vaca, {_ORIGEN} AS origen_genetico, "
            f"DATEDIFF(g.fecha_parto_estimada, CURDATE()) AS dias_para_parto {_JOINS} WHERE g.id_gestacion = %s", (id_gestacion,))
        return r[0] if r else None

    def confirmar(self, id_gestacion: int, tipo_confirmacion: str, fecha: Optional[date] = None) -> bool:
        """«No Gestante» → estado no_gestante; cualquier otro examen → gestante_confirmada (regla de mdiGestacion.java)."""
        return self._escribir("UPDATE gestacion SET estado = %s, tipo_confirmacion = %s, fecha_confirmacion = %s WHERE id_gestacion = %s AND estado IN ('pendiente_confirmacion','gestante_confirmada','confirmada','en_curso')",
                              (estado_por_confirmacion(tipo_confirmacion), tipo_confirmacion, fecha or date.today(), id_gestacion))

    def marcar_parto_registrado(self, id_gestacion: int) -> bool:
        return self._escribir("UPDATE gestacion SET estado = 'parto_registrado' WHERE id_gestacion = %s", (id_gestacion,))

    def actualizar(self, g: Gestacion) -> bool:
        g.fecha_parto_estimada = calcular_fecha_parto(g.fecha_servicio)
        return self._escribir(
            "UPDATE gestacion SET id_vaca=%s, tipo_fecundacion=%s, id_toro=%s, id_lote_semen=%s, id_donante=%s, fecha_servicio=%s, "
            "fecha_parto_estimada=%s, observaciones=%s, numero_servicio=%s WHERE id_gestacion=%s",
            (g.id_vaca, g.tipo_fecundacion, g.id_toro, g.id_lote_semen, g.id_donante, g.fecha_servicio, g.fecha_parto_estimada,
             g.observaciones, g.numero_servicio, g.id_gestacion))

    def _escribir(self, sql: str, params: tuple) -> bool:
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.execute(sql, params)
                return cur.rowcount > 0
        except pymysql.MySQLError as e:
            log.error("Error al escribir gestación: %s", e)
            return False
