"""Sincronización sin red ni MariaDB: una conexión simulada reproduce las situaciones delicadas."""
import io
import json
import unittest
from unittest.mock import patch

from hinord.sync.agente import LOTE, ErrorSync, Sincronizador


class BaseFalsa:
    """Lo mínimo de MariaDB que usa el agente: la tabla hinord_cambios, hinord_sync_estado y filas por tabla."""

    def __init__(self):
        self.cambios = {}            # id -> (tabla, pk_json, op)
        self.estado = {}
        self.filas = {}              # (tabla, pk) -> dict
        self.sql = []

    def anotar(self, id_, tabla, pk, op='U'):
        self.cambios[id_] = (tabla, json.dumps([pk]), op)
        if op == 'U':
            self.filas[(tabla, pk)] = {'id': pk, 'nombre': f'fila {pk}'}

    def cursor(self):
        return CursorFalso(self)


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
        else:
            raise AssertionError(f'SQL no previsto en la prueba: {s}')
        return len(self.resultado)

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

    def test_https_y_local_si_se_envian(self):
        for url in ('https://mi-finca.com/api/sync.php', 'HTTPS://mi-finca.com/api/sync.php', 'http://localhost:8080/api/sync.php',
                    'http://127.0.0.1:8765/api/sync.php'):
            with self.subTest(url=url):
                resultado, abrir = self.llamar(url)
                self.assertEqual(resultado, {'ok': True})
                abrir.assert_called_once()


if __name__ == '__main__':
    unittest.main()
