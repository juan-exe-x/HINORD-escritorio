"""Archivos de instalación y del script de pruebas: que una instalación desde cero tenga todo lo necesario."""
import io
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from hinord import seguridad

RAIZ = Path(__file__).resolve().parent.parent


def lineas(nombre):
    return [l.split('#')[0].strip() for l in (RAIZ / nombre).read_text(encoding='utf-8').splitlines() if l.split('#')[0].strip()]


def sentencias_sql(ruta):
    """Sentencias de un script .sql sin comentarios de línea, en una sola línea cada una."""
    texto = '\n'.join(l.split('--')[0] for l in ruta.read_text(encoding='utf-8').splitlines())
    return [' '.join(s.split()) for s in texto.split(';') if s.strip()]


class ScriptsSql(unittest.TestCase):
    """Los scripts de database/ se aplican sobre una base que quizá ya los tiene: repetirlos no debe fallar ni duplicar."""
    REPETIBLE = re.compile(r'^(CREATE (TABLE|INDEX) IF NOT EXISTS|CREATE OR REPLACE |INSERT IGNORE )', re.IGNORECASE)

    def test_cada_sentencia_se_puede_ejecutar_dos_veces(self):
        scripts = sorted((RAIZ / 'database').glob('*.sql'))
        self.assertTrue(scripts)
        for ruta in scripts:
            for s in sentencias_sql(ruta):
                with self.subTest(script=ruta.name, sentencia=s[:70]):
                    self.assertRegex(s, self.REPETIBLE)


class Dependencias(unittest.TestCase):
    def test_requirements_tiene_lo_que_importa_el_programa(self):
        paquetes = {l.split('>')[0].split('=')[0].split('<')[0].strip().lower() for l in lineas('requirements.txt')}
        self.assertTrue({'pymysql', 'pyside6-essentials', 'openpyxl'} <= paquetes, paquetes)

    def test_requirements_dev_incluye_pytest(self):
        """Antes pytest no estaba en ningún archivo: en un venv nuevo ejecutar_pruebas.sh fallaba con «No module named pytest»."""
        dev = lineas('requirements-dev.txt')
        self.assertIn('-r requirements.txt', dev)
        self.assertTrue(any(l.lower().startswith('pytest') for l in dev), dev)


class ScriptDePruebas(unittest.TestCase):
    def setUp(self):
        self.texto = (RAIZ / 'ejecutar_pruebas.sh').read_text(encoding='utf-8')

    def test_revisa_pytest_antes_de_pedir_sudo_y_copiar_la_base(self):
        self.assertLess(self.texto.index('import pytest'), self.texto.index('sudo -v'))
        self.assertIn('requirements-dev.txt', self.texto)

    def test_nunca_sincroniza_y_devuelve_el_resultado_de_pytest(self):
        self.assertIn('export HINORD_SYNC_DESACTIVADA=1', self.texto)
        self.assertLess(self.texto.index('set -o pipefail'), self.texto.index('python -m pytest'))

    @unittest.skipUnless(shutil.which('bash'), 'bash no disponible')
    def test_sintaxis_bash(self):
        r = subprocess.run(['bash', '-n', str(RAIZ / 'ejecutar_pruebas.sh')], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


class Documentacion(unittest.TestCase):
    def test_el_comando_del_readme_para_crear_un_usuario_da_un_hash_valido(self):
        # El README decía que los usuarios se crean en el programa de escritorio, que no tiene esa pantalla. Ahora
        # explica cómo crearlos en MariaDB; esta prueba ejecuta el comando que copia el usuario.
        readme = (RAIZ / 'README.md').read_text(encoding='utf-8')
        linea = next(l.strip() for l in readme.splitlines() if 'hashear(getpass.getpass(' in l)
        codigo = re.fullmatch(r'python -c "(.+)"', linea).group(1)
        with patch('getpass.getpass', return_value='Clave-de-prueba'), patch('sys.stdout', new_callable=io.StringIO) as salida:
            exec(codigo, {})
        guardado = salida.getvalue().strip()
        self.assertTrue(seguridad.es_hash(guardado), guardado)
        self.assertTrue(seguridad.verificar('Clave-de-prueba', guardado))
        self.assertNotIn("'", guardado)                                        # cabe tal cual entre comillas simples

    def test_la_guia_dice_que_tablas_no_viajan_con_la_sincronizacion(self):
        from hinord.sync.agente import EXCLUIDAS
        guia = (RAIZ / 'GUIA_SINCRONIZACION.md').read_text(encoding='utf-8')
        for tabla in EXCLUIDAS - {'hinord_cambios', 'hinord_sync_estado'}:
            self.assertIn(f'`{tabla}`', guia)


if __name__ == '__main__':
    unittest.main()
