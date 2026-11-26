"""Prueba la sincronización con dos bases reales (local y 'nube') y el sync.php verdadero servido por PHP."""
import os
import shutil
import subprocess
import time
import unittest
import urllib.request

import pymysql

from hinord.conexion import conectar
from hinord.sync.agente import ErrorSync, Sincronizador

TOKEN = "token-de-prueba-0123456789"
CLAVE_DB = os.environ.get("HINORD_TEST_DB_PASSWORD", "")   # clave del usuario hinord_user en tu MariaDB de pruebas
PUERTO = 8765
RAIZ_WEB = os.environ.get("HINORD_WEB_DIR", "/home/claude/proy/web")
NUBE = os.environ.get("HINORD_SYNC_NUBE", "ganadb_synccloud_test")


def _admin(db=None):
    return pymysql.connect(host="127.0.0.1", user="hinord_user", password=CLAVE_DB, database=db, autocommit=True,
                           cursorclass=pymysql.cursors.DictCursor, charset="utf8mb4")


@unittest.skipUnless(shutil.which("php") and os.environ.get("HINORD_SYNC_TEST") and os.environ.get("HINORD_TEST_DB") and
                     os.environ.get("HINORD_DB_NAME", "").endswith("_test"), "requiere php, HINORD_SYNC_TEST=1 y una base *_test dedicada (instala triggers en ella)")
