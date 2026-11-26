"""Modelos de reproducción (Gestacion, LoteSemen, Parto, RegistroCria y los DTO del historial de Java)."""
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional


@dataclass
class LoteSemen:
    id_lote: int = 0
    codigo_lote: str = ""
    raza_toro: str = ""
    nombre_toro: str = ""
    proveedor: str = ""
    fecha_ingreso: Optional[date] = None
    dosis_disponibles: int = 0
    activo: bool = True

    def __str__(self) -> str:
        return f"{self.codigo_lote} · {self.raza_toro} · {self.proveedor} ({self.dosis_disponibles} dosis)"


@dataclass
class Gestacion:
    id_gestacion: int = 0
    id_vaca: int = 0
    tipo_fecundacion: str = ""
    id_toro: Optional[int] = None
    id_lote_semen: Optional[int] = None
    id_donante: Optional[int] = None
    fecha_servicio: Optional[date] = None
    fecha_parto_estimada: Optional[date] = None
    fecha_confirmacion: Optional[date] = None
    tipo_confirmacion: Optional[str] = None
    estado: str = "pendiente_confirmacion"
    observaciones: str = ""
    numero_servicio: int = 0
    # datos que vienen de las vistas, no de la tabla
    nombre_vaca: str = ""
    idica_vaca: int = 0
    origen_genetico: str = ""
    dias_para_parto: int = 0
    alerta: str = ""


@dataclass
class CriaNueva:
    """Los datos de una cría al registrar un parto: con ellos se crea el animal nuevo y su fila en la tabla cria."""
    nombre: str
    idica: int
    raza: str
    sexo: str                         # MACHO / HEMBRA
    peso: float
    condicion_nacimiento: str = ""
    id_padre_o_lote: str = ""
    observaciones: str = ""


@dataclass
class EstadoReproductivo:
    id_vaca: int = 0
    idica: str = ""
    nombre: str = ""
    estado_reproductivo: str = ""     # «Gestante» o «Vacía»
    ultimo_parto: Optional[datetime] = None


@dataclass
class FilaHistorial:
    id_vaca: int = 0
    idica_vaca: str = ""
    nombre_vaca: str = ""
    id_gestacion: int = 0
    numero_servicio: int = 0
    tipo_fecundacion: str = ""
    origen_genetico: str = ""
    fecha_servicio: Optional[date] = None
    fecha_parto_estimada: Optional[date] = None
    fecha_confirmacion: Optional[date] = None
    tipo_confirmacion: Optional[str] = None
    estado_gestacion: str = ""
    id_parto: Optional[int] = None
    fecha_hora_parto: Optional[datetime] = None
    tipo_parto: Optional[str] = None
    duracion_trabajo: Optional[str] = None
    estado_vaca_posparto: Optional[str] = None
    expulsion_placenta: Optional[str] = None
    asistencia_veterinaria: Optional[bool] = None
    id_cria: Optional[int] = None
    sexo_cria: Optional[str] = None
    peso_nacimiento: Optional[float] = None
    condicion_nacimiento: Optional[str] = None
    dias_intervalo_partos: Optional[int] = None
    total_partos: Optional[int] = None
