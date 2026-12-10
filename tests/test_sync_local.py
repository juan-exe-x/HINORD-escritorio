"""Sincronización sin red ni MariaDB: una conexión simulada reproduce las situaciones delicadas."""
import copy
import gc
import io
import json
import os
import threading
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pymysql  # noqa: E402
from PySide6.QtCore import QObject  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from hinord.sync import hilo  # noqa: E402
from hinord.sync.agente import LOTE, ErrorAplicar, ErrorSync, Sincronizador  # noqa: E402

app = QApplication.instance() or QApplication([])


class BaseFalsa:
    """Lo mínimo de MariaDB que usa el agente: la tabla hinord_cambios, hinord_sync_estado y filas por tabla."""

    def __init__(self):
        self.cambios = {}            # id -> (tabla, pk_json, op)
        self.estado = {}
        self.filas = {}              # (tabla, pk) -> dict; «nombre» es único, como una llave UNIQUE
        self.sql = []
        self._copia = None

    def anotar(self, id_, tabla, pk, op='U'):
        self.cambios[id_] = (tabla, json.dumps([pk]), op)
        if op == 'U':
            self.filas[(tabla, pk)] = {'id': pk, 'nombre': f'fila {pk}'}

    def cursor(self):
        return CursorFalso(self)

    # Transacción: se guarda una copia al empezar y se restaura si se deshace.
    def begin(self):
        self._copia = copy.deepcopy((self.cambios, self.estado, self.filas))

    def commit(self):
        self._copia = None

    def rollback(self):
        if self._copia is not None:
            self.cambios, self.estado, self.filas = self._copia
            self._copia = None


class CursorFalso:
    def __init__(self, base):
        self.base, self.resultado = base, []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, sql, params=()):
        s, b = ' '.join(sql.split()), self.base
        b.sql.append(s)
        self.resultado = []
        if s.startswith('SELECT id,tabla,pk,op FROM hinord_cambios'):
            limite = params[-1]
            self.resultado = [dict(id=i, tabla=t, pk=pk, op=op) for i, (t, pk, op) in sorted(b.cambios.items())][:limite]
        elif s.startswith('DELETE FROM hinord_cambios WHERE id IN'):
            for i in params:
                b.cambios.pop(i, None)
        elif s.startswith('DELETE FROM hinord_cambios WHERE id<='):
            for i in [i for i in b.cambios if i <= params[0]]:
                b.cambios.pop(i)
        elif s.startswith('SELECT * FROM'):
            tabla = s.split('`')[1]
            fila = b.filas.get((tabla, params[0]))
            self.resultado = [dict(fila)] if fila else []
        elif s.startswith('SELECT valor FROM hinord_sync_estado'):
            v = b.estado.get(params[0])
            self.resultado = [{'valor': v}] if v is not None else []
        elif s.startswith('REPLACE INTO hinord_sync_estado'):
            b.estado[params[0]] = params[1]
        elif s.startswith('SET '):
            pass
        elif s.startswith('SELECT COLUMN_NAME c FROM information_schema.COLUMNS'):
            self.resultado = [{'c': 'id'}, {'c': 'nombre'}]
        elif s.startswith('SELECT 1 FROM `'):
            self.resultado = [{'1': 1}] if (s.split('`')[1], params[0]) in b.filas else []
        elif s.startswith('INSERT INTO `'):
            tabla = s.split('`')[1]
            columnas = [c.strip(' `') for c in s.split('(')[1].split(')')[0].split(',')]
            fila = dict(zip(columnas, params))
            self._revisar(tabla, fila)
            choca = self._choque(tabla, fila)
            if 'ON DUPLICATE KEY UPDATE' in s:
                # Como MariaDB: la fila existente se encuentra por la llave primaria O por cualquier llave UNIQUE.
                previa = (tabla, fila['id']) if (tabla, fila['id']) in b.filas else choca
                if previa:
                    b.filas.pop(previa)
                b.filas[(tabla, fila['id'])] = fila
            elif (tabla, fila['id']) in b.filas or choca:
                raise pymysql.err.IntegrityError(1062, f"Duplicate entry '{fila['nombre']}' for key 'nombre'")
            else:
                b.filas[(tabla, fila['id'])] = fila
        elif s.startswith('UPDATE `'):
            tabla = s.split('`')[1]
            columnas = [p.split('=')[0].strip(' `') for p in s.split(' SET ')[1].split(' WHERE ')[0].split(',')]
            cambios, pk = dict(zip(columnas, params[:-1])), params[-1]
            fila = dict(b.filas[(tabla, pk)], **cambios)
            self._revisar(tabla, fila)
            if self._choque(tabla, fila):
                raise pymysql.err.IntegrityError(1062, f"Duplicate entry '{fila['nombre']}' for key 'nombre'")
            b.filas[(tabla, pk)] = fila
        elif s.startswith('DELETE FROM `'):
            b.filas.pop((s.split('`')[1], params[0]), None)
        else:
            raise AssertionError(f'SQL no previsto en la prueba: {s}')
        return len(self.resultado)

    @staticmethod
    def _revisar(tabla, fila):
        if len(str(fila.get('nombre', ''))) > 20:                      # modo estricto de MariaDB
            raise pymysql.err.DataError(1406, "Data too long for column 'nombre' at row 1")

    def _choque(self, tabla, fila):
        """Otra fila (con otra llave primaria) que ya usa el mismo «nombre», que es UNIQUE."""
        return next(((t, k) for (t, k), f in self.base.filas.items() if t == tabla and k != fila['id'] and f['nombre'] == fila['nombre']), None)

    def fetchall(self):
        return list(self.resultado)

    def fetchone(self):
        return self.resultado[0] if self.resultado else None


