"""Resuelve el reto anti-bot de algunos hostings gratuitos (InfinityFree / iFastNet).

El hosting responde a la primera petición con una página que calcula en JavaScript una cookie `__test`
(AES-128 en modo CBC sobre tres valores fijos del reto) y recarga. Aquí hacemos el mismo cálculo en Python puro
(sin librerías externas) para poder enviar la cookie desde la aplicación de escritorio.
"""
import re

_PATRON = re.compile(r'toNumbers\("([0-9a-fA-F]{32})"\)')


def _tablas():
    sbox = [0] * 256
    p = q = 1
    while True:                                   # inverso multiplicativo en GF(2^8) + transformación afín
        p = p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)
        q ^= q << 1; q ^= q << 2; q ^= q << 4; q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q ^ ((q << 1) | (q >> 7)) & 0xFF ^ ((q << 2) | (q >> 6)) & 0xFF ^ ((q << 3) | (q >> 5)) & 0xFF ^ ((q << 4) | (q >> 4)) & 0xFF
        sbox[p] = (x ^ 0x63) & 0xFF
        if p == 1:
            break
    sbox[0] = 0x63
    inv = [0] * 256
    for i, v in enumerate(sbox):
        inv[v] = i
    return sbox, inv


_SBOX, _INV = _tablas()


def _xtime(a):
    return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1


def _mul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xtime(a)
        b >>= 1
    return r


def _expandir(clave):
    w = [list(clave[i:i + 4]) for i in range(0, 16, 4)]
    rcon = 1
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0:
            t = t[1:] + t[:1]
            t = [_SBOX[b] for b in t]
            t[0] ^= rcon
            rcon = _xtime(rcon)
        w.append([w[i - 4][j] ^ t[j] for j in range(4)])
    return [sum(w[r * 4:r * 4 + 4], []) for r in range(11)]


def descifrar_bloque(bloque, clave):
    """AES-128: descifra un bloque de 16 bytes."""
    rk = _expandir(clave)
    s = [bloque[i] ^ rk[10][i] for i in range(16)]
    for ronda in range(9, -1, -1):
        # InvShiftRows (estado en orden de columnas: s[4*c + r])
        n = [0] * 16
        for c in range(4):
            for r in range(4):
                n[4 * ((c + r) % 4) + r] = s[4 * c + r]
        s = [_INV[b] for b in n]                  # InvSubBytes
        s = [s[i] ^ rk[ronda][i] for i in range(16)]
        if ronda:                                 # InvMixColumns
            m = []
            for c in range(4):
                a = s[4 * c:4 * c + 4]
                m += [_mul(a[0], 14) ^ _mul(a[1], 11) ^ _mul(a[2], 13) ^ _mul(a[3], 9),
                      _mul(a[0], 9) ^ _mul(a[1], 14) ^ _mul(a[2], 11) ^ _mul(a[3], 13),
                      _mul(a[0], 13) ^ _mul(a[1], 9) ^ _mul(a[2], 14) ^ _mul(a[3], 11),
                      _mul(a[0], 11) ^ _mul(a[1], 13) ^ _mul(a[2], 9) ^ _mul(a[3], 14)]
            s = m
    return bytes(s)


def es_reto(texto: str) -> bool:
    return "slowAES" in texto and "__test" in texto and len(_PATRON.findall(texto)) >= 3


def cookie_del_reto(texto: str) -> str:
    """Devuelve el valor de la cookie __test que calcularía el navegador."""
    a, b, c = (bytes.fromhex(h) for h in _PATRON.findall(texto)[:3])
    claro = descifrar_bloque(c, a)                # AES-CBC de un bloque: D(c) XOR iv
    return bytes(x ^ y for x, y in zip(claro, b)).hex()
