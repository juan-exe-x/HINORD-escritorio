"""Archivos de instalación y del script de pruebas: que una instalación desde cero tenga todo lo necesario."""
import ast
import io
import os
import re
import shutil
import subprocess
import tempfile
import tokenize
import unittest
from contextlib import closing
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from unittest.mock import patch

try:
    from packaging.requirements import Requirement
except ImportError:      # packaging llega con pytest; con «python -m unittest» sin pytest, esas pruebas se saltan
    Requirement = None

from hinord import seguridad

RAIZ = Path(__file__).resolve().parent.parent
CON_BASE = os.environ.get('HINORD_TEST_DB') == '1' and os.environ.get('HINORD_DB_NAME', '').endswith('_test')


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

    @unittest.skipUnless(Requirement, 'requiere el paquete packaging (viene con pytest)')
    def test_lo_instalado_cumple_los_requisitos(self):
        """Un venv viejo debe decir qué actualizar. Con PySide6 6.12.0 las pruebas pasaban y Python se caía al terminar
        (Segmentation fault), sin ninguna pista de la causa."""
        for archivo in ('requirements.txt', 'requirements-dev.txt'):
            for linea in lineas(archivo):
                if linea.startswith('-r'):
                    continue
                req = Requirement(linea)
                with self.subTest(archivo=archivo, paquete=req.name):
                    try:
                        instalada = version(req.name)
                    except PackageNotFoundError:
                        self.fail(f'{req.name} no está instalado. Ejecute: pip install -r requirements-dev.txt')
                    self.assertIn(instalada, req.specifier, f'{req.name} {instalada} no cumple {req.specifier} ({archivo}). '
                                                            'Ejecute: pip install -r requirements-dev.txt')

    @unittest.skipUnless(Requirement, 'requiere el paquete packaging (viene con pytest)')
    def test_no_admite_pyside6_6_12_0(self):
        pyside = next(Requirement(l) for l in lineas('requirements.txt') if l.lower().startswith('pyside6'))
        self.assertNotIn('6.12.0', pyside.specifier)
        self.assertIn('6.12.1', pyside.specifier)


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


def archivos_python(raiz=None):
    """Los .py del programa y de sus pruebas: sin el venv, las carpetas ocultas (.claude, .git…) ni los respaldos
    _respaldo_* que git ignora. Antes, en la carpeta principal, también se revisaban los respaldos."""
    raiz = raiz or RAIZ
    return sorted(p for p in raiz.rglob('*.py')
                  if not any(d in ('venv', '__pycache__') or d.startswith(('.', '_respaldo_')) for d in p.relative_to(raiz).parts[:-1]))


class VersionDePython(unittest.TestCase):
    """El README y requirements.txt prometen Python 3.10 o superior: el código no debe usar nada más nuevo."""

    def test_solo_revisa_el_programa_y_sus_pruebas(self):
        with tempfile.TemporaryDirectory() as t:
            raiz = Path(t)
            for f in ('app.py', 'hinord/dao/x.py', 'venv/lib/y.py', '.venv/z.py', '.claude/worktrees/copia/app.py',
                      '_respaldo_antes_sync/app.py', 'hinord/__pycache__/w.py'):
                (raiz / f).parent.mkdir(parents=True, exist_ok=True)
                (raiz / f).write_text('', encoding='utf-8')
            self.assertEqual([p.relative_to(raiz).as_posix() for p in archivos_python(raiz)], ['app.py', 'hinord/dao/x.py'])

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

    def test_la_guia_del_readme_aplica_cada_script_de_database(self):
        # Un script de database/ que no esté en la guía no se aplicaría en una instalación nueva.
        readme = (RAIZ / 'README.md').read_text(encoding='utf-8')
        en_la_guia = re.findall(r'ganadb < database/([\w.-]+\.sql)', readme)
        self.assertEqual(len(en_la_guia), len(set(en_la_guia)), en_la_guia)
        self.assertEqual(sorted(en_la_guia), sorted(p.name for p in (RAIZ / 'database').glob('*.sql')))

    def test_los_enlaces_entre_documentos_llevan_a_algo_que_existe(self):
        documentos = [RAIZ / 'README.md', RAIZ / 'CHANGELOG.md', RAIZ / 'GUIA_SINCRONIZACION.md', *sorted((RAIZ / 'docs').glob('*.md'))]
        revisados = 0
        for doc in documentos:
            for destino in re.findall(r'\]\(([^)\s]+)\)', doc.read_text(encoding='utf-8')):
                if destino.startswith(('http://', 'https://', 'mailto:')):
                    continue
                ruta, _, ancla = destino.partition('#')
                archivo = (doc.parent / ruta) if ruta else doc
                with self.subTest(documento=doc.name, enlace=destino):
                    self.assertTrue(archivo.exists(), f'{doc.name}: no existe {destino}')
                    if ancla:
                        self.assertIn(ancla, anclas(archivo), f'{doc.name}: no hay un título para #{ancla}')
                revisados += 1
        self.assertGreater(revisados, 10)


