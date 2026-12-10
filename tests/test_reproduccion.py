import os
"""Pruebas de la capa de reproducción contra la base ganadb (necesita schema, datos de ejemplo y database/reproduccion.sql)."""
import unittest
from contextlib import closing
from datetime import date, datetime, timedelta

from hinord.conexion import conectar
from hinord.dao.dashboard_dao import DashboardDAO
from hinord.dao.gestacion_dao import GestacionDAO
from hinord.dao.historial_dao import HistorialDAO
from hinord.dao.lote_semen_dao import LoteSemenDAO
from hinord.dao.parto_dao import PartoDAO
from hinord.dao.registro_dao import RegistroDAO
from hinord.dao.reporte_dao import ReporteDAO
from hinord.modelos.reproduccion import CriaNueva, Gestacion, LoteSemen
from hinord.reglas import (DIAS_GESTACION, ReglaNegocioError, alerta_parto, calcular_fecha_parto, estado_por_confirmacion)

BASE = 998000000        # IDICA de los animales de prueba: 998000000 a 998000999


def limpiar():
    sub = f"(SELECT idregistro FROM registro WHERE IDICA BETWEEN {BASE} AND {BASE + 999})"
    with closing(conectar()) as con, con.cursor() as cur:
        cur.execute(f"DELETE FROM cria WHERE id_madre IN {sub}")
        cur.execute(f"DELETE FROM partos_reproductivo WHERE id_gestacion IN (SELECT id_gestacion FROM gestacion WHERE id_vaca IN {sub})")
        cur.execute(f"DELETE FROM gestacion WHERE id_vaca IN {sub}")
        cur.execute(f"DELETE FROM registro WHERE IDICA BETWEEN {BASE} AND {BASE + 999}")
        cur.execute("DELETE FROM lote_semen WHERE codigo_lote LIKE 'TEST-%'")


def crear_vaca(n: int, nombre: str = "VacaPrueba") -> int:
    return RegistroDAO().guardar(f"{nombre}{n}", BASE + n, date(2020, 1, 1), "Holstein", "HEMBRA", 6, 450.0, "Vaca", "Activo")


def servicio(id_vaca, tipo="Monta Natural", dias_atras=100, **extra) -> Gestacion:
    return Gestacion(id_vaca=id_vaca, tipo_fecundacion=tipo, fecha_servicio=date.today() - timedelta(days=dias_atras), **extra)


@unittest.skipUnless(os.environ.get("HINORD_TEST_DB") == "1" and os.environ.get("HINORD_DB_NAME", "").endswith("_test"), "Solo base aislada *_test con HINORD_TEST_DB=1")
class Base(unittest.TestCase):
    def setUp(self):
        limpiar()

    def tearDown(self):
        limpiar()


class PruebasReglas(unittest.TestCase):
    def test_fecha_de_parto_es_servicio_mas_283_dias(self):
        self.assertEqual(DIAS_GESTACION, 283)
        self.assertEqual(calcular_fecha_parto(date(2026, 1, 1)), date(2026, 10, 11))

    def test_confirmacion(self):
        self.assertEqual(estado_por_confirmacion("No Gestante"), "no_gestante")
        self.assertEqual(estado_por_confirmacion("Ecografia"), "gestante_confirmada")

    def test_alertas(self):
        self.assertEqual([alerta_parto(d) for d in (-1, 0, 15, 16)], ["Vencida", "Parto próximo", "Parto próximo", "Normal"])


