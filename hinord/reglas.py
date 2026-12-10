"""Reglas de negocio puras (sin base de datos ni interfaz), extraídas de MDIregistronuevo.java
(calcularEdadYClasificacionAutomatica). Al estar separadas se pueden probar sin abrir ninguna ventana."""
from datetime import date, timedelta
from typing import Optional, Tuple


def _anios_y_meses(nacimiento: date, hoy: date) -> Tuple[int, int]:
    """Lo mismo que java.time.Period.between(...).getYears() y getMonths()."""
    anios = hoy.year - nacimiento.year
    meses = hoy.month - nacimiento.month
    if hoy.day < nacimiento.day:
        meses -= 1
    if meses < 0:
        anios -= 1
        meses += 12
    return anios, meses


def calcular_edad_y_clasificacion(fecnac: date, sexo: str, hoy: Optional[date] = None) -> Tuple[str, int, str]:
    """Devuelve (edad en texto, edad en años, clasificación). Lanza ValueError si la fecha es futura."""
    hoy = hoy or date.today()
    if fecnac > hoy:
        raise ValueError("La fecha de nacimiento no puede ser del futuro.")
    anios, meses = _anios_y_meses(fecnac, hoy)
    total_meses = anios * 12 + meses
    edad_texto = f"{meses} mes(es)" if anios == 0 else f"{anios} año(s)"
    sexo = (sexo or "").strip().upper()
    if sexo not in ("MACHO", "HEMBRA"):
        return edad_texto, anios, "Defina el sexo para clasificar"
    if total_meses <= 12:
        clasificacion = "Ternero/a"
    elif total_meses <= 24:
        clasificacion = "Novillo" if sexo == "MACHO" else "Vaquillona"
    else:
        clasificacion = "Toro" if sexo == "MACHO" else "Vaca"
    return edad_texto, anios, clasificacion


# ------------------------------------------------------------------ reproducción
DIAS_GESTACION = 283          # GestacionDAO.java: fecha de parto = fecha de servicio + 283 días
TIPOS_FECUNDACION = ("Monta Natural", "Inseminacion Artificial", "Transferencia de Embriones")
TIPOS_PARTO = ("eutocico", "distocico_asistido", "cesarea")
ESTADOS_GESTACION_ACTIVA = ("pendiente_confirmacion", "gestante_confirmada", "confirmada", "en_curso")
# Animales que ya no están en la finca: sus gestaciones abiertas no cuentan como activas ni generan alertas de parto.
ESTADOS_FUERA_DEL_HATO = ("Vendido", "Muerto")


class ReglaNegocioError(Exception):
    """Se intentó algo que las reglas del negocio no permiten (por ejemplo, usar un lote sin dosis)."""


def calcular_fecha_parto(fecha_servicio: date) -> date:
    return fecha_servicio + timedelta(days=DIAS_GESTACION)


def estado_por_confirmacion(tipo_confirmacion: str) -> str:
    """Si el resultado del examen es «No Gestante» la gestación se marca no_gestante; si no, gestante_confirmada."""
    return "no_gestante" if tipo_confirmacion == "No Gestante" else "gestante_confirmada"


def alerta_parto(dias_para_parto: int) -> str:
    """Misma clasificación de la vista v_gestaciones_activas (reconstruida): vencida, próxima (15 días o menos) o normal."""
    if dias_para_parto < 0:
        return "Vencida"
    return "Parto próximo" if dias_para_parto <= 15 else "Normal"


# ---- Sanidad (mdiPrevenciones.java) ----
INTERVALOS_VACUNA = {
    "Fiebre Aftosa": 180, "Brucelosis": 365, "IBR (Rinotraqueitis)": 365, "DVB (Diarrea Viral Bovina)": 365,
    "Leptospirosis": 180, "Carbón Bacteridiano": 365, "Rabia": 365, "Clostridiosis": 180,
    "Mastitis (secado)": 90, "Diarrea Neonatal": 90, "Otra": 0,
}
NOTAS_VACUNA = {
    "Fiebre Aftosa": "Obligatoria por ley. Revacunar cada 6 meses.",
    "Brucelosis": "Única dosis en hembras 3-8 meses. Anual en machos.",
    "IBR (Rinotraqueitis)": "Aplicar antes de época reproductiva.",
    "DVB (Diarrea Viral Bovina)": "Revacunar anualmente, especialmente gestantes.",
    "Leptospirosis": "Alta incidencia en épocas lluviosas.",
    "Carbón Bacteridiano": "Obligatoria en zonas endémicas.",
    "Rabia": "Obligatoria en zonas silvestres de riesgo.",
    "Clostridiosis": "Aplicar antes de temporada húmeda.",
    "Mastitis (secado)": "Aplicar al inicio del período seco.",
    "Diarrea Neonatal": "Aplicar a la madre 3 semanas antes del parto.",
}
VIAS_ADMINISTRACION = ["Subcutánea", "Intramuscular", "Intravenosa", "Oral", "Intranasal", "Tópica"]


def proxima_aplicacion(enfermedad: str, aplicacion: date, dias: Optional[int] = None) -> Optional[date]:
    """Fecha de la próxima dosis: los días indicados o el intervalo de la enfermedad. None si no hay intervalo."""
    dias = INTERVALOS_VACUNA.get(enfermedad, 0) if dias is None else dias
    if dias < 0:
        raise ValueError("Los días hasta la próxima vacunación no pueden ser negativos.")
    return aplicacion + timedelta(days=dias) if dias else None


def estado_vacunacion(proxima: Optional[date], hoy: Optional[date] = None, aviso: int = 15) -> str:
    """Vencida / Próxima (dentro de `aviso` días) / Al día."""
    hoy = hoy or date.today()
    if proxima is None:
        return "Sin programar"
    if proxima < hoy:
        return "Vencida"
    return "Próxima" if (proxima - hoy).days <= aviso else "Al día"


# ---- Venta de animales (mdiVentaAnimal.java) ----
TIPOS_VENTA = ["en_pie", "carne"]
DESTINOS_VENTA = ["levante", "lecheria", "pie_de_cria", "carne", "otro"]
TIPOS_COMPRADOR = ["persona", "empresa"]
MODALIDADES_CARNE = ["por_peso", "precio_fijo"]


def rendimiento_canal(peso_vivo, peso_canal):
    """(canal / vivo) * 100 con dos decimales; None si falta alguno de los pesos."""
    from decimal import Decimal, ROUND_HALF_UP
    vivo, canal = Decimal(str(peso_vivo or 0)), Decimal(str(peso_canal or 0))
    if vivo <= 0 or canal <= 0:
        return None
    if canal > vivo:
        raise ValueError("El peso en canal no puede superar el peso vivo.")
    return (canal / vivo * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def precio_por_peso(peso_vivo, peso_canal, precio_kg):
    """Venta de carne por peso: se cobra sobre el peso en canal si existe y, si no, sobre el peso vivo."""
    from decimal import Decimal, ROUND_HALF_UP
    base = Decimal(str(peso_canal or 0)) or Decimal(str(peso_vivo or 0))
    if base <= 0 or Decimal(str(precio_kg or 0)) <= 0:
        raise ValueError("Para vender por peso indique el peso y el precio por kg.")
    return (base * Decimal(str(precio_kg))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