def anclas(archivo):
    """Las anclas que GitHub crea para los títulos de un .md: minúsculas, sin puntuación y con guiones."""
    titulos = re.findall(r'^#{1,6} +(.+?) *$', archivo.read_text(encoding='utf-8'), re.M)
    return {re.sub(r'[^\w\- ]', '', t.lower()).replace(' ', '-') for t in titulos}


def modelo_de_datos():
    """(texto, entidades, relaciones) de docs/MODELO_DATOS.md: entidades = {tabla: {columna: {'PK', 'FK'…}}} del
    diagrama Mermaid y relaciones = {(tabla de arriba, tabla que la referencia)}."""
    texto = (RAIZ / 'docs' / 'MODELO_DATOS.md').read_text(encoding='utf-8')
    bloque = re.search(r'```mermaid\n(.*?)```', texto, re.S).group(1)
    entidades = {}
    for nombre, cuerpo in re.findall(r'^\s*(\w+) \{\n(.*?)^\s*\}', bloque, re.S | re.M):
        entidades[nombre] = {m.group(1): set(re.findall(r'PK|FK|UK', m.group(2) or ''))
                             for m in (re.match(r'\s*\w+ (\w+)((?: (?:PK|FK|UK),?)*)(?: "[^"]*")?\s*$', l)
                                       for l in cuerpo.splitlines()) if m}
    relaciones = set(re.findall(r'^\s*(\w+) [|o}]{2}--[|o{]{2} (\w+) :', bloque, re.M))
    return texto, entidades, relaciones


class ModeloDeDatos(unittest.TestCase):
    """docs/MODELO_DATOS.md debe seguir al día con lo que consulta el programa."""

    def setUp(self):
        self.texto, self.entidades, self.relaciones = modelo_de_datos()

    def test_nombra_cada_tabla_y_vista_que_usa_el_programa(self):
        sql = re.compile(r'\b(?:FROM|JOIN|INTO|UPDATE|EXISTS)\s+`?([A-Za-z_]\w*)`?')
        usadas = {m.group(1) for p in (RAIZ / 'hinord').rglob('*.py') for m in sql.finditer(p.read_text(encoding='utf-8'))}
        usadas -= {'information_schema'}
        self.assertGreater(len(usadas), 20)
        for tabla in sorted(usadas):
            with self.subTest(tabla=tabla):
                self.assertTrue(tabla in self.entidades or f'`{tabla}`' in self.texto, tabla)

    def test_el_diagrama_se_lee_y_sus_relaciones_unen_tablas_dibujadas(self):
        self.assertGreaterEqual(len(self.entidades), 17)
        self.assertGreaterEqual(len(self.relaciones), 16)          # pares distintos: gestación y cría usan registro varias veces
        self.assertEqual(self.entidades['registro']['IDICA'], {'UK'})
        self.assertEqual(self.entidades['hinord_anulacion_uso']['id_uso'], {'PK', 'FK'})
        for arriba, abajo in self.relaciones:
            with self.subTest(relacion=f'{arriba} -> {abajo}'):
                self.assertIn(arriba, self.entidades)
                self.assertIn(abajo, self.entidades)