class PruebasLotes(Base):
    def test_insertar_duplicado_y_descontar(self):
        dao = LoteSemenDAO()
        self.assertTrue(dao.insertar(LoteSemen(codigo_lote="TEST-1", raza_toro="Holstein", nombre_toro="Toro", proveedor="P", dosis_disponibles=2)))
        self.assertFalse(dao.insertar(LoteSemen(codigo_lote="TEST-1", dosis_disponibles=5)))        # código repetido
        lote = dao.buscar_por_codigo("TEST-1")[0]
        self.assertTrue(dao.descontar_dosis(lote.id_lote))
        self.assertTrue(dao.descontar_dosis(lote.id_lote))
        self.assertFalse(dao.descontar_dosis(lote.id_lote))                                          # ya no quedan
        self.assertEqual(dao.obtener_por_id(lote.id_lote).dosis_disponibles, 0)
        self.assertNotIn("TEST-1", [l.codigo_lote for l in dao.obtener_disponibles()])               # agotado: no se ofrece
        self.assertIn("TEST-1", [l.codigo_lote for l in dao.obtener_todos()])

    def test_lote_desactivado_no_descuenta_dosis(self):
        # Igual que al registrar una inseminación: antes descontar_dosis restaba también de un lote desactivado.
        dao = LoteSemenDAO()
        dao.insertar(LoteSemen(codigo_lote="TEST-INACTIVO", dosis_disponibles=3))
        lote = dao.buscar_por_codigo("TEST-INACTIVO")[0]
        self.assertTrue(dao.desactivar(lote.id_lote))
        self.assertFalse(dao.descontar_dosis(lote.id_lote))
        self.assertEqual(dao.obtener_por_id(lote.id_lote).dosis_disponibles, 3)

    def test_stock_bajo(self):
        dao = LoteSemenDAO()
        antes = dao.stock_bajo()
        dao.insertar(LoteSemen(codigo_lote="TEST-2", dosis_disponibles=10))
        self.assertEqual(dao.stock_bajo(), antes + 1)


