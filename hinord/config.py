"""Lee la configuración de la base de datos (en Java estaba escrita dentro de conexion.java)."""
import configparser
import os
from pathlib import Path
from urllib.parse import urlsplit

RAIZ = Path(__file__).resolve().parent.parent
DEFECTO = {"host": "127.0.0.1", "port": "3306", "database": "ganadb", "user": "hinord_user", "password": ""}
VERDADERO = ("si", "sí", "1", "true", "yes", "on")


def es_local(url: str) -> bool:
    """True si la URL apunta a este mismo equipo (localhost, 127.0.0.1 o ::1)."""
    host = (urlsplit(str(url or "").strip()).hostname or "").lower()
    return host in ("localhost", "127.0.0.1", "::1") or host.endswith(".localhost")


def cargar_config() -> dict:
    """config.ini (o la ruta en HINORD_CONFIG); las variables HINORD_DB_HOST, _PORT, _NAME, _USER y _PASSWORD tienen prioridad."""
    cfg = dict(DEFECTO)
    ruta = Path(os.environ.get("HINORD_CONFIG", RAIZ / "config.ini"))
    if ruta.is_file():
        lector = configparser.ConfigParser()
        lector.read(ruta, encoding="utf-8")
        if lector.has_section("base_datos"):
            cfg.update(lector["base_datos"])
    for clave, var in [("host", "HOST"), ("port", "PORT"), ("database", "NAME"), ("user", "USER"), ("password", "PASSWORD")]:
        valor = os.environ.get(f"HINORD_DB_{var}")
        if valor is not None:
            cfg[clave] = valor
    return cfg


def config_sync() -> dict:
    """Lee [sincronizacion] de config.ini; HINORD_SYNC_URL / HINORD_SYNC_TOKEN tienen prioridad.

    La sincronización queda apagada, diga lo que diga config.ini, si HINORD_SYNC_DESACTIVADA=1 (las pruebas la fijan)
    o si la base es de pruebas (*_test) y la URL no es de este equipo: datos de prueba nunca deben llegar a la web real.
    """
    cfg = {"activo": "no", "url": "", "token": "", "intervalo": "10"}
    ruta = Path(os.environ.get("HINORD_CONFIG", RAIZ / "config.ini"))
    if ruta.is_file():
        lector = configparser.ConfigParser()
        lector.read(ruta, encoding="utf-8")
        if lector.has_section("sincronizacion"):
            cfg.update(lector["sincronizacion"])
    for clave, var in [("url", "HINORD_SYNC_URL"), ("token", "HINORD_SYNC_TOKEN")]:
        if os.environ.get(var):
            cfg[clave] = os.environ[var]
    cfg["activo"] = str(cfg["activo"]).strip().lower() in VERDADERO
    cfg["intervalo"] = max(3, int(cfg["intervalo"] or 10))
    if str(os.environ.get("HINORD_SYNC_DESACTIVADA", "")).strip().lower() in VERDADERO:
        cfg["activo"] = False
    elif str(cargar_config()["database"]).endswith("_test") and not es_local(cfg["url"]):
        cfg["activo"] = False
    return cfg


def sync_activo() -> bool:
    c = config_sync()
    return bool(c["activo"] and c["url"] and c["token"])


def url_web() -> str:
    """Dirección de la página web: [web] url de config.ini, o HINORD_WEB_URL; si no existe, se deduce de la URL de
    sincronización (quitando /api/sync.php); por último, la web local de Docker."""
    ruta = Path(os.environ.get("HINORD_CONFIG", RAIZ / "config.ini"))
    url = os.environ.get("HINORD_WEB_URL", "").strip()
    if not url and ruta.is_file():
        lector = configparser.ConfigParser()
        lector.read(ruta, encoding="utf-8")
        if lector.has_section("web"):
            url = lector["web"].get("url", "").strip()
    if not url:
        url = config_sync()["url"].strip()
        for cola in ("/api/sync.php", "api/sync.php"):
            if url.endswith(cola):
                url = url[: -len(cola)]
        url = url.rstrip("/")
    if not url or "TU-DOMINIO" in url:
        url = "http://localhost:8080"
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url
