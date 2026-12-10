"""Agente de sincronización escritorio <-> web.

Cómo funciona (en corto):
  * En cada base hay una tabla `hinord_cambios` y unos triggers que anotan qué fila se insertó, cambió o borró.
  * El escritorio SUBE esas anotaciones a `api/sync.php` (HTTPS + clave secreta) y BAJA las que hizo la web.
  * Lo que se aplica desde el otro lado no se vuelve a anotar (variable de sesión @hinord_sync), así no hay rebote.
  * Si no hay internet, las anotaciones se acumulan y se envían cuando vuelva la conexión.
Conflicto (la misma fila editada en los dos lados a la vez): gana el último cambio que llega.
"""
import base64
import datetime as dt
import decimal
import hashlib
import json
import logging
import re
import urllib.error
import urllib.request

import pymysql

from ..config import config_sync, es_local, sync_activo  # noqa: F401  (se reexportan)
from .. import seguridad
from ..conexion import conectar
from ..dao.usuario_dao import migrar_a_hash
from . import anti_bot

EXCLUIDAS = {"usuario", "usuarios_web", "hinord_cambios", "hinord_sync_estado"}
LOTE = 300
log = logging.getLogger(__name__)


class ErrorSync(Exception):
    pass


class ErrorAplicar(ErrorSync):
    """Un cambio que llegó de la web no se pudo guardar en esta base (por ejemplo, choca con un dato local).
    No es falta de conexión: hay que revisar la fila que nombra el mensaje."""


def sin_llaves_foraneas(ddl: str) -> str:
    """La copia de la nube no necesita FOREIGN KEY (los datos ya vienen validados del escritorio y se aplican con
    FOREIGN_KEY_CHECKS=0). Quitarlas evita errores de nombres de restricción repetidos y de orden de creación."""
    lineas = ddl.split("\n")
    util = [l for l in lineas if not (l.strip().upper().startswith("CONSTRAINT") and "FOREIGN KEY" in l.upper())]
    for i in range(len(util) - 1, -1, -1):          # la última definición antes de ") ENGINE" no lleva coma
        if util[i].lstrip().startswith(")"):
            if i and util[i - 1].rstrip().endswith(","):
                util[i - 1] = util[i - 1].rstrip()[:-1]
            break
    return "\n".join(util)


def _valor(v):
    if isinstance(v, (dt.datetime, dt.date)):
        return v.isoformat(sep=" ") if isinstance(v, dt.datetime) else v.isoformat()
    if isinstance(v, dt.timedelta):
        s = int(v.total_seconds())
        return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"
    if isinstance(v, decimal.Decimal):
        return str(v)
    if isinstance(v, (bytes, bytearray)):
        return base64.b64encode(bytes(v)).decode("ascii")
    return v


def _q(n: str) -> str:
    return "`" + n.replace("`", "``") + "`"


