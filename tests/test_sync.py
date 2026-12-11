"""Prueba la sincronización con dos bases reales (local y 'nube') y el sync.php verdadero servido por PHP."""
import os
import shutil
import subprocess
import tempfile
import time
import unittest
import urllib.request
from unittest.mock import patch

import pymysql

from hinord.config import cargar_config
from hinord.conexion import conectar
from hinord.sync.agente import ErrorSync, Sincronizador

TOKEN = "token-de-prueba-0123456789"
CLAVE_DB = os.environ.get("HINORD_TEST_DB_PASSWORD", "")   # clave del usuario hinord_user en tu MariaDB de pruebas
PUERTO = 8765


def _raiz_web():
    return os.environ.get("HINORD_WEB_DIR", "")   # carpeta de la página web (Pagina-HINORD), la que tiene api/sync.php


RAIZ_WEB = _raiz_web()


def _nube():
    return os.environ.get("HINORD_SYNC_NUBE", "ganadb_synccloud_test")


NUBE = _nube()


def _se_puede_probar():
    """Solo con php, HINORD_SYNC_TEST=1, la carpeta de la web y dos bases de prueba distintas: setUpClass instala
    triggers en la base local y BORRA todas las tablas de la «nube». Antes solo se revisaba la local: con
    HINORD_SYNC_NUBE=ganadb se vaciaba la base real, y con la misma base para las dos, la de pruebas. Y sin
    HINORD_WEB_DIR se usaba una ruta de otro equipo: las pruebas fallaban sin decir por qué."""
    local, nube, web = os.environ.get("HINORD_DB_NAME", ""), _nube(), _raiz_web()
    return bool(shutil.which("php") and os.environ.get("HINORD_SYNC_TEST") and os.environ.get("HINORD_TEST_DB")
                and web and os.path.isfile(os.path.join(web, "api", "sync.php"))
                and local.endswith("_test") and nube.endswith("_test") and nube != local)


def _servidor():
    """El servidor de MariaDB de la prueba: el mismo que usa conectar() (config.ini o HINORD_DB_HOST / HINORD_DB_PORT)."""
    cfg = cargar_config()
    return cfg["host"], int(cfg["port"])


def _admin(db=None):
    # Antes iba siempre a 127.0.0.1:3306 aunque conectar() y el PHP usaran otro servidor. Como setUpClass borra las
    # tablas de la base «nube», las tres conexiones tienen que ir al mismo servidor.
    host, puerto = _servidor()
    return pymysql.connect(host=host, port=puerto, user="hinord_user", password=CLAVE_DB, database=db, autocommit=True,
                           cursorclass=pymysql.cursors.DictCursor, charset="utf8mb4")


class MismoServidor(unittest.TestCase):
    def test_la_prueba_y_el_php_usan_el_servidor_de_la_configuracion(self):
        with patch.dict(os.environ, {"HINORD_DB_HOST": "10.0.0.9", "HINORD_DB_PORT": "3399"}), \
             patch("pymysql.connect") as conexion:
            _admin("x")
            self.assertEqual(_servidor(), ("10.0.0.9", 3399))
        self.assertEqual((conexion.call_args.kwargs["host"], conexion.call_args.kwargs["port"]), ("10.0.0.9", 3399))


class CuandoCorreTestSync(unittest.TestCase):
    """TestSync borra tablas: solo corre con todo lo que necesita y contra dos bases de prueba."""
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.web = carpeta.name
        os.mkdir(os.path.join(self.web, "api"))
        open(os.path.join(self.web, "api", "sync.php"), "w").close()
        self.listo = {"HINORD_SYNC_TEST": "1", "HINORD_TEST_DB": "1", "HINORD_DB_NAME": "ganadb_test",
                      "HINORD_SYNC_NUBE": "ganadb_synccloud_test", "HINORD_WEB_DIR": self.web}
        php = patch("shutil.which", return_value="/usr/bin/php")
        php.start()
        self.addCleanup(php.stop)

    def test_no_corre_si_la_nube_no_es_otra_base_de_prueba(self):
        for nube, se_puede in (("ganadb_synccloud_test", True), ("ganadb", False), ("ganadb_test", False)):
            with self.subTest(nube=nube), patch.dict(os.environ, dict(self.listo, HINORD_SYNC_NUBE=nube)):
                self.assertEqual(_se_puede_probar(), se_puede)

    def test_no_corre_sin_la_carpeta_de_la_web(self):
        for web, se_puede in ((self.web, True), (os.path.join(self.web, "api"), False), ("", False), (None, False)):
            with self.subTest(web=web), patch.dict(os.environ, self.listo):
                if web is None:
                    del os.environ["HINORD_WEB_DIR"]
                else:
                    os.environ["HINORD_WEB_DIR"] = web
                self.assertEqual(_se_puede_probar(), se_puede)


@unittest.skipUnless(_se_puede_probar(), "requiere php, HINORD_SYNC_TEST=1, HINORD_WEB_DIR (carpeta de la web con api/sync.php) "
                                         "y dos bases *_test distintas: la local (le instala triggers) y la «nube» de "
                                         "HINORD_SYNC_NUBE, que se vacía")
class TestSync(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with _admin(NUBE) as a, a.cursor() as c:   # la base de la "nube" debe existir (vacía); se limpia aquí
            c.execute("SET FOREIGN_KEY_CHECKS=0")
            c.execute("SELECT TABLE_NAME n, TABLE_TYPE t FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE()")
            for f in c.fetchall():
                c.execute(f"DROP {'VIEW' if f['t'] == 'VIEW' else 'TABLE'} `{f['n']}`")
        host, puerto = _servidor()
        env = dict(os.environ, HINORD_DB_HOST=host, HINORD_DB_PORT=str(puerto), HINORD_DB_NAME=NUBE, HINORD_DB_USER="hinord_user",
                   HINORD_DB_PASSWORD=CLAVE_DB, HINORD_SYNC_TOKEN=TOKEN)
        # Los avisos de PHP (p. ej. «Deprecated» en PHP 8.5) van al registro del servidor y no delante del JSON de la
        # respuesta, que el escritorio ya no podría leer. Así se configura PHP en un servidor de verdad.
        cls.php = subprocess.Popen(["php", "-d", "display_errors=0", "-d", "log_errors=1", "-S", f"127.0.0.1:{PUERTO}", "-t", RAIZ_WEB], env=env,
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
