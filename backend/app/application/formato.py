"""Formato simple en comentarios: [b]negrita[/b], [i]cursiva[/i], [u]subrayado[/u] y [color=#RRGGBB]color[/color].

Es el mismo formato de los artículos. En la base se guarda como texto; la Mesa lo dibuja con elementos de React
(nunca HTML) y el correo lo convierte aquí, después de escapar el texto, así no hay riesgo de inyección.
"""
from __future__ import annotations

import html
import re

ETIQUETA = re.compile(r"\[(/?)(b|i|u|color)(?:=(#[0-9a-fA-F]{6}))?\]")


def sin_formato(texto: str | None) -> str:
    """Para la campana, los avisos y la IA: quita las marcas y deja el texto."""
    return ETIQUETA.sub("", texto or "")


def a_html(texto: str | None) -> str:
    """Texto escapado con las marcas convertidas a HTML y etiquetas siempre balanceadas."""
    salida: list[str] = []
    abiertas: list[str] = []
    ultimo = 0
    t = texto or ""
    for m in ETIQUETA.finditer(t):
        salida.append(html.escape(t[ultimo:m.start()]))
        ultimo = m.end()
        cierra, tag, color = m.group(1) == "/", m.group(2), m.group(3)
        if not cierra:
            if tag == "color" and not color:
                continue
            abiertas.append(tag)
            salida.append(f'<span style="color:{color}">' if tag == "color" else f"<{tag}>")
        elif tag in abiertas:
            # Cierra hasta la etiqueta pedida y vuelve a abrir las de adentro (formato mal anidado)
            reabrir: list[str] = []
            while abiertas:
                x = abiertas.pop()
                salida.append("</span>" if x == "color" else f"</{x}>")
                if x == tag:
                    break
                reabrir.append(x)
            for x in reversed(reabrir):
                if x != "color":   # el color reabierto se perdería; se deja sin color
                    abiertas.append(x)
                    salida.append(f"<{x}>")
    salida.append(html.escape(t[ultimo:]))
    salida.extend("</span>" if x == "color" else f"</{x}>" for x in reversed(abiertas))
    return "".join(salida)