class Sincronizador:
    def __init__(self, url=None, token=None, timeout=20, parar=None):
        cfg = config_sync()
        self.url = url or cfg["url"]
        self.token = token or cfg["token"]
        self.timeout = timeout
        # parar(): si devuelve True (se cerró el programa o la sesión) no se empieza otro lote; lo pendiente sigue
        # anotado y se envía la próxima vez.
        self.parar = parar or (lambda: False)
        self._tablas = None
        self._cookie = None

    # ---------- red ----------
    def _llamar(self, accion: str, **datos) -> dict:
        # La clave (token) y los hashes de contraseñas viajan en cada envío: sin https cualquiera en la red los vería.
        if not str(self.url).lower().startswith("https://") and not es_local(self.url):
            raise ErrorSync("Por seguridad la dirección de sincronización debe empezar por https:// "
                            "(http:// solo se acepta para un servidor de este mismo equipo). Corríjala en config.ini.")
        cuerpo = json.dumps({"accion": accion, **datos}, ensure_ascii=False, default=str).encode("utf-8")
        url = self.url
        # Algunos hostings gratuitos piden una cookie calculada (reto anti-bot); se resuelve sola y se reutiliza.
        for intento in range(3):
            cabeceras = {"Content-Type": "application/json", "X-Hinord-Token": self.token,
                         "User-Agent": "Mozilla/5.0 (compatible; HINORD-sync/1.0)"}
            if getattr(self, "_cookie", None):
                cabeceras["Cookie"] = "__test=" + self._cookie
            req = urllib.request.Request(url, data=cuerpo, method="POST", headers=cabeceras)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    texto = r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                try:
                    msg = json.loads(e.read().decode("utf-8")).get("error", "")
                except Exception:
                    msg = ""
                raise ErrorSync(f"El servidor respondió {e.code}. {msg}".strip()) from None
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                raise ErrorSync(f"Sin conexión con el servidor ({getattr(e, 'reason', e)})") from None
            if anti_bot.es_reto(texto):
                self._cookie = anti_bot.cookie_del_reto(texto)
                if "?" not in url:
                    url += "?i=1"
                continue
            break
        else:
            raise ErrorSync("El servidor sigue pidiendo la verificación anti-bot.")
        try:
            res = json.loads(texto)
        except ValueError:
            # Se muestra el comienzo de la respuesta: con la URL correcta, suele ser un aviso o error de PHP impreso
            # delante del JSON (p. ej. «Deprecated» en PHP 8.5 con display_errors activo en el servidor).
            inicio = " ".join(re.sub(r"<[^>]*>", "", texto).split())[:160]
            raise ErrorSync("El servidor no respondió con JSON (¿URL correcta? ¿PHP muestra avisos en la respuesta?)"
                            + (f". Respondió: «{inicio}»" if inicio else "")) from None
        if not res.get("ok"):
            raise ErrorSync(res.get("error", "Error desconocido del servidor"))
        return res

    # ---------- estructura local ----------
    def tablas(self, cur) -> dict:
        """{tabla: [columnas_pk en orden]} de las tablas base sincronizables (sin vistas ni sin llave primaria)."""
        cur.execute("""SELECT t.TABLE_NAME n FROM information_schema.TABLES t WHERE t.TABLE_SCHEMA=DATABASE()
                       AND t.TABLE_TYPE='BASE TABLE'""")
        nombres = [f["n"] for f in cur.fetchall() if f["n"] not in EXCLUIDAS]
        res = {}
        for n in nombres:
            cur.execute("""SELECT COLUMN_NAME c FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA=DATABASE()
                           AND TABLE_NAME=%s AND CONSTRAINT_NAME='PRIMARY' ORDER BY ORDINAL_POSITION""", (n,))
            pk = [f["c"] for f in cur.fetchall()]
            if pk:
                res[n] = pk
        return res

    def preparar_local(self, cur) -> dict:
        """Crea hinord_cambios y los triggers (se puede repetir sin problema)."""
        cur.execute("""CREATE TABLE IF NOT EXISTS hinord_cambios (
            id BIGINT AUTO_INCREMENT PRIMARY KEY, tabla VARCHAR(64) NOT NULL, pk TEXT NOT NULL,
            op CHAR(1) NOT NULL, ts TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS hinord_sync_estado (
            clave VARCHAR(40) PRIMARY KEY, valor VARCHAR(255) NOT NULL)""")
        tablas = self.tablas(cur)
        for t, pk in tablas.items():
            nuevo = ", ".join(f"NEW.{_q(c)}" for c in pk)
            viejo = ", ".join(f"OLD.{_q(c)}" for c in pk)
            def ins(ref, op, t=t):
                return f"INSERT INTO hinord_cambios(tabla,pk,op) VALUES({t!r}, JSON_ARRAY({ref}), '{op}')"
            cambio_pk = " OR ".join(f"NOT (NEW.{_q(c)} <=> OLD.{_q(c)})" for c in pk)
            cuerpos = {
                "i": ins(nuevo, "U"),
                "u": f"{ins(nuevo, 'U')}; IF {cambio_pk} THEN {ins(viejo, 'D')}; END IF",
                "d": ins(viejo, "D"),
            }
            for suf, ev in [("i", "INSERT"), ("u", "UPDATE"), ("d", "DELETE")]:
                nombre = f"hs_{t}_{suf}"[:64]
                cur.execute(f"DROP TRIGGER IF EXISTS {_q(nombre)}")
                cur.execute(f"CREATE TRIGGER {_q(nombre)} AFTER {ev} ON {_q(t)} FOR EACH ROW "
                            f"BEGIN IF @hinord_sync IS NULL THEN {cuerpos[suf]}; END IF; END")
        return tablas

    def _estado(self, cur, clave, defecto="0"):
        cur.execute("SELECT valor FROM hinord_sync_estado WHERE clave=%s", (clave,))
        f = cur.fetchone()
        return f["valor"] if f else defecto

    def _guardar_estado(self, cur, clave, valor):
        cur.execute("REPLACE INTO hinord_sync_estado(clave,valor) VALUES(%s,%s)", (clave, str(valor)))

    # ---------- primera vez ----------
    def inicializar(self, con) -> dict:
        with con.cursor() as cur:
            tablas = self.preparar_local(cur)
            ddl = {}
            for t in tablas:
                cur.execute(f"SHOW CREATE TABLE {_q(t)}")
                ddl[t] = sin_llaves_foraneas(list(cur.fetchone().values())[1])
            self._llamar("preparar", ddl=ddl)
            if self._estado(cur, "inicial", "no") != "si":
                # Marca todas las filas existentes como "por subir" (una sola vez).
                for t, pk in tablas.items():
                    cols = ", ".join(_q(c) for c in pk)
                    cur.execute(f"INSERT INTO hinord_cambios(tabla,pk,op) SELECT {t!r}, JSON_ARRAY({cols}), 'U' FROM {_q(t)}")
                self._guardar_estado(cur, "inicial", "si")
            self._guardar_estado(cur, "preparado", "si")
        return tablas

    # ---------- subir ----------
    def _fila(self, cur, tabla, pkcols, pkvals):
        cond = " AND ".join(f"{_q(c)}=%s" for c in pkcols)
        cur.execute(f"SELECT * FROM {_q(tabla)} WHERE {cond}", pkvals)
        f = cur.fetchone()
        return {k: _valor(v) for k, v in f.items()} if f else None

    def subir(self, con, tablas) -> int:
        """Envía a la web las anotaciones de hinord_cambios, de a LOTE, y después borra exactamente las que envió.

        Antes se guardaba un umbral («subido hasta el id N») y se borraba todo id <= N. Una anotación con un id menor
        cuya transacción terminaba tarde quedaba por debajo del umbral y nunca se subía. Ahora no hay umbral: lo que
        siga en la tabla se envía en la siguiente vuelta.
        """
        total = 0
        while not self.parar():
            with con.cursor() as cur:
                cur.execute("SELECT id,tabla,pk,op FROM hinord_cambios ORDER BY id LIMIT %s", (LOTE,))
                filas = cur.fetchall()
                if not filas:
                    return total
                final = {}
                for f in filas:  # el último cambio de cada fila es el que cuenta
                    if f["tabla"] in tablas:
                        final[(f["tabla"], f["pk"])] = f["op"]
                envio = []
                for (t, pk), op in final.items():
                    pkvals = json.loads(pk)
                    fila = self._fila(cur, t, tablas[t], pkvals) if op == "U" else None
                    envio.append({"t": t, "pk": pkvals, "op": "U" if fila else "D", "fila": fila})
            if envio:
                self._llamar("push", cambios=envio)
            ids = [f["id"] for f in filas]
            with con.cursor() as cur:
                cur.execute(f"DELETE FROM hinord_cambios WHERE id IN ({','.join(['%s'] * len(ids))})", ids)
            total += len(envio)
            if len(filas) < LOTE:
                return total
        return total

    # ---------- bajar ----------
    def bajar(self, con, tablas) -> int:
        """Trae de la web los cambios, de a LOTE, y aplica cada lote en UNA transacción junto con la marca «bajado hasta».

        Antes cada fila se guardaba por separado: si una fallaba (por ejemplo, un IDICA repetido), las anteriores del lote
        quedaban aplicadas y las siguientes no, y el error solo decía «Sincronización detenida». Ahora un fallo deshace el
        lote completo y lanza ErrorAplicar con la tabla y la fila que no se pudo guardar.
        """
        total = 0
        while not self.parar():
            with con.cursor() as cur:
                desde = int(self._estado(cur, "pull_hasta"))
            res = self._llamar("pull", desde=desde, limite=LOTE)
            cambios = res.get("cambios", [])
            con.begin()
            try:
                with con.cursor() as cur:
                    cur.execute("SET @hinord_sync=1")
                    cur.execute("SET FOREIGN_KEY_CHECKS=0")
                    try:
                        for c in cambios:
                            self._aplicar(cur, tablas, c)
                    finally:
                        cur.execute("SET FOREIGN_KEY_CHECKS=1")
                        cur.execute("SET @hinord_sync=NULL")
                    self._guardar_estado(cur, "pull_hasta", res.get("hasta", desde))
                con.commit()
            except BaseException:
                try:
                    con.rollback()
                except pymysql.MySQLError:
                    pass                      # conexión caída: MariaDB deshace la transacción sola
                raise
            total += len(cambios)
            if len(cambios) < LOTE:
                return total
        return total

    def _aplicar(self, cur, tablas, c) -> None:
        t = c["t"]
        if t not in tablas:
            return
        try:
            if c["op"] == "D" or not c.get("fila"):
                cond = " AND ".join(f"{_q(k)}=%s" for k in tablas[t])
                cur.execute(f"DELETE FROM {_q(t)} WHERE {cond}", c["pk"])
            else:
                self._upsert(cur, t, c["fila"], tablas[t])
        except (pymysql.MySQLError, KeyError) as e:
            motivo = f"la fila no trae la columna {e}" if isinstance(e, KeyError) else (e.args[-1] if e.args else e)
            raise ErrorAplicar(f"No se pudo aplicar un cambio de la web en la tabla «{t}» (fila {c.get('pk')}): {motivo}. "
                               "No se aplicó nada de ese lote; corrija ese dato y se reintentará solo.") from e

    @staticmethod
    def _upsert(cur, t, fila, pk):
        """Guarda una fila que llegó de la web: si ya existe esa llave primaria la actualiza; si no, la inserta.

        Antes era INSERT ... ON DUPLICATE KEY UPDATE, que también encuentra la fila por cualquier llave UNIQUE: un animal
        de la web con el mismo IDICA que OTRO animal de aquí sobrescribía a ese otro, le cambiaba el idregistro y dejaba
        huérfanos sus ordeños, vacunas y servicios (mientras se baja, las llaves foráneas están apagadas). Ahora ese choque
        da error de llave duplicada y bajar() no aplica el lote (ErrorAplicar dice qué fila revisar).
        """
        cur.execute("""SELECT COLUMN_NAME c FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s
                       AND EXTRA NOT LIKE '%%GENERATED%%' AND EXTRA NOT LIKE '%%PERSISTENT%%'
                       AND (GENERATION_EXPRESSION IS NULL OR GENERATION_EXPRESSION='')""", (t,))
        validas = {f["c"] for f in cur.fetchall()}
        fila = {k: v for k, v in fila.items() if k in validas}
        llave = [fila[c] for c in pk]
        cond = " AND ".join(f"{_q(c)}=%s" for c in pk)
        cur.execute(f"SELECT 1 FROM {_q(t)} WHERE {cond} FOR UPDATE", llave)
        if cur.fetchone():
            resto = [c for c in fila if c not in pk]
            if resto:
                cur.execute(f"UPDATE {_q(t)} SET {','.join(f'{_q(c)}=%s' for c in resto)} WHERE {cond}", [fila[c] for c in resto] + llave)
        else:
            cols = list(fila)
            cur.execute(f"INSERT INTO {_q(t)} ({','.join(_q(c) for c in cols)}) VALUES ({','.join(['%s'] * len(cols))})", [fila[c] for c in cols])

    # ---------- usuarios ----------
    def subir_usuarios(self, con) -> int:
        """Envía a la web los usuarios del escritorio (solo el hash de la contraseña) para que sean los mismos.

        Solo se envía cuando algo cambió. Si la web aún no tiene esta función, se ignora sin romper la sincronización.
        """
        migrar_a_hash(con)
        with con.cursor() as cur:
            cur.execute("SELECT user, password FROM usuario ORDER BY user")
            filas = [{"usuario": f["user"], "password_hash": f["password"]} for f in cur.fetchall()
                     if seguridad.es_hash(f["password"])]
            if not filas:
                return 0
            huella = hashlib.sha256(json.dumps(filas, sort_keys=True).encode()).hexdigest()
            if self._estado(cur, "usuarios_huella", "") == huella:
                return 0
        try:
            self._llamar("usuarios", usuarios=filas)
        except ErrorSync as e:
            log.warning("No se pudieron sincronizar los usuarios: %s", e)
            return 0
        with con.cursor() as cur:
            self._guardar_estado(cur, "usuarios_huella", huella)
        return len(filas)

    # ---------- ciclo ----------
    def ciclo(self) -> dict:
        """Un pase completo. Devuelve {'subidos': n, 'bajados': n}. Lanza ErrorSync si no hay conexión."""
        con = conectar()
        try:
            with con.cursor() as cur:
                listo = cur.execute("SHOW TABLES LIKE 'hinord_sync_estado'") and self._estado(cur, "preparado", "no") == "si"
            tablas = self.inicializar(con) if not listo else None
            if tablas is None:
                with con.cursor() as cur:
                    tablas = self.tablas(cur)
            subidos = self.subir(con, tablas)
            bajados = self.bajar(con, tablas)
            if not self.parar():
                self.subir_usuarios(con)
            return {"subidos": subidos, "bajados": bajados}
        finally:
            con.close()

    def reinstalar(self) -> None:
        """Vuelve a crear triggers/tablas (úsalo si agregaste tablas nuevas)."""
        con = conectar()
        try:
            self.inicializar(con)
        finally:
            con.close()