@unittest.skipUnless(CON_BASE, 'Requiere HINORD_TEST_DB=1 y una base *_test (bash ejecutar_pruebas.sh)')
class ModeloDeDatosEnLaBase(unittest.TestCase):
    """Cada llave foránea de la base aparece en el diagrama, y las que borran en cascada o dejan NULL lo dicen."""

    def test_cada_llave_foranea_esta_documentada(self):
        from hinord.conexion import conectar
        texto, entidades, relaciones = modelo_de_datos()
        with closing(conectar()) as con, con.cursor() as cur:
            cur.execute('SELECT k.TABLE_NAME AS t, k.COLUMN_NAME AS c, k.REFERENCED_TABLE_NAME AS r, rc.DELETE_RULE AS regla '
                        'FROM information_schema.KEY_COLUMN_USAGE k JOIN information_schema.REFERENTIAL_CONSTRAINTS rc '
                        'ON rc.CONSTRAINT_SCHEMA = k.TABLE_SCHEMA AND rc.CONSTRAINT_NAME = k.CONSTRAINT_NAME AND rc.TABLE_NAME = k.TABLE_NAME '
                        'WHERE k.TABLE_SCHEMA = DATABASE() AND k.REFERENCED_TABLE_NAME IS NOT NULL')
            llaves = cur.fetchall()
        self.assertGreaterEqual(len(llaves), 19)
        for f in llaves:
            with self.subTest(llave=f"{f['t']}.{f['c']} -> {f['r']}"):
                if f['t'] in entidades:
                    self.assertIn('FK', entidades[f['t']].get(f['c'], set()))
                    self.assertIn((f['r'], f['t']), relaciones)
                if f['regla'] not in ('RESTRICT', 'NO ACTION') and (f['t'] in entidades or f"`{f['t']}`" in texto):
                    self.assertTrue(f"`{f['t']}.{f['c']}`" in texto, f"{f['regla']}: falta `{f['t']}.{f['c']}` en el documento")


class Modulos(unittest.TestCase):
    """docs/MODULOS.md debe nombrar cada archivo del programa y cada pantalla del menú lateral."""

    def setUp(self):
        self.texto = (RAIZ / 'docs' / 'MODULOS.md').read_text(encoding='utf-8')

    def test_nombra_cada_archivo_del_programa_y_cada_script(self):
        archivos = [p for p in (RAIZ / 'hinord').rglob('*.py') if p.name != '__init__.py' and '__pycache__' not in p.parts]
        archivos += sorted(RAIZ.glob('*.py')) + [RAIZ / 'ejecutar_pruebas.sh']
        self.assertGreater(len(archivos), 40)
        for p in archivos:
            with self.subTest(archivo=str(p.relative_to(RAIZ))):
                self.assertTrue(f'{p.name}`' in self.texto, f'falta `{p.name}`')   # `animal_dao.py` o `modelos/animal.py`

    def test_describe_cada_pantalla_del_menu_lateral(self):
        codigo = (RAIZ / 'hinord' / 'gui' / 'ventana_principal.py').read_text(encoding='utf-8')
        entradas = re.findall(r'\(\s*"[^"\s]*\s+([^"]+)",\s*\("\w+",\s*[^,]+,\s*(\w+)\)\)', codigo)
        self.assertGreaterEqual(len(entradas), 11)
        for etiqueta, clase in entradas:
            with self.subTest(menu=etiqueta):
                self.assertTrue(f'| {etiqueta} |' in self.texto, f'falta la fila «{etiqueta}»')
                self.assertTrue(f'`{clase}`' in self.texto, f'falta la clase `{clase}`')


if __name__ == '__main__':
    unittest.main()