class Subida(unittest.TestCase):
    def setUp(self):
        self.base = BaseFalsa()
        self.enviados = []
        self.s = Sincronizador(url='http://127.0.0.1:9/api/sync.php', token='token-de-prueba-0123456789')
        self.s._llamar = self.llamar
        self.al_enviar = None

    def llamar(self, accion, **datos):
        self.assertEqual(accion, 'push')
        self.enviados.extend(c['pk'][0] for c in datos['cambios'])
        if self.al_enviar:
            self.al_enviar()
        return {'ok': True}

    def test_cambio_que_confirma_tarde_no_se_pierde(self):
        """Una transacción tomó el id 5 pero confirmó después de que se leyera el 7: el 5 debe subir igual."""
        self.base.anotar(7, 'insumo', 7)
        self.al_enviar = lambda: self.base.anotar(5, 'insumo', 5)       # aparece mientras se envía el lote
        self.assertEqual(self.s.subir(self.base, {'insumo': ['id']}), 1)
        self.assertIn(5, [i for i in self.base.cambios])                 # no se borró sin subir
        self.al_enviar = None
        self.assertEqual(self.s.subir(self.base, {'insumo': ['id']}), 1)
        self.assertEqual(sorted(self.enviados), [5, 7])
        self.assertEqual(self.base.cambios, {})

    def test_varios_lotes_y_ultimo_cambio_por_fila(self):
        for i in range(1, LOTE + 11):
            self.base.anotar(i, 'insumo', i % (LOTE + 5) or 1)
        self.base.anotar(LOTE + 20, 'insumo', 3, op='D')
        self.s.subir(self.base, {'insumo': ['id']})
        self.assertEqual(self.base.cambios, {})
        self.assertIn(3, self.enviados)

    def test_tabla_desconocida_se_descarta_sin_enviar(self):
        self.base.anotar(1, 'tabla_vieja', 1)
        self.assertEqual(self.s.subir(self.base, {'insumo': ['id']}), 0)
        self.assertEqual((self.enviados, self.base.cambios), ([], {}))

    def test_al_cerrar_se_detiene_entre_lotes(self):
        """Se cierra la sesión mientras se envía el primer lote: no se empieza el segundo y no se pierde nada."""
        for i in range(1, 2 * LOTE + 1):
            self.base.anotar(i, 'insumo', i)
        cerrar = []
        self.s.parar = lambda: bool(cerrar)
        self.al_enviar = lambda: cerrar.append(True)
        self.assertEqual(self.s.subir(self.base, {'insumo': ['id']}), LOTE)
        self.assertEqual(sorted(self.base.cambios), list(range(LOTE + 1, 2 * LOTE + 1)))   # quedan para la próxima vez
        cerrar.clear()
        self.al_enviar = None
        self.assertEqual(self.s.subir(self.base, {'insumo': ['id']}), LOTE)
        self.assertEqual(self.base.cambios, {})

    def test_si_ya_se_pidio_parar_no_baja_nada(self):
        self.s.parar = lambda: True
        self.s._llamar = lambda *a, **k: self.fail('no debía llamar a la web')
        self.assertEqual(self.s.bajar(self.base, {'insumo': ['id']}), 0)
        self.assertEqual(self.s.subir(self.base, {'insumo': ['id']}), 0)


