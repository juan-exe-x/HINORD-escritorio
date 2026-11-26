"""Sincroniza una vez desde la terminal (útil para probar):  python sincronizar.py [--reinstalar]"""
import sys

from hinord.config import sync_activo
from hinord.sync.agente import ErrorSync, Sincronizador

if not sync_activo():
    sys.exit("La sincronización no está activada. Completa [sincronizacion] en config.ini (activo, url, token).")
s = Sincronizador()
try:
    if "--reinstalar" in sys.argv:
        s.reinstalar()
        print("Triggers y tablas de sincronización reinstalados.")
    r = s.ciclo()
    print(f"Listo: {r['subidos']} cambios subidos, {r['bajados']} recibidos de la web.")
except ErrorSync as e:
    sys.exit(f"No se pudo sincronizar: {e}")
