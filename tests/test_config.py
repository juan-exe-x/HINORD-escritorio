"""Configuración: la sincronización con la web nunca se activa durante las pruebas ni con una base *_test."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import configparser
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QWidget

from hinord.config import DEFECTO, cargar_config, config_sync, es_local, sync_activo

app = QApplication.instance() or QApplication([])

PLANTILLA = """[base_datos]
database = {db}
[sincronizacion]
activo = si
url = {url}
token = token-de-prueba-0123456789
intervalo = {intervalo}
"""


@contextmanager
def entorno(db='ganadb', url='https://web.ejemplo/api/sync.php', intervalo='10', **variables):
    """config.ini temporal y un entorno sin variables HINORD_* (salvo las indicadas)."""
    with tempfile.TemporaryDirectory() as carpeta:
        ruta = Path(carpeta) / 'config.ini'
        ruta.write_text(PLANTILLA.format(db=db, url=url, intervalo=intervalo), encoding='utf-8')
        limpio = {k: v for k, v in os.environ.items() if not k.startswith('HINORD_')}
        limpio.update(variables, HINORD_CONFIG=str(ruta))
        with patch.dict(os.environ, limpio, clear=True):
            yield


class SincronizacionApagadaEnPruebas(unittest.TestCase):
    def test_el_paquete_de_pruebas_la_apaga(self):
        self.assertEqual(os.environ.get('HINORD_SYNC_DESACTIVADA'), '1')

    def test_variable_manda_sobre_config(self):
        with entorno():
            self.assertTrue(sync_activo())
        with entorno(HINORD_SYNC_DESACTIVADA='1'):
            self.assertFalse(sync_activo())
            self.assertFalse(config_sync()['activo'])

    def test_base_de_pruebas_no_va_a_la_web_real(self):
        with entorno(db='ganadb_test'):
            self.assertFalse(sync_activo())
        with entorno(db='ganadb', HINORD_DB_NAME='ganadb_test'):
            self.assertFalse(sync_activo())
        with entorno(db='ganadb_test', url='http://127.0.0.1:8765/api/sync.php'):   # servidor local de pruebas: sí
            self.assertTrue(sync_activo())

    def test_es_local(self):
        for url in ('http://localhost:8080/api/sync.php', 'http://127.0.0.1/x', 'http://[::1]:9/', 'http://web.localhost/'):
            self.assertTrue(es_local(url), url)
        for url in ('https://mi-finca.com/api/sync.php', 'http://192.168.1.20/api/sync.php', '', 'localhost'):
            self.assertFalse(es_local(url), url)

    def test_ventana_principal_no_arranca_la_sincronizacion(self):
        from hinord.gui.ventana_principal import VentanaPrincipal
        with entorno(HINORD_SYNC_DESACTIVADA='1'), patch('hinord.gui.ventana_principal.RegistroAnimales', QWidget):
            w = VentanaPrincipal('QA')
            self.addCleanup(w.deleteLater)
            self.assertIsNone(w.hilo_sync)
            self.assertEqual(w.etiqueta_sync.text(), 'Sincronización desactivada')


class ArchivoDeEjemplo(unittest.TestCase):
    """config.example.ini es lo que se copia como config.ini: debe leerse sin errores y traer todo lo que el programa usa."""
    RUTA = Path(__file__).resolve().parent.parent / 'config.example.ini'

    def test_trae_cada_opcion_que_lee_el_programa(self):
        lector = configparser.ConfigParser()
        lector.read(self.RUTA, encoding='utf-8')
        esperado = {'base_datos': set(DEFECTO), 'sincronizacion': {'activo', 'url', 'token', 'intervalo'}, 'web': {'url'}}
        for seccion, claves in esperado.items():
            with self.subTest(seccion=seccion):
                self.assertEqual(set(lector[seccion]), claves)

    def test_copiado_tal_cual_se_lee_y_no_sincroniza(self):
        limpio = {k: v for k, v in os.environ.items() if not k.startswith('HINORD_')}
        with patch.dict(os.environ, dict(limpio, HINORD_CONFIG=str(self.RUTA)), clear=True):
            cfg = cargar_config()
            self.assertEqual((cfg['host'], cfg['port'], cfg['database'], cfg['user']), ('127.0.0.1', '3306', 'ganadb', 'hinord_user'))
            self.assertEqual((config_sync()['activo'], config_sync()['intervalo']), (False, 10))
            self.assertFalse(sync_activo())

    def test_explica_las_variables_de_entorno_y_el_signo_de_porcentaje(self):
        texto = self.RUTA.read_text(encoding='utf-8')
        variables = ['HINORD_CONFIG', 'HINORD_SYNC_URL', 'HINORD_SYNC_TOKEN', 'HINORD_SYNC_DESACTIVADA', 'HINORD_WEB_URL']
        variables += [f'HINORD_DB_{v}' for v in ('HOST', 'PORT', 'NAME', 'USER', 'PASSWORD')]
        for variable in variables:
            self.assertIn(variable, texto)
        self.assertIn('%%', texto)


class IntervaloDeSincronizacion(unittest.TestCase):
    def test_numeros_validos_y_minimo(self):
        for escrito, esperado in [('10', 10), (' 25 ', 25), ('1', 3), ('0', 3), ('-5', 3), ('', 10)]:
            with self.subTest(escrito=escrito), entorno(intervalo=escrito):
                self.assertEqual(config_sync()['intervalo'], esperado)

    def test_un_valor_que_no_es_un_numero_usa_el_de_defecto_y_avisa(self):
        for escrito in ('10s', 'diez', '2.5'):
            with self.subTest(escrito=escrito), entorno(intervalo=escrito), self.assertLogs('hinord.config', 'WARNING'):
                self.assertEqual(config_sync()['intervalo'], 10)
                self.assertTrue(sync_activo())

    def test_la_ventana_principal_abre_con_un_intervalo_mal_escrito(self):
        # La ventana principal llama a sync_activo() al abrir: antes «intervalo = 10s» cerraba el programa tras el login.
        from hinord.gui.ventana_principal import VentanaPrincipal
        with entorno(intervalo='10s', HINORD_SYNC_DESACTIVADA='1'), patch('hinord.gui.ventana_principal.RegistroAnimales', QWidget):
            w = VentanaPrincipal('QA')
            self.addCleanup(w.deleteLater)
            self.assertIsNone(w.hilo_sync)


if __name__ == '__main__':
    unittest.main()