class Bajada(unittest.TestCase):
    """Lo que llega de la web se aplica por lotes completos: o todo el lote junto con su marca «bajado hasta», o nada."""

    def setUp(self):
        self.base = BaseFalsa()
        self.base.filas[('insumo', 1)] = {'id': 1, 'nombre': 'Sal'}
        self.base.filas[('insumo', 2)] = {'id': 2, 'nombre': 'Jeringa'}
        self.s = Sincronizador(url='http://127.0.0.1:9/api/sync.php', token='token-de-prueba-0123456789')
        self.respuesta = {}
        self.s._llamar = lambda accion, **datos: dict(self.respuesta, ok=True)

    def test_lote_correcto_se_aplica_con_su_marca(self):
        self.respuesta = {'cambios': [dict(t='insumo', pk=[3], op='U', fila={'id': 3, 'nombre': 'Aguja'}),
                                      dict(t='insumo', pk=[1], op='D', fila=None)], 'hasta': 40}
        self.assertEqual(self.s.bajar(self.base, {'insumo': ['id']}), 2)
        self.assertEqual(sorted(k[1] for k in self.base.filas), [2, 3])
        self.assertEqual(self.base.estado['pull_hasta'], '40')

    def test_si_una_fila_falla_no_queda_nada_del_lote(self):
        antes = copy.deepcopy(self.base.filas)
        self.respuesta = {'cambios': [dict(t='insumo', pk=[3], op='U', fila={'id': 3, 'nombre': 'Aguja'}),
                                      dict(t='insumo', pk=[4], op='U', fila={'id': 4, 'nombre': 'Un nombre demasiado largo para la columna'}),
                                      dict(t='insumo', pk=[2], op='D', fila=None)], 'hasta': 41}
        with self.assertRaises(ErrorAplicar) as ctx:
            self.s.bajar(self.base, {'insumo': ['id']})
        texto = str(ctx.exception)
        self.assertIn('«insumo»', texto)
        self.assertIn('[4]', texto)
        self.assertIn('Data too long', texto)
        self.assertIsInstance(ctx.exception, ErrorSync)                       # sincronizar.py lo sigue mostrando
        self.assertEqual(self.base.filas, antes)                              # ni la fila 3 ni el borrado de la 2
        self.assertNotIn('pull_hasta', self.base.estado)                      # se volverá a pedir el mismo lote

    def test_fila_que_choca_por_un_dato_unico_no_pisa_otra_fila(self):
        """La web manda la fila 4 con el nombre «Sal», que aquí ya usa la fila 1 («nombre» es UNIQUE, como el IDICA de un
        animal). Antes se sobrescribía la fila 1 y hasta cambiaba su id; ahora no se aplica nada y se avisa."""
        antes = copy.deepcopy(self.base.filas)
        self.respuesta = {'cambios': [dict(t='insumo', pk=[3], op='U', fila={'id': 3, 'nombre': 'Aguja'}),
                                      dict(t='insumo', pk=[4], op='U', fila={'id': 4, 'nombre': 'Sal'})], 'hasta': 42}
        with self.assertRaises(ErrorAplicar) as ctx:
            self.s.bajar(self.base, {'insumo': ['id']})
        self.assertIn('Duplicate entry', str(ctx.exception))
        self.assertIn('[4]', str(ctx.exception))
        self.assertEqual(self.base.filas, antes)                              # la fila 1 sigue siendo la 1, con su nombre
        self.assertNotIn('pull_hasta', self.base.estado)

    def test_actualiza_e_inserta_por_llave_primaria(self):
        self.respuesta = {'cambios': [dict(t='insumo', pk=[1], op='U', fila={'id': 1, 'nombre': 'Sal mineral'}),
                                      dict(t='insumo', pk=[5], op='U', fila={'id': 5, 'nombre': 'Sal'}),        # «Sal» quedó libre
                                      dict(t='insumo', pk=[2], op='U', fila={'id': 2, 'nombre': 'Jeringa'})], 'hasta': 43}
        self.assertEqual(self.s.bajar(self.base, {'insumo': ['id']}), 3)
        self.assertEqual({k[1]: f['nombre'] for k, f in self.base.filas.items()}, {1: 'Sal mineral', 2: 'Jeringa', 5: 'Sal'})
        self.assertEqual(self.base.estado['pull_hasta'], '43')

    def test_fila_sin_su_llave_primaria_se_avisa(self):
        self.respuesta = {'cambios': [dict(t='insumo', pk=[6], op='U', fila={'nombre': 'Sin id'})], 'hasta': 44}
        with self.assertRaisesRegex(ErrorAplicar, "no trae la columna 'id'"):
            self.s.bajar(self.base, {'insumo': ['id']})

    def test_hilo_avisa_el_dato_que_choca_y_no_dice_sin_conexion(self):
        textos = []
        h = hilo.HiloSync()

        class SincronizadorConConflicto:
            def __init__(self, parar=None):
                pass

            def ciclo(self):
                h._salir = True
                raise ErrorAplicar('No se pudo aplicar un cambio de la web en la tabla «registro» (fila [7]): Duplicate entry')

        h.estado.connect(lambda texto, ok: textos.append((texto, ok)))
        with patch.object(hilo, 'Sincronizador', SincronizadorConConflicto), patch.object(hilo, 'config_sync', return_value={'intervalo': 10}):
            h.run()                                                           # en este mismo hilo: una sola vuelta
        self.assertEqual(len(textos), 1)
        self.assertTrue(textos[0][0].startswith('⚠'), textos)
        self.assertNotIn('Sin conexión', textos[0][0])
        self.assertFalse(textos[0][1])


