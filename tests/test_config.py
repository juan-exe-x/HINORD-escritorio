"""Configuración: la sincronización con la web nunca se activa durante las pruebas ni con una base *_test."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QWidget

from hinord.config import config_sync, es_local, sync_activo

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


if __name__ == '__main__':
    unittest.main()
