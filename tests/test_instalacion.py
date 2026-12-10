"""Archivos de instalación y del script de pruebas: que una instalación desde cero tenga todo lo necesario."""
import ast
import io
import re
import shutil
import subprocess
import tokenize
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

    def test_cada_dependencia_tiene_minimo_y_tope(self):
        # Sin tope, una instalación nueva podía traer una versión mayor (PySide6 7, PyMySQL 2…) nunca probada.
        for archivo in ('requirements.txt', 'requirements-dev.txt'):
            for linea in lineas(archivo):
                if not linea.startswith('-r'):
                    with self.subTest(archivo=archivo, linea=linea):
                        self.assertRegex(linea, r'^[A-Za-z0-9_.-]+>=[\d.]+,<[\d.]+$')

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


def archivos_python():
    return sorted(p for p in RAIZ.rglob('*.py') if not {'venv', '.venv', '.claude', '__pycache__'} & set(p.relative_to(RAIZ).parts))


class VersionDePython(unittest.TestCase):
    """El README y requirements.txt prometen Python 3.10 o superior: el código no debe usar nada más nuevo."""

    def test_todo_el_codigo_es_sintaxis_de_python_3_10(self):
        for ruta in archivos_python():
            with self.subTest(archivo=str(ruta.relative_to(RAIZ))):
                ast.parse(ruta.read_text(encoding='utf-8'), filename=str(ruta), feature_version=(3, 10))

    @unittest.skipUnless(hasattr(tokenize, 'FSTRING_START'), 'el tokenizador separa los f-strings desde Python 3.12')
    def test_ningun_f_string_usa_lo_que_solo_acepta_python_3_12(self):
        # ast con feature_version no lo detecta: la misma comilla, una barra invertida o un comentario dentro de {}.
        for ruta in archivos_python():
            pila = []
            for tok in tokenize.generate_tokens(io.StringIO(ruta.read_text(encoding='utf-8')).readline):
                dentro = bool(pila) and pila[-1][1] > 0
                if tok.type == tokenize.FSTRING_START:
                    comilla = tok.string.lstrip('rRfFbBuU')[0]
                    self.assertFalse(dentro and comilla == pila[-1][0], f'{ruta.name}:{tok.start[0]}')
                    pila.append([comilla, 0])
                elif tok.type == tokenize.FSTRING_END:
                    pila.pop()
                elif pila and tok.type == tokenize.OP and tok.string in '{}':
                    pila[-1][1] += 1 if tok.string == '{' else -1
                elif dentro and tok.type == tokenize.STRING:
                    self.assertNotEqual(tok.string.lstrip('rRbBuU')[0], pila[-1][0], f'{ruta.name}:{tok.start[0]}')
                    self.assertNotIn('\\', tok.string, f'{ruta.name}:{tok.start[0]}')
                elif dentro and tok.type == tokenize.COMMENT:
                    self.fail(f'comentario dentro de un f-string en {ruta.name}:{tok.start[0]}')

    def test_app_revisa_la_version_antes_de_importar_el_programa(self):
        texto = (RAIZ / 'app.py').read_text(encoding='utf-8')
        revision = texto.index('sys.version_info < (3, 10)')
        self.assertLess(revision, texto.index('from PySide6'))
        self.assertLess(revision, texto.index('from hinord'))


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