class PruebasGestacion(Base):
    def test_inseminacion_descuenta_dosis_y_numera_servicios(self):
        vaca, lotes, dao = crear_vaca(1), LoteSemenDAO(), GestacionDAO()
        lotes.insertar(LoteSemen(codigo_lote="TEST-IA", dosis_disponibles=2))
        lote = lotes.buscar_por_codigo("TEST-IA")[0]
        g1 = servicio(vaca, "Inseminacion Artificial", id_lote_semen=lote.id_lote)
        self.assertGreater(dao.insertar(g1), 0)
        self.assertEqual((g1.numero_servicio, g1.fecha_parto_estimada), (1, calcular_fecha_parto(g1.fecha_servicio)))
        self.assertEqual(lotes.obtener_por_id(lote.id_lote).dosis_disponibles, 1)
        self.assertTrue(dao.confirmar(g1.id_gestacion, "No Gestante"))          # no quedó preñada: se puede volver a servir
        g2 = servicio(vaca, "Inseminacion Artificial", id_lote_semen=lote.id_lote)
        self.assertGreater(dao.insertar(g2), 0)
        self.assertEqual(g2.numero_servicio, 2)
        self.assertEqual(lotes.obtener_por_id(lote.id_lote).dosis_disponibles, 0)

    def test_no_se_sirve_una_vaca_con_servicio_abierto(self):
        vaca, lotes, dao = crear_vaca(5), LoteSemenDAO(), GestacionDAO()
        lotes.insertar(LoteSemen(codigo_lote="TEST-ABIERTO", dosis_disponibles=3))
        lote = lotes.buscar_por_codigo("TEST-ABIERTO")[0]
        gid = dao.insertar(servicio(vaca))
        with self.assertRaisesRegex(ReglaNegocioError, "servicio abierto"):
            dao.insertar(servicio(vaca, "Inseminacion Artificial", id_lote_semen=lote.id_lote))
        self.assertEqual(lotes.obtener_por_id(lote.id_lote).dosis_disponibles, 3)            # no se gastó la dosis
        self.assertTrue(dao.confirmar(gid, "Ecografia"))                                     # gestante confirmada: sigue abierta
        with self.assertRaises(ReglaNegocioError):
            dao.insertar(servicio(vaca))
        self.assertEqual(dao.contar_servicios_vaca(vaca), 1)

    def test_solo_hembras_activas_y_tipos_validos(self):
        dao = GestacionDAO()
        toro = RegistroDAO().guardar("ToroPrueba6", BASE + 6, date(2018, 1, 1), "Brahman", "MACHO", 8, 800.0, "Toro", "Activo")
        vendida = RegistroDAO().guardar("VendidaPrueba7", BASE + 7, date(2019, 1, 1), "Holstein", "HEMBRA", 7, 450.0, "Vaca", "Vendido")
        vaca = crear_vaca(8)
        for id_vaca, tipo, texto in [(toro, "Monta Natural", "hembra"), (vendida, "Monta Natural", "no está activa"),
                                     (vaca, "Clonación", "tipo de fecundación"), (0, "Monta Natural", "no existe")]:
            with self.subTest(texto=texto), self.assertRaisesRegex(ReglaNegocioError, texto):
                dao.insertar(servicio(id_vaca, tipo))
        self.assertEqual([dao.contar_servicios_vaca(v) for v in (toro, vendida, vaca)], [0, 0, 0])

    def test_vaca_vendida_o_muerta_no_cuenta_como_gestante(self):
        vaca, dao = crear_vaca(9), GestacionDAO()
        gid = dao.insertar(servicio(vaca, dias_atras=275))                                    # parto en 8 días
        hoy = date.today()
        antes = ReporteDAO().resumen(hoy, hoy)['gestantes']
        self.assertIn(gid, [a.id_gestacion for a in dao.obtener_activas()])
        self.assertIn(BASE + 9, [p['idica_vaca'] for p in DashboardDAO().partos_proximos(30)])
        for estado in ("Vendido", "Muerto"):
            with self.subTest(estado=estado):
                with closing(conectar()) as con, con.cursor() as cur:
                    cur.execute("UPDATE registro SET estado_animal=%s WHERE idregistro=%s", (estado, vaca))
                self.assertNotIn(gid, [a.id_gestacion for a in dao.obtener_activas()])
                self.assertNotIn(BASE + 9, [p['idica_vaca'] for p in DashboardDAO().partos_proximos(30)])
                self.assertEqual(ReporteDAO().resumen(hoy, hoy)['gestantes'], antes - 1)

    def test_sin_dosis_no_se_guarda_nada(self):
        vaca, lotes, dao = crear_vaca(2), LoteSemenDAO(), GestacionDAO()
        lotes.insertar(LoteSemen(codigo_lote="TEST-VACIO", dosis_disponibles=0))
        lote = lotes.buscar_por_codigo("TEST-VACIO")[0]
        with self.assertRaises(ReglaNegocioError):
            dao.insertar(servicio(vaca, "Inseminacion Artificial", id_lote_semen=lote.id_lote))
        self.assertEqual(dao.contar_servicios_vaca(vaca), 0)                                         # se deshizo todo

    def test_monta_activas_y_confirmacion(self):
        toro = RegistroDAO().guardar("ToroPrueba", BASE + 50, date(2018, 1, 1), "Brahman", "MACHO", 8, 800.0, "Toro", "Activo")
        vaca, dao = crear_vaca(3), GestacionDAO()
        g = servicio(vaca, id_toro=toro, dias_atras=270)
        gid = dao.insertar(g)
        encontrada = dao.obtener_por_id(gid)
        self.assertEqual((encontrada.estado, encontrada.origen_genetico), ("pendiente_confirmacion", f"ToroPrueba ({BASE + 50})"))
        activa = [a for a in dao.obtener_activas() if a.id_gestacion == gid][0]
        self.assertEqual((activa.dias_para_parto, activa.alerta), (13, "Parto próximo"))
        self.assertTrue(dao.confirmar(gid, "Ecografia"))
        self.assertEqual(dao.obtener_por_id(gid).estado, "gestante_confirmada")
        self.assertTrue(dao.confirmar(gid, "No Gestante"))
        self.assertEqual(dao.obtener_por_id(gid).estado, "no_gestante")
        self.assertNotIn(gid, [a.id_gestacion for a in dao.obtener_activas()])

    def test_no_hay_metodos_que_cambien_servicios_o_partos_sin_validar(self):
        # Se quitaron porque nada los usaba y se saltaban las validaciones de insertar y registrar (hembra activa,
        # un solo servicio abierto, gestación cerrada junto con el parto).
        for clase, metodo in [(GestacionDAO, "actualizar"), (GestacionDAO, "marcar_parto_registrado"),
                              (PartoDAO, "actualizar"), (PartoDAO, "eliminar")]:
            self.assertFalse(hasattr(clase, metodo), f"{clase.__name__}.{metodo}")