class CerrarSesion(unittest.TestCase):
    """Cerrar sesión mientras la web tarda en responder no debe tumbar el programa."""

    def test_envio_lento_no_impide_cerrar_la_ventana(self):
        entro, soltar = threading.Event(), threading.Event()
        vio_parar = []

        class SincronizadorLento:
            def __init__(self, parar=None):
                self.parar = parar

            def ciclo(self):
                entro.set()
                soltar.wait(10)                  # la web no responde todavía
                vio_parar.append(self.parar())
                return {'subidos': 0, 'bajados': 0}

        ventana = QObject()
        with patch.object(hilo, 'Sincronizador', SincronizadorLento), patch.object(hilo, 'config_sync', return_value={'intervalo': 10}), \
                patch.object(hilo.HiloSync, 'ESPERA_MS', 50):
            h = hilo.HiloSync(ventana)
            h.start()
            try:
                self.assertTrue(entro.wait(5))
                inicio = time.monotonic()
                h.detener()
                self.assertLess(time.monotonic() - inicio, 2)
                self.assertTrue(h.isRunning())
                self.assertIsNone(h.parent())                    # ya no se destruye junto con la ventana
                self.assertIn(h, hilo._cerrando)
                del ventana                                      # cerrar sesión destruye la ventana
                gc.collect()
                app.processEvents()
            finally:
                soltar.set()
                self.assertTrue(h.wait(5000))
        app.processEvents()                                      # entrega la señal finished
        self.assertNotIn(h, hilo._cerrando)
        self.assertEqual(vio_parar, [True])


class RespuestaFalsa(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class SoloHttps(unittest.TestCase):
    """La clave viaja en cada envío: por http:// solo se permite hablar con un servidor de este equipo."""

    def llamar(self, url):
        with patch('urllib.request.urlopen', return_value=RespuestaFalsa(b'{"ok": true}')) as abrir:
            resultado = Sincronizador(url=url, token='token-de-prueba-0123456789')._llamar('ping')
        return resultado, abrir

    def test_http_remoto_se_rechaza_sin_enviar_nada(self):
        for url in ('http://mi-finca.com/api/sync.php', 'http://192.168.1.20:8080/api/sync.php', 'mi-finca.com/api/sync.php'):
            with self.subTest(url=url), patch('urllib.request.urlopen') as abrir:
                with self.assertRaisesRegex(ErrorSync, 'https://'):
                    Sincronizador(url=url, token='token-de-prueba-0123456789')._llamar('ping')
                abrir.assert_not_called()

    def test_respuesta_que_no_es_json_muestra_lo_que_llego(self):
        # Así respondía el sync.php de la web con PHP 8.5: el aviso en HTML delante del JSON. Antes el mensaje solo
        # preguntaba «¿URL correcta?», aunque la URL estaba bien.
        aviso = (b'<br />\n<b>Deprecated</b>:  Constant PDO::MYSQL_ATTR_INIT_COMMAND is deprecated since 8.5 in '
                 b'<b>/var/www/includes/db.php</b> on line <b>20</b><br />\n{"ok":true}')
        with patch('urllib.request.urlopen', return_value=RespuestaFalsa(aviso)):
            with self.assertRaises(ErrorSync) as ctx:
                Sincronizador(url='https://mi-finca.com/api/sync.php', token='token-de-prueba-0123456789')._llamar('ping')
        self.assertIn('Respondió: «Deprecated: Constant PDO::MYSQL_ATTR_INIT_COMMAND is deprecated', str(ctx.exception))
        self.assertNotIn('<b>', str(ctx.exception))
        with patch('urllib.request.urlopen', return_value=RespuestaFalsa(b'')):
            with self.assertRaisesRegex(ErrorSync, r'no respondió con JSON \(¿URL correcta\? ¿PHP muestra avisos en la respuesta\?\)$'):
                Sincronizador(url='https://mi-finca.com/api/sync.php', token='token-de-prueba-0123456789')._llamar('ping')

    def test_https_y_local_si_se_envian(self):
        for url in ('https://mi-finca.com/api/sync.php', 'HTTPS://mi-finca.com/api/sync.php', 'http://localhost:8080/api/sync.php',
                    'http://127.0.0.1:8765/api/sync.php'):
            with self.subTest(url=url):
                resultado, abrir = self.llamar(url)
                self.assertEqual(resultado, {'ok': True})
                abrir.assert_called_once()


if __name__ == '__main__':
    unittest.main()
