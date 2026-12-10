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
@page { size: A4; margin: 18mm 16mm 18mm 16mm;
        @bottom-right { content: "SmartConnect · Informe técnico · " counter(page) " / " counter(pages);
                        font-family: "DejaVu Sans", sans-serif; font-size: 8pt; color: #6b7280; } }
body { font-family: "DejaVu Sans", Arial, sans-serif; font-size: 9.6pt; line-height: 1.45; color: #111827; }
h1 { font-size: 22pt; color: #1e3a8a; margin: 0 0 14pt; }
h2 { font-size: 14pt; color: #1e3a8a; border-bottom: 1.5pt solid #1e40af; padding-bottom: 3pt; margin-top: 18pt;
     break-after: avoid; }
h3 { font-size: 11.5pt; color: #1e3a8a; margin-top: 14pt; break-after: avoid; }
table { border-collapse: collapse; width: 100%; margin: 6pt 0 10pt; font-size: 8.4pt; }
th, td { border: 0.6pt solid #cbd5e1; padding: 3pt 5pt; vertical-align: top; text-align: left; }
th { background: #1e40af; color: #fff; }
tr:nth-child(even) td { background: #f1f5f9; }
code { font-family: "DejaVu Sans Mono", monospace; font-size: 8.2pt; background: #f1f5f9; padding: 0 2pt; }
pre { background: #f8fafc; border: 0.6pt solid #cbd5e1; padding: 5pt 7pt; white-space: pre-wrap;
      word-break: break-all; font-size: 7.6pt; line-height: 1.35; }
pre code { background: none; padding: 0; font-size: 7.6pt; }
img { max-width: 100%; display: block; margin: 8pt auto; }
blockquote { border-left: 3pt solid #b45309; background: #fffbeb; margin: 8pt 0; padding: 4pt 10pt; }
.portada { border: 1pt solid #cbd5e1; border-radius: 6pt; padding: 10pt 16pt; margin-bottom: 14pt; background: #f8fafc; }
.portada p { margin: 4pt 0; }
.salto { break-before: page; }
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

    import markdown
    from weasyprint import HTML
    cuerpo = markdown.markdown(texto, extensions=["tables", "fenced_code", "md_in_html"])
    cuerpo = re.sub(r"\[PENDIENTE:?([^\]]*)\]", lambda m: f'<span class="pendiente">[PENDIENTE{":" if m.group(1) else ""}{m.group(1)}]</span>', cuerpo)
    html = f'<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><style>{CSS}</style></head><body>{cuerpo}</body></html>'
    destino = CARPETA / "informe_smartconnect.pdf"
    HTML(string=html, base_url=str(CARPETA)).write_pdf(destino)
    pendientes = len(re.findall(r"\[PENDIENTE", texto))
    print(f"PDF: {destino} (evidencias {etiqueta}; {pendientes} marcas [PENDIENTE])")


if __name__ == "__main__":
    main()