class PruebasParto(Base):
    def _gestacion_confirmada(self, n):
        vaca, dao = crear_vaca(n), GestacionDAO()
        gid = dao.insertar(servicio(vaca, dias_atras=280))
        dao.confirmar(gid, "Ecografia")
        return vaca, gid

    def _parto(self, gid, crias=(), **kw):
        datos = dict(fecha_hora_parto=datetime.now() - timedelta(hours=2), tipo_parto="eutocico", duracion_trabajo="2 horas",
                     estado_vaca_posparto="Buena", expulsion_placenta="Normal", calostro_suministrado="Sí", asistencia_veterinaria=False,
                     medicamentos_aplicados="Ninguno", observaciones="")
        datos.update(kw)
        return PartoDAO().registrar(gid, crias=crias, **datos)

    def test_parto_con_cria_es_atomico_y_actualiza_todo(self):
        vaca, gid = self._gestacion_confirmada(10)
        cria = CriaNueva(nombre="Ternera Prueba", idica=BASE + 11, raza="Holstein", sexo="HEMBRA", peso=34.5, condicion_nacimiento="Sana", id_padre_o_lote="Toro X")
        id_parto = self._parto(gid, [cria])
        self.assertGreater(id_parto, 0)
        self.assertEqual(GestacionDAO().obtener_por_id(gid).estado, "parto_registrado")
        nueva = RegistroDAO().buscar_idica(BASE + 11)[0]
        self.assertEqual((nueva.clasificacion, nueva.estado_animal, nueva.sexo, nueva.fecnac), ("Ternero/a", "Activo", "HEMBRA", date.today()))
        resumen = PartoDAO().buscar_madre_y_crias("VacaPrueba10")[0]
        self.assertEqual((resumen["id_parto"], resumen["cantidad_crias"]), (id_parto, 1))

    def test_si_falla_la_cria_no_queda_nada_a_medias(self):
        vaca, gid = self._gestacion_confirmada(12)
        repetida = CriaNueva(nombre="Duplicada", idica=BASE + 12, raza="X", sexo="MACHO", peso=30)    # el IDICA de la propia vaca
        self.assertEqual(self._parto(gid, [repetida]), -1)
        self.assertEqual(GestacionDAO().obtener_por_id(gid).estado, "gestante_confirmada")           # no cambió
        self.assertEqual(PartoDAO().buscar_madre_y_crias("VacaPrueba12"), [])                       # no hay parto

    def test_reglas_del_parto(self):
        vaca, gid = self._gestacion_confirmada(13)
        with self.assertRaises(ReglaNegocioError):
            self._parto(gid, tipo_parto="normal")
        with self.assertRaises(ReglaNegocioError):
            self._parto(99999999)
        self.assertGreater(self._parto(gid), 0)
        with self.assertRaises(ReglaNegocioError):                                                    # ya tiene parto
            self._parto(gid)
        with self.assertRaises(ReglaNegocioError):
            PartoDAO().agregar_cria(99999999, CriaNueva("X", BASE + 90, "X", "MACHO", 30))

    def test_gemelos_e_historial(self):
        vaca, gid = self._gestacion_confirmada(14)
        id_parto = self._parto(gid, [CriaNueva("Gemela A", BASE + 15, "Holstein", "HEMBRA", 30)])
        self.assertGreater(PartoDAO().agregar_cria(id_parto, CriaNueva("Gemelo B", BASE + 16, "Holstein", "MACHO", 32)), 0)
        self.assertEqual(PartoDAO().buscar_madre_y_crias("VacaPrueba14")[0]["cantidad_crias"], 2)
        historial = HistorialDAO().obtener_historial_por_animal(vaca)
        self.assertEqual(len(historial), 2)                                                            # una fila por cría
        self.assertEqual({h.sexo_cria for h in historial}, {"HEMBRA", "MACHO"})
        self.assertEqual((historial[0].estado_gestacion, historial[0].total_partos, historial[0].asistencia_veterinaria), ("parto_registrado", 1, False))
        estado = [e for e in HistorialDAO().buscar_estado_actual("VacaPrueba14")][0]
        self.assertEqual(estado.estado_reproductivo, "Vacía")
        self.assertIsNotNone(estado.ultimo_parto)

    def test_estado_gestante(self):
        vaca, gid = self._gestacion_confirmada(17)
        self.assertEqual(HistorialDAO().buscar_estado_actual(str(BASE + 17))[0].estado_reproductivo, "Gestante")

    def test_intervalo_entre_partos(self):
        vaca, dao = crear_vaca(18), GestacionDAO()
        primero = dao.insertar(servicio(vaca, dias_atras=700)); dao.confirmar(primero, "Ecografia")
        self._parto(primero, fecha_hora_parto=datetime.now() - timedelta(days=400))
        segundo = dao.insertar(servicio(vaca, dias_atras=120)); dao.confirmar(segundo, "Ecografia")
        self._parto(segundo, fecha_hora_parto=datetime.now() - timedelta(hours=1))
        h = HistorialDAO().obtener_historial_por_animal(vaca)
        self.assertEqual([x.total_partos for x in h], [2, 2])
        self.assertEqual([x.dias_intervalo_partos for x in h], [None, 400])


if __name__ == "__main__":
    unittest.main()
