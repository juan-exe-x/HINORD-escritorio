"""Paquete de pruebas.

Al importarse apaga la sincronización con la página web: ninguna prueba debe enviar datos a la web real, aunque
config.ini la tenga activa (varias pruebas abren la ventana principal, que arranca la sincronización).
"""
import os

os.environ["HINORD_SYNC_DESACTIVADA"] = "1"