class TestSync(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with _admin(NUBE) as a, a.cursor() as c:   # la base de la "nube" debe existir (vacía); se limpia aquí
            c.execute("SET FOREIGN_KEY_CHECKS=0")
            c.execute("SELECT TABLE_NAME n, TABLE_TYPE t FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE()")
            for f in c.fetchall():
                c.execute(f"DROP {'VIEW' if f['t'] == 'VIEW' else 'TABLE'} `{f['n']}`")
        env = dict(os.environ, HINORD_DB_HOST="127.0.0.1", HINORD_DB_NAME=NUBE, HINORD_DB_USER="hinord_user",
                   HINORD_DB_PASSWORD=CLAVE_DB, HINORD_SYNC_TOKEN=TOKEN)
        cls.php = subprocess.Popen(["php", "-S", f"127.0.0.1:{PUERTO}", "-t", RAIZ_WEB], env=env,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(40):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{PUERTO}/api/sync.php", timeout=1)
            except urllib.error.HTTPError:
                break
            except Exception:
                time.sleep(0.15)
        # estado limpio local
        con = conectar()
        with con.cursor() as cur:
            cur.execute("DROP TABLE IF EXISTS hinord_sync_estado")
            cur.execute("DROP TABLE IF EXISTS hinord_cambios")
        con.close()
        cls.s = Sincronizador(url=f"http://127.0.0.1:{PUERTO}/api/sync.php", token=TOKEN)

    @classmethod
    def tearDownClass(cls):
        cls.php.terminate()

    def nube(self, sql, args=()):
        with _admin(NUBE) as a, a.cursor() as c:
            c.execute(sql, args)
            return c.fetchall()

    def local(self, sql, args=()):
        con = conectar()
        try:
            with con.cursor() as c:
                c.execute(sql, args)
                return c.fetchall()
        finally:
            con.close()

    def test_1_clave_incorrecta(self):
        malo = Sincronizador(url=self.s.url, token="otra-clave-incorrecta-xx")
        with self.assertRaises(ErrorSync):
            malo._llamar("ping")

    def test_2_primera_vez_copia_todo(self):
        r = self.s.ciclo()
        self.assertGreater(r["subidos"], 0)
        for t in ("registro", "insumo", "produccion_leche"):
            a = self.local(f"SELECT COUNT(*) n FROM {t}")[0]["n"]
            b = self.nube(f"SELECT COUNT(*) n FROM {t}")[0]["n"]
            self.assertEqual(a, b, t)
        self.assertEqual(self.nube("SHOW TABLES LIKE 'usuario'"), ())   # credenciales no viajan
        self.assertEqual(self.s.ciclo(), {"subidos": 0, "bajados": 0})   # sin rebotes

    def test_3_cambios_locales_suben(self):
        self.s.ciclo()
        self.local("INSERT INTO categoria_insumo(nombre) VALUES('ZZ-sync')")
        nuevo = self.local("SELECT id_categoria id FROM categoria_insumo WHERE nombre='ZZ-sync'")[0]["id"]
        self.local("UPDATE categoria_insumo SET nombre='ZZ-sync2' WHERE id_categoria=%s", (nuevo,))
        self.s.ciclo()
        self.assertEqual(self.nube("SELECT nombre FROM categoria_insumo WHERE id_categoria=%s", (nuevo,))[0]["nombre"], "ZZ-sync2")
        self.local("DELETE FROM categoria_insumo WHERE id_categoria=%s", (nuevo,))
        r = self.s.ciclo()
        self.assertEqual(self.nube("SELECT * FROM categoria_insumo WHERE id_categoria=%s", (nuevo,)), ())
        self.assertEqual(r["bajados"], 0)

    def test_4_cambios_de_la_web_bajan(self):
        self.s.ciclo()
        id_ins = self.local("SELECT id_insumo id FROM insumo LIMIT 1")[0]["id"]
        # la web edita el stock (con sus triggers, como haría insumo_form.php)
        self.nube("UPDATE insumo SET stock_actual=stock_actual+7 WHERE id_insumo=%s", (id_ins,))
        esperado = self.nube("SELECT stock_actual s FROM insumo WHERE id_insumo=%s", (id_ins,))[0]["s"]
        r = self.s.ciclo()
        self.assertGreaterEqual(r["bajados"], 1)
        self.assertEqual(self.local("SELECT stock_actual s FROM insumo WHERE id_insumo=%s", (id_ins,))[0]["s"], esperado)
        self.assertEqual(self.s.ciclo(), {"subidos": 0, "bajados": 0})

    def test_5_sin_internet_se_acumula_y_se_pone_al_dia(self):
        self.s.ciclo()
        self.local("INSERT INTO categoria_insumo(nombre) VALUES('ZZ-offline')")
        caido = Sincronizador(url="http://127.0.0.1:9/api/sync.php", token=TOKEN, timeout=2)
        with self.assertRaises(ErrorSync):
            caido.ciclo()
        self.assertGreater(self.local("SELECT COUNT(*) n FROM hinord_cambios")[0]["n"], 0)
        self.s.ciclo()
        self.assertEqual(len(self.nube("SELECT * FROM categoria_insumo WHERE nombre='ZZ-offline'")), 1)
        self.local("DELETE FROM categoria_insumo WHERE nombre='ZZ-offline'")
        self.s.ciclo()

    def test_6_ids_no_chocan(self):
        """La web (pares) y el escritorio (impares) pueden crear filas sin tocarse."""
        self.s.ciclo()
        self.nube("SET SESSION auto_increment_increment=2, SESSION auto_increment_offset=2")
        with _admin(NUBE) as a, a.cursor() as c:
            c.execute("SET SESSION auto_increment_increment=2, auto_increment_offset=2")
            c.execute("INSERT INTO categoria_insumo(nombre) VALUES('ZZ-web')")
            id_web = c.lastrowid
        self.assertEqual(id_web % 2, 0)
        self.s.ciclo()
        self.assertEqual(self.local("SELECT nombre FROM categoria_insumo WHERE id_categoria=%s", (id_web,))[0]["nombre"], "ZZ-web")
        self.nube("DELETE FROM categoria_insumo WHERE id_categoria=%s", (id_web,))
        self.s.ciclo()
        self.assertEqual(self.local("SELECT * FROM categoria_insumo WHERE id_categoria=%s", (id_web,)), ())


if __name__ == "__main__":
    unittest.main()
