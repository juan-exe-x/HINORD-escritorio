"""Contraseñas con hash (PBKDF2-SHA256), en un formato que la página web (PHP) también sabe verificar.

Formato guardado:  pbkdf2_sha256$<vueltas>$<sal>$<hash en hexadecimal>
La sal se usa como texto (sus caracteres hexadecimales), igual que en includes/auth.php, para que los dos lados
den exactamente el mismo resultado. La contraseña nunca viaja ni se guarda en claro: la web recibe solo el hash.
"""
import hashlib
import hmac
import secrets

PREFIJO = "pbkdf2_sha256"
VUELTAS = 310_000


def _derivar(password: str, sal: str, vueltas: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), sal.encode("ascii"), vueltas).hex()


def es_hash(almacenado: str) -> bool:
    partes = str(almacenado or "").split("$")
    return len(partes) == 4 and partes[0] == PREFIJO and partes[1].isdigit() and bool(partes[2]) and bool(partes[3])


def hashear(password: str, vueltas: int = VUELTAS) -> str:
    sal = secrets.token_hex(16)
    return f"{PREFIJO}${vueltas}${sal}${_derivar(password, sal, vueltas)}"


INICIO_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def texto_para_hoja(valor):
    """Prepara un valor para un CSV que se abrirá en Excel.

    Un texto que empieza por = + - @ se interpretaría como fórmula (inyección de fórmulas: por ejemplo, un comprador
    llamado =HIPERVINCULO(...)). Se le antepone un apóstrofo para que Excel lo muestre como texto. Los números no se tocan.
    """
    if isinstance(valor, str) and valor.startswith(INICIO_FORMULA):
        return "'" + valor
    return valor


def verificar(password: str, almacenado: str) -> bool:
    """True si la contraseña coincide. Acepta también contraseñas antiguas guardadas en texto plano."""
    almacenado = str(almacenado or "")
    if es_hash(almacenado):
        _, vueltas, sal, esperado = almacenado.split("$")
        return hmac.compare_digest(_derivar(password, sal, int(vueltas)), esperado)
    return hmac.compare_digest(almacenado.encode(), password.encode())
