"""Hilo que sincroniza en segundo plano mientras el programa está abierto."""
import time

from PySide6.QtCore import QThread, Signal

from ..config import config_sync
from .agente import ErrorAplicar, ErrorSync, Sincronizador

# Hilos que siguen terminando un envío después de cerrar la ventana o la sesión. Se guardan aquí para que nada los
# destruya mientras corren: destruir un QThread en marcha cierra el programa de golpe.
_cerrando = set()


class HiloSync(QThread):
    estado = Signal(str, bool)      # (texto para la barra de estado, ¿todo bien?)
    cambios_bajados = Signal(int)   # cuántos cambios llegaron desde la web
    ESPERA_MS = 5000                # al cerrar, cuánto se espera a que termine el envío en curso

    def __init__(self, parent=None):
        super().__init__(parent)
        self._salir = False
        self._ahora = True

    def sincronizar_ahora(self) -> None:
        self._ahora = True

    def detener(self) -> None:
        """Pide parar y espera un momento. Si un envío lento sigue en curso (la web tarda en responder), el hilo se
        separa de la ventana: así cerrar sesión no lo destruye en plena marcha. Termina solo, al acabar el lote que
        está enviando; lo que falte se envía la próxima vez."""
        self._salir = True
        if self.wait(self.ESPERA_MS):
            return
        self.setParent(None)
        _cerrando.add(self)
        self.finished.connect(self._liberar)
        if self.isFinished():       # terminó justo mientras se separaba
            self._liberar()

    def _liberar(self) -> None:
        _cerrando.discard(self)
        self.deleteLater()

    def run(self) -> None:
        cfg = config_sync()
        sync = Sincronizador(parar=lambda: self._salir)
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
                except ErrorAplicar as e:       # hay conexión, pero un dato de la web choca con uno local
                    self.estado.emit(f"⚠ {e}", False)
                except ErrorSync as e:
                    self.estado.emit(f"○ Sin conexión · los cambios se enviarán al volver ({e})", False)
                except Exception as e:  # base local caída, etc.: que nunca tumbe el programa
                    self.estado.emit(f"⚠ Sincronización detenida: {e}", False)
            self.msleep(500)
