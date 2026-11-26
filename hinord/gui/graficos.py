"""Gráficos dibujados con QPainter (sin librerías extra): barras agrupadas, línea con área, dona y barras horizontales."""
import re
from math import floor, log10
from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, QTimer, QVariantAnimation, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QLabel, QVBoxLayout, QWidget

PALETA = ['#08852f', '#d4af37', '#2f6f9f', '#b4532a', '#6a4c93', '#3a9d9d', '#8c8c3a', '#c2577e']
TEXTO, SUAVE, REJILLA = QColor('#263d2d'), QColor('#6b7f71'), QColor('#e3ece5')


def compacto(v, moneda=False):
    v = float(v or 0)
    signo = '-' if v < 0 else ''
    a = abs(v)
    if a >= 1_000_000:
        t = f'{a / 1_000_000:.1f}'.rstrip('0').rstrip('.') + ' M'
    elif a >= 1_000:
        t = f'{a / 1_000:.1f}'.rstrip('0').rstrip('.') + ' mil'
    else:
        t = f'{a:.0f}' if a == int(a) else f'{a:.1f}'
    return f"{signo}{'$ ' if moneda else ''}{t}"


def escala(maximo, marcas=4):
    """Máximo 'redondo' dividido en `marcas` tramos iguales con paso limpio (1, 2, 2.5, 3, 4, 5 x 10^k)."""
    if maximo <= 0:
        return 1.0, 1.0 / marcas
    crudo = maximo / marcas
    mag = 10 ** floor(log10(crudo))
    for m in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 10):
        if m * mag >= crudo:
            return m * mag * marcas, m * mag
    return maximo, crudo


class Grafico(QWidget):
    def __init__(self, vacio='Sin datos en el periodo seleccionado'):
        super().__init__()
        self.vacio = vacio
        self.setMinimumHeight(190)
        self.setAttribute(Qt.WA_OpaquePaintEvent, False)
        self.prog = 1.0           # 0 -> 1 mientras el gráfico "crece" al cargar datos
        self._anim = None

    def animar(self):
        """Dibuja el gráfico creciendo (0 -> 1) en ~0,8 s."""
        if self._anim is not None:
            self._anim.stop()
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(850)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._paso)
        self.prog = 0.0
        self._anim.start()

    def _paso(self, v):
        self.prog = float(v)
        self.update()

    def hay_datos(self):
        return False

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.hay_datos():
            p.setPen(SUAVE)
            p.setFont(QFont(self.font().family(), 11))
            p.drawText(self.rect(), Qt.AlignCenter, self.vacio)
            return
        self.dibujar(p, self.rect())

    def texto(self, p, x, y, t, color=SUAVE, tam=9, alinear=Qt.AlignLeft | Qt.AlignVCenter, ancho=140, alto=16, negrita=False):
        f = QFont(self.font().family(), tam)
        f.setBold(negrita)
        p.setFont(f)
        p.setPen(color)
        caja = QRectF(x - (ancho if alinear & Qt.AlignRight else ancho / 2 if alinear & Qt.AlignHCenter else 0), y - alto / 2, ancho, alto)
        p.drawText(caja, int(alinear), t)

    def leyenda(self, p, x, y, nombres):
        for i, n in enumerate(nombres):
            p.setBrush(QColor(PALETA[i % len(PALETA)])); p.setPen(Qt.NoPen)
            p.drawRoundedRect(QRectF(x, y - 5, 10, 10), 2, 2)
            self.texto(p, x + 15, y, n, TEXTO, 9, ancho=110)
            x += 25 + 7 * len(n)


class BarrasAgrupadas(Grafico):
    def __init__(self, moneda=True):
        super().__init__()
        self.moneda, self.etiquetas, self.series = moneda, [], []

    def datos(self, etiquetas, series):
        self.etiquetas, self.series = list(etiquetas), list(series)
        self.animar()

    def hay_datos(self):
        return bool(self.etiquetas) and any(any(v for v in s[1]) for s in self.series)

    def dibujar(self, p, r):
        izq, der, arr, aba = 62, 14, 34, 30
        area = QRectF(izq, arr, r.width() - izq - der, r.height() - arr - aba)
        tope, paso = escala(max(max(s[1]) for s in self.series))
        for k in range(5):
            y = area.bottom() - area.height() * k / 4
            p.setPen(QPen(REJILLA, 1)); p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            self.texto(p, area.left() - 6, y, compacto(tope * k / 4, self.moneda), SUAVE, 8, Qt.AlignRight | Qt.AlignVCenter, 56)
        n, m = len(self.etiquetas), len(self.series)
        grupo = area.width() / n
        ancho = min(34, grupo * 0.7 / m)
        for i, et in enumerate(self.etiquetas):
            x0 = area.left() + grupo * i + (grupo - ancho * m) / 2
            for j, (_, vals) in enumerate(self.series):
                h = area.height() * float(vals[i]) / tope * self.prog
                p.setPen(Qt.NoPen); p.setBrush(QColor(PALETA[j % len(PALETA)]))
                p.drawRoundedRect(QRectF(x0 + ancho * j, area.bottom() - h, ancho - 3, max(h, 0)), 3, 3)
            self.texto(p, area.left() + grupo * (i + .5), area.bottom() + 15, et, SUAVE, 9, Qt.AlignHCenter | Qt.AlignVCenter, grupo)
        self.leyenda(p, izq, 14, [s[0] for s in self.series])


