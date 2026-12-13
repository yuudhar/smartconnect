"""Genera docs/informe/informe_smartconnect.pdf desde informe_smartconnect.md y las evidencias capturadas.

    pip install markdown weasyprint          (solo para generar el PDF; no son dependencias de la API)
    python docs/informe/generar_informe.py              (usa evidencias_aws.md si existe; si no, evidencias_local.md)
    python docs/informe/generar_informe.py --evidencias local

Las citas [[ev:clave]] del informe se reemplazan por el número de la evidencia (evidencias_<etiqueta>.json),
así los números siempre coinciden con el anexo.
"""
import argparse
import json
import re
from pathlib import Path

CARPETA = Path(__file__).resolve().parent

CSS = """
/* Formato de la plantilla INACAP (Carta vertical), igual que nuestros otros informes: banner arriba,
   barra gris/roja abajo, títulos en rojo, tablas y figuras numeradas, índice con número de página. */
@page { size: letter; margin: 46mm 18mm 20mm 18mm;
        @bottom-right { content: "SmartConnect · Informe técnico · " counter(page);
                        font-family: "Noto Sans", "DejaVu Sans", sans-serif; font-size: 7.5pt; color: #404040;
                        margin-bottom: 6mm; } }
body { font-family: "Noto Sans", "DejaVu Sans", Tahoma, sans-serif; font-size: 9.6pt; line-height: 1.5; color: #1a1a1a;
       text-align: justify; hyphens: manual; }
h1 { font-size: 16pt; font-weight: normal; color: #EE0000; text-align: center; margin: 0 0 8pt; break-before: page;
     break-after: avoid; }
h2 { font-size: 13pt; font-weight: normal; color: #EE0000; text-align: left; margin: 14pt 0 5pt; break-after: avoid; }
h3 { font-size: 11pt; font-weight: normal; color: #EE0000; text-align: left; margin: 12pt 0 4pt; break-after: avoid; }
h4 { font-size: 10pt; color: #1a1a1a; break-after: avoid; }
p { margin: 0 0 6pt; }
ul, ol { margin: 2pt 0 8pt; padding-left: 14pt; }
ul { list-style-type: "-  "; }
li { margin-bottom: 2pt; }
li::marker { color: #EE0000; }
.leyenda { font-weight: bold; font-size: 8.8pt; text-align: left; margin: 8pt 0 2pt 4pt; break-after: avoid; }
table { border-collapse: collapse; width: 100%; margin: 0 0 10pt; font-size: 8.2pt; line-height: 1.35; text-align: left; }
th, td { border: 0.5pt solid #000; padding: 2.5pt 4pt; vertical-align: top; text-align: left; }
th { background: #d9d9d9; color: #000; font-weight: bold; }
tr { break-inside: avoid; }
code { font-family: "DejaVu Sans Mono", monospace; font-size: 8pt; background: #f3f3f3; padding: 0 2pt; }
pre { background: #fafafa; border: 0.5pt solid #bfbfbf; border-left: 2pt solid #EE0000; padding: 5pt 7pt; text-align: left;
      white-space: pre-wrap; word-break: break-all; font-size: 7.6pt; line-height: 1.35; }
pre code { background: none; padding: 0; font-size: 7.6pt; }
img { max-width: 100%; display: block; margin: 4pt auto 10pt; }
blockquote { border-left: 3pt solid #EE0000; background: #fff5f5; margin: 8pt 0; padding: 4pt 10pt; }
/* portada */
.portada { padding-top: 16mm; text-align: left; }
.portada .regla { border: 0; border-top: 1pt solid #EE0000; margin: 0; }
.portada .titulo { color: #EE0000; font-weight: bold; font-size: 17pt; text-align: center; margin: 14pt 0 16pt; }
.portada .subtitulo { color: #EE0000; font-size: 14pt; text-align: center; margin: 0 0 26pt; }
.portada .datos { margin-top: 30mm; font-size: 9.6pt; line-height: 1.6; }
.portada .datos p { margin: 0; }
/* índice */
.indice { list-style: none; padding: 0; margin: 6pt 0 0; text-align: left; }
.indice li { margin: 0 0 5pt; }
.indice li.n2 { padding-left: 14pt; }
.indice li::marker { content: none; }
.indice a { color: #1a1a1a; text-decoration: none; }
.indice a::after { content: leader(".") target-counter(attr(href), page); }
.titulo-indice { font-size: 14pt; color: #EE0000; text-align: center; margin: 10pt 0 6pt; }
.salto { break-before: page; }
/* banner y barra de la plantilla: elementos fijos, se repiten en cada página dentro del margen */
.enc { position: fixed; top: -46mm; left: -18mm; width: 215.9mm; max-width: none; margin: 0; }
.pie { position: fixed; bottom: -14mm; left: -18mm; width: 215.9mm; max-width: none; height: 2mm; margin: 0; }
.pendiente { background: #fef3c7; color: #92400e; font-weight: bold; }
"""


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--evidencias", choices=["aws", "local"], help="qué evidencias incluir")
    o = a.parse_args()
    etiqueta = o.evidencias or ("aws" if (CARPETA / "evidencias_aws.md").exists() else "local")
    evidencias = (CARPETA / f"evidencias_{etiqueta}.md").read_text(encoding="utf-8")
    numeros = json.loads((CARPETA / f"evidencias_{etiqueta}.json").read_text(encoding="utf-8"))

    texto = (CARPETA / "informe_smartconnect.md").read_text(encoding="utf-8")
    titulo_anexo = "Evidencias desde AWS" if etiqueta == "aws" else "Evidencias locales (se reemplazan por las de AWS)"
    texto = texto.replace("<!-- EVIDENCIAS -->", f"*{titulo_anexo}.*\n\n" + evidencias)

    def cita(m):
        if m.group(1) not in numeros:
            raise SystemExit(f"Cita desconocida: {m.group(0)}")
        return str(numeros[m.group(1)])
    texto = re.sub(r"\[\[ev:(\w+)\]\]", cita, texto)

    # "Tabla: texto" y "Figura: texto" (en una línea sola) → leyenda numerada "Tabla N. texto"
    contadores = {"Tabla": 0, "Figura": 0}

    def leyenda(m):
        contadores[m.group(1)] += 1
        return f'<p class="leyenda">{m.group(1)} {contadores[m.group(1)]}. {m.group(2).strip()}</p>'
    texto = re.sub(r"^(Tabla|Figura): (.+)$", leyenda, texto, flags=re.M)

    import markdown
    from markdown.extensions.toc import slugify_unicode
    from weasyprint import HTML
    cuerpo = markdown.markdown(texto, extensions=["tables", "fenced_code", "md_in_html", "toc"],
                               extension_configs={"toc": {"slugify": slugify_unicode}})
    # Índice: los títulos de sección (h1) y subsección (h2), con su página calculada al armar el PDF
    entradas = re.findall(r'<h([12]) id="([^"]+)">(.*?)</h\1>', cuerpo)
    indice = "".join(f'<li class="n{n}"><a href="#{i}">{re.sub("<[^>]+>", "", t)}</a></li>' for n, i, t in entradas)
    cuerpo = cuerpo.replace("<p>[[INDICE]]</p>", f'<p class="titulo-indice">Índice</p><ul class="indice">{indice}</ul>')
    cuerpo = re.sub(r"\[PENDIENTE:?([^\]]*)\]", lambda m: f'<span class="pendiente">[PENDIENTE{":" if m.group(1) else ""}{m.group(1)}]</span>', cuerpo)
    html = f'<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><style>{CSS}</style></head><body><img class="enc" src="plantilla/encabezado_inacap.jpg" alt=""><img class="pie" src="plantilla/pie_inacap.jpg" alt="">{cuerpo}</body></html>'
    destino = CARPETA / "informe_smartconnect.pdf"
    HTML(string=html, base_url=str(CARPETA)).write_pdf(destino)
    pendientes = len(re.findall(r"\[PENDIENTE", texto))
    print(f"PDF: {destino} (evidencias {etiqueta}; {pendientes} marcas [PENDIENTE])")


if __name__ == "__main__":
    main()
