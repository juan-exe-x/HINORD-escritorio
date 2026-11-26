"""Hilo que sincroniza en segundo plano mientras el programa está abierto."""
import time

from PySide6.QtCore import QThread, Signal

from ..config import config_sync
from .agente import ErrorSync, Sincronizador


class HiloSync(QThread):
    estado = Signal(str, bool)      # (texto para la barra de estado, ¿todo bien?)
    cambios_bajados = Signal(int)   # cuántos cambios llegaron desde la web

    def __init__(self, parent=None):
        super().__init__(parent)
        self._salir = False
        self._ahora = True

    def sincronizar_ahora(self) -> None:
        self._ahora = True

    def detener(self) -> None:
        self._salir = True
        self.wait(5000)

    def run(self) -> None:
        cfg = config_sync()
        sync = Sincronizador()
        ultimo = 0.0
        while not self._salir:
            if self._ahora or time.monotonic() - ultimo >= cfg["intervalo"]:
                self._ahora = False
                ultimo = time.monotonic()
                try:
                    r = sync.ciclo()
                    hora = time.strftime("%H:%M:%S")
                    self.estado.emit(f"● En línea · sincronizado {hora}", True)
                    if r["bajados"]:
                        self.cambios_bajados.emit(r["bajados"])
                except ErrorSync as e:
                    self.estado.emit(f"○ Sin conexión · los cambios se enviarán al volver ({e})", False)
                except Exception as e:  # base local caída, etc.: que nunca tumbe el programa
                    self.estado.emit(f"⚠ Sincronización detenida: {e}", False)
            self.msleep(500)