class Linea(Grafico):
    def __init__(self, unidad='L'):
        super().__init__()
        self.unidad, self.etiquetas, self.valores = unidad, [], []

    def datos(self, etiquetas, valores):
        self.etiquetas, self.valores = list(etiquetas), [float(v) for v in valores]
        self.animar()

    def hay_datos(self):
        return any(self.valores)

    def dibujar(self, p, r):
        izq, der, arr, aba = 48, 16, 20, 30
        area = QRectF(izq, arr, r.width() - izq - der, r.height() - arr - aba)
        tope, _ = escala(max(self.valores))
        for k in range(5):
            y = area.bottom() - area.height() * k / 4
            p.setPen(QPen(REJILLA, 1)); p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            self.texto(p, area.left() - 6, y, compacto(tope * k / 4), SUAVE, 8, Qt.AlignRight | Qt.AlignVCenter, 40)
        n = len(self.valores)
        pts = [QPointF(area.left() + (area.width() * (i / (n - 1) if n > 1 else .5)), area.bottom() - area.height() * v / tope) for i, v in enumerate(self.valores)]
        p.setClipRect(QRectF(0, 0, area.left() + (r.width() - area.left()) * self.prog + 1, r.height()))
        ruta = QPainterPath(pts[0])
        for q in pts[1:]:
            ruta.lineTo(q)
        relleno = QPainterPath(ruta)
        relleno.lineTo(QPointF(pts[-1].x(), area.bottom())); relleno.lineTo(QPointF(pts[0].x(), area.bottom())); relleno.closeSubpath()
        c = QColor(PALETA[0]); c.setAlpha(45)
        p.fillPath(relleno, c)
        p.setPen(QPen(QColor(PALETA[0]), 2.4)); p.setBrush(Qt.NoBrush); p.drawPath(ruta)
        p.setBrush(QColor('white'))
        for q in pts:
            p.drawEllipse(q, 3.4, 3.4)
        paso = max(1, n // 8)
        for i in range(0, n, paso):
            self.texto(p, pts[i].x(), area.bottom() + 15, self.etiquetas[i], SUAVE, 8, Qt.AlignHCenter | Qt.AlignVCenter, 70)
        mx = max(range(n), key=lambda i: self.valores[i])
        self.texto(p, pts[mx].x(), pts[mx].y() - 11, f'{self.valores[mx]:g} {self.unidad}', QColor(PALETA[0]), 9, Qt.AlignHCenter | Qt.AlignVCenter, 90, negrita=True)


class Dona(Grafico):
    def __init__(self, titulo_centro='Total', moneda=False):
        super().__init__()
        self.items, self.titulo_centro, self.moneda = [], titulo_centro, moneda

    def datos(self, items):
        self.items = [(str(a), float(b)) for a, b in items if float(b) > 0]
        self.animar()

    def hay_datos(self):
        return bool(self.items)

    def dibujar(self, p, r):
        total = sum(v for _, v in self.items)
        lado = min(r.height() - 28, r.width() * 0.5)
        caja = QRectF(14, (r.height() - lado) / 2, lado, lado)
        angulo = 90 * 16
        for i, (_, v) in enumerate(self.items):
            tramo = -int(v / total * 360 * 16 * self.prog)
            p.setPen(QPen(QColor('white'), 2)); p.setBrush(QColor(PALETA[i % len(PALETA)]))
            p.drawPie(caja, angulo, tramo)
            angulo += tramo
        hueco = lado * 0.58
        c = caja.center()
        p.setPen(Qt.NoPen); p.setBrush(QColor('white')); p.drawEllipse(c, hueco / 2, hueco / 2)
        self.texto(p, c.x(), c.y() - 8, compacto(total, self.moneda), TEXTO, 15, Qt.AlignHCenter | Qt.AlignVCenter, hueco, 24, True)
        self.texto(p, c.x(), c.y() + 12, self.titulo_centro, SUAVE, 9, Qt.AlignHCenter | Qt.AlignVCenter, hueco)
        x, y = caja.right() + 18, max(14, (r.height() - min(len(self.items), 8) * 22) / 2)
        for i, (n, v) in enumerate(self.items[:8]):
            p.setPen(Qt.NoPen); p.setBrush(QColor(PALETA[i % len(PALETA)])); p.drawRoundedRect(QRectF(x, y + 5, 10, 10), 2, 2)
            nombre = n if len(n) <= 18 else n[:17] + '…'
            self.texto(p, x + 16, y + 10, f'{nombre}', TEXTO, 9, ancho=r.width() - x - 70)
            self.texto(p, r.width() - 8, y + 10, f'{v / total * 100:.0f}%', SUAVE, 9, Qt.AlignRight | Qt.AlignVCenter, 50)
            y += 22


class BarrasHorizontales(Grafico):
    def __init__(self, unidad='L', moneda=False):
        super().__init__()
        self.items, self.unidad, self.moneda = [], unidad, moneda

    def datos(self, items):
        self.items = [(str(a), float(b)) for a, b in items][:7]
        self.animar()

    def hay_datos(self):
        return any(v for _, v in self.items)

    def dibujar(self, p, r):
        etiqueta, derecha = 110, 70
        tope = max(v for _, v in self.items)
        alto = min(26, (r.height() - 16) / len(self.items))
        y = 10
        for i, (n, v) in enumerate(self.items):
            self.texto(p, etiqueta - 8, y + alto / 2, n if len(n) <= 15 else n[:14] + '…', TEXTO, 9, Qt.AlignRight | Qt.AlignVCenter, etiqueta - 8)
            ancho = (r.width() - etiqueta - derecha) * v / tope * self.prog
            p.setPen(Qt.NoPen); p.setBrush(QColor(PALETA[i % len(PALETA)] if len(self.items) < 3 else PALETA[0]))
            p.drawRoundedRect(QRectF(etiqueta, y + 3, max(ancho, 2), alto - 8), 3, 3)
            self.texto(p, etiqueta + ancho + 6, y + alto / 2, f'{compacto(v, self.moneda)}{"" if self.moneda else " " + self.unidad}', SUAVE, 9, ancho=derecha + 20)
            y += alto + 3


class Tarjeta(QFrame):
    """Indicador: título pequeño, cifra grande y una línea de detalle."""
    def __init__(self, titulo, color='#08852f'):
        super().__init__()
        self.setObjectName('tarjetaDash')
        self.setStyleSheet(f"QFrame#tarjetaDash{{background:white;border:1px solid #d3e4d7;border-left:5px solid {color};border-radius:14px;}}"
                           'QLabel{background:transparent;border:none;}')
        self._anim_num = None; self._anim_ent = None
        self.setGraphicsEffect(self._sombra())
        lay = QVBoxLayout(self); lay.setContentsMargins(14, 10, 12, 10); lay.setSpacing(1)
        self.t = QLabel(titulo); self.t.setStyleSheet('color:#617768;font-size:12px;font-weight:600;')
        self.v = QLabel('—'); self.v.setStyleSheet(f'color:{color};font-size:24px;font-weight:700;')
        self.d = QLabel(''); self.d.setStyleSheet('color:#7e8d83;font-size:11px;')
        for w in (self.t, self.v, self.d):
            lay.addWidget(w)

    _NUM = re.compile(r'\d{1,3}(?:\.\d{3})+|\d+')

    def poner(self, valor, detalle=''):
        """Muestra la cifra contando desde 0 hasta el valor (si lleva decimales o es 0 la pone directa)."""
        self.d.setText(detalle)
        m = self._NUM.search(valor)
        if self._anim_num is not None:
            self._anim_num.stop()
        if not m or valor[m.end():m.end() + 2][:1] in '.,' and valor[m.end() + 1:m.end() + 2].isdigit():
            self.v.setText(valor)
            return
        meta = int(m.group().replace('.', ''))
        if meta == 0:
            self.v.setText(valor)
            return
        antes, despues = valor[:m.start()], valor[m.end():]
        self._anim_num = QVariantAnimation(self)
        self._anim_num.setDuration(900)
        self._anim_num.setStartValue(0)
        self._anim_num.setEndValue(meta)
        self._anim_num.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim_num.valueChanged.connect(lambda n: self.v.setText(f"{antes}{int(n):,}".replace(',', '.') + despues))
        self._anim_num.finished.connect(lambda: self.v.setText(valor))
        self._anim_num.start()

    def entrar(self, retraso_ms=0):
        """Aparece con un fundido, escalonado según `retraso_ms`; al terminar recupera su sombra."""
        ef = QGraphicsOpacityEffect(self)
        ef.setOpacity(0.0)
        self.setGraphicsEffect(ef)

        def arrancar():
            a = QPropertyAnimation(ef, b"opacity", self)
            a.setDuration(450)
            a.setStartValue(0.0)
            a.setEndValue(1.0)
            a.setEasingCurve(QEasingCurve.Type.OutCubic)
            a.finished.connect(lambda: self.setGraphicsEffect(self._sombra()))
            a.start()
            self._anim_ent = a
        QTimer.singleShot(retraso_ms, arrancar)

    def _sombra(self):
        sombra = QGraphicsDropShadowEffect(self)
        sombra.setBlurRadius(18); sombra.setOffset(0, 3); sombra.setColor(QColor(20, 70, 30, 40))
        return sombra
