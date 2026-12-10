import os
"""Pruebas contra la base ganadb (con los datos de ejemplo cargados). Se ejecutan con:  python -m unittest -v"""
import unittest
from datetime import date

from hinord.conexion import transaccion
from hinord.dao.animal_dao import AnimalDAO
from hinord.dao.registro_dao import RegistroDAO

IDICA_PRUEBA = 999000001
IDICA_HISTORIAL = 999000002


@unittest.skipUnless(os.environ.get("HINORD_TEST_DB") == "1" and os.environ.get("HINORD_DB_NAME", "").endswith("_test"), "Solo base aislada *_test con HINORD_TEST_DB=1")
class PruebasAnimalDAO(unittest.TestCase):
    def test_vacas_activas_solo_hembras_activas_ordenadas_por_nombre(self):
        vacas = AnimalDAO().obtener_vacas_activas()
        self.assertGreater(len(vacas), 0)
        self.assertTrue(all(v.sexo.upper() == "HEMBRA" and v.estado_animal.upper() == "ACTIVO" for v in vacas))
        self.assertEqual([v.nombre for v in vacas], sorted(v.nombre for v in vacas))

    def test_toros_activos_ordenados_por_idica(self):
        toros = AnimalDAO().obtener_toros_activos()
        self.assertGreater(len(toros), 0)
        self.assertTrue(all(t.sexo.upper() == "MACHO" for t in toros))
        self.assertEqual([t.idica for t in toros], sorted(t.idica for t in toros))

    def test_obtener_por_id(self):
        animal = AnimalDAO().obtener_por_id(1)
        self.assertIsNotNone(animal)
        self.assertEqual(str(animal), f"{animal.idica} · {animal.nombre} · {animal.raza}")
        self.assertIsNone(AnimalDAO().obtener_por_id(9999999))


@unittest.skipUnless(os.environ.get("HINORD_TEST_DB") == "1" and os.environ.get("HINORD_DB_NAME", "").endswith("_test"), "Solo base aislada *_test con HINORD_TEST_DB=1")
class PruebasRegistroDAO(unittest.TestCase):
    def setUp(self):
        self.dao = RegistroDAO()
        for r in self.dao.buscar_idica(IDICA_PRUEBA):       # limpia restos de una prueba anterior
            self.dao.eliminar(r.idregistro)

    def test_ciclo_completo_guardar_buscar_actualizar_eliminar(self):
        nuevo_id = self.dao.guardar("Prueba", IDICA_PRUEBA, date(2024, 1, 1), "Holstein", "HEMBRA", 2, 310.5, "Novilla", "Activo")
        self.assertGreater(nuevo_id, 0)
        try:
            encontrados = self.dao.buscar_idica(IDICA_PRUEBA)
            self.assertEqual(len(encontrados), 1)
            self.assertEqual((encontrados[0].nombre, encontrados[0].peso, encontrados[0].fecnac), ("Prueba", 310.5, date(2024, 1, 1)))
            self.assertTrue(self.dao.actualizar(nuevo_id, "Prueba 2", IDICA_PRUEBA, date(2024, 1, 1), "Holstein", "HEMBRA", 3, 330.0, "Vaca", "Activo"))
            self.assertEqual(self.dao.buscar_idica(IDICA_PRUEBA)[0].nombre, "Prueba 2")
        finally:
            self.assertEqual(self.dao.eliminar(nuevo_id), "Animal eliminado correctamente")
        self.assertEqual(self.dao.buscar_idica(IDICA_PRUEBA), [])

    def test_eliminar_inexistente(self):
        self.assertEqual(self.dao.eliminar(9999999), "ERROR: Animal no encontrado")

    def test_idica_duplicado_devuelve_menos_uno(self):
        primero = self.dao.guardar("A", IDICA_PRUEBA, None, "X", "MACHO", 1, 100, "Toro", "Activo")
        try:
            self.assertEqual(self.dao.guardar("B", IDICA_PRUEBA, None, "X", "MACHO", 1, 100, "Toro", "Activo"), -1)
        finally:
            self.dao.eliminar(primero)


@unittest.skipUnless(os.environ.get("HINORD_TEST_DB") == "1" and os.environ.get("HINORD_DB_NAME", "").endswith("_test"), "Solo base aislada *_test con HINORD_TEST_DB=1")
class PruebasEliminarConHistorial(unittest.TestCase):
    """En la base, vacunas y ordeños se borran en cascada con el animal: eliminarlo no debe llevarse su historial."""

    def purgar(self):
        with transaccion() as cur:
            cur.execute("SELECT idregistro FROM registro WHERE IDICA = %s", (IDICA_HISTORIAL,))
            for f in cur.fetchall():
                cur.execute("DELETE FROM produccion_leche WHERE idregistro = %s", (f["idregistro"],))
                cur.execute("DELETE FROM registro WHERE idregistro = %s", (f["idregistro"],))

    def setUp(self):
        self.dao = RegistroDAO()
        self.purgar()
        self.addCleanup(self.purgar)
        self.id = self.dao.guardar("Con historial", IDICA_HISTORIAL, date(2020, 1, 1), "Holstein", "HEMBRA", 6, 450.0, "Vaca", "Activo")
        self.assertGreater(self.id, 0)

    def test_no_elimina_animal_con_ordenos(self):
        with transaccion() as cur:
            cur.execute("INSERT INTO produccion_leche(idregistro, fecha, litros, turno, observaciones) VALUES(%s, %s, %s, %s, %s)",
                        (self.id, date(2001, 1, 1), 5, "mañana", "QA historial"))
        mensaje = self.dao.eliminar(self.id)
        self.assertTrue(mensaje.startswith("ERROR"), mensaje)
        self.assertIn("ordeños", mensaje)
        self.assertEqual(len(self.dao.buscar_idica(IDICA_HISTORIAL)), 1)                       # el animal sigue
        with transaccion() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM produccion_leche WHERE idregistro = %s", (self.id,))
            self.assertEqual(cur.fetchone()["n"], 1)                                             # y su ordeño también

    def test_sin_historial_si_se_elimina(self):
        self.assertEqual(self.dao.eliminar(self.id), "Animal eliminado correctamente")
        self.assertEqual(self.dao.buscar_idica(IDICA_HISTORIAL), [])


if __name__ == "__main__":
    unittest.main()
