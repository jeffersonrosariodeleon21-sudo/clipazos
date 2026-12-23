"""Socio - maqueta visual (imagen SVG) de la web de ejemplo de un negocio.

Dibuja una ventana de navegador con el nombre, la frase, los servicios y los colores del negocio.
Sin librerías extra, gratis. Nunca se envía sola: el link va en clientes/lista.json / HOY.md para que Jeff decida.
"""
import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import demo  # noqa: E402


def svg(c):
    color, fondo, frase, servicios = demo.PALETAS.get(c["tipo"], demo.POR_DEFECTO)
    e = html.escape
    nombre = c["nombre"][:38]
    tam = 44 if len(nombre) <= 22 else 32
    lugar = ", ".join(x for x in (c.get("pueblo"), "New Jersey") if x)
    tarjetas = ""
    for i, s in enumerate(servicios[:3]):
        x = 60 + i * 235
        tarjetas += (f'<rect x="{x}" y="400" width="215" height="110" rx="14" fill="#fff" stroke="#0001"/>'
                     f'<text x="{x + 107}" y="448" text-anchor="middle" font-size="22" font-weight="700" fill="{color}">{e(s)}</text>'
                     f'<rect x="{x + 40}" y="470" width="135" height="8" rx="4" fill="#ddd"/>'
                     f'<rect x="{x + 60}" y="488" width="95" height="8" rx="4" fill="#e8e8e8"/>')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="800" height="600" viewBox="0 0 800 600" font-family="Arial,Helvetica,sans-serif">
<rect width="800" height="600" fill="#e9ecef"/>
<rect x="20" y="20" width="760" height="560" rx="14" fill="{fondo}" stroke="#adb5bd"/>
<path d="M20 34a14 14 0 0 1 14-14h732a14 14 0 0 1 14 14v26H20z" fill="#dee2e6"/>
<circle cx="44" cy="40" r="6" fill="#ff5f56"/><circle cx="64" cy="40" r="6" fill="#ffbd2e"/><circle cx="84" cy="40" r="6" fill="#27c93f"/>
<rect x="110" y="30" width="520" height="20" rx="10" fill="#fff"/>
<text x="124" y="45" font-size="12" fill="#666">tunegocio.com</text>
<rect x="20" y="60" width="760" height="250" fill="{color}"/>
<text x="400" y="170" text-anchor="middle" font-size="{tam}" font-weight="700" fill="#fff">{e(nombre)}</text>
<text x="400" y="210" text-anchor="middle" font-size="20" fill="#fff" fill-opacity=".9">{e(frase)}</text>
<rect x="320" y="235" width="160" height="42" rx="21" fill="#fff"/>
<text x="400" y="262" text-anchor="middle" font-size="16" font-weight="700" fill="{color}">Contáctanos</text>
<text x="60" y="360" font-size="24" font-weight="700" fill="{color}">Lo que hacemos</text>
{tarjetas}
<text x="400" y="552" text-anchor="middle" font-size="14" fill="#555">{e(c['tipo_es'])} en {e(lugar)}</text>
<rect x="20" y="560" width="760" height="20" fill="#222"/>
<text x="400" y="574" text-anchor="middle" font-size="11" fill="#fff">Maqueta de ejemplo gratis · JR Web Studio · sin compromiso</text>
</svg>
"""


def crear(c, carpeta):
    """Guarda la maqueta y devuelve el nombre del archivo."""
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre = demo.slug(c) + "-maqueta.svg"
    (carpeta / nombre).write_text(svg(c), encoding="utf-8")
    return nombre
