"""Crea el manual a partir de fuente/<idioma>.md: python docs/manual/generar.py

`[[clave]]` se sustituye por el texto que tiene ese botón en el programa, así que el manual no puede nombrarlo de otra manera.
Salen dos versiones: .md, para leerla en GitHub, y .html, la que abre el programa.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from pfm.i18n import LANGUAGES, texts  # noqa: E402

STYLE = """
body { font: 16px/1.6 "Segoe UI", "Microsoft YaHei UI", sans-serif; color: #1f2933; background: #f5f7fa; margin: 0; }
main { max-width: 860px; margin: 0 auto; padding: 32px 24px 80px; background: white; }
h1, h2, h3 { line-height: 1.25; } h2 { margin-top: 2.4em; border-top: 1px solid #dde3ea; padding-top: 1em; }
a { color: #17625a; } img { max-width: 100%; border: 1px solid #c3ccd6; border-radius: 6px; margin: 8px 0; }
table { border-collapse: collapse; width: 100%; } th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid #dde3ea; vertical-align: top; }
th { background: #eef2f6; } code { background: #eef2f6; padding: 1px 5px; border-radius: 4px; overflow-wrap: anywhere; }
nav { background: #eef2f6; border-radius: 8px; padding: 6px 22px; columns: 2; } nav ul { list-style: none; padding: 0; margin: 8px 0; }
@media (max-width: 600px) { nav { columns: 1; } } @media print { body { background: white; } h2 { break-after: avoid; } img { break-inside: avoid; } }
"""


def markdown_text(language: str) -> str:
    names = texts(language)
    source = (HERE / "fuente" / f"{language}.md").read_text("utf-8")
    return re.sub(r"\[\[([\w.]+)\]\]", lambda m: f"**{names[m[1]].rstrip('…')}**", source)


def page(language: str) -> str:
    import markdown
    converter = markdown.Markdown(extensions=["tables", "sane_lists", "toc"], extension_configs={"toc": {"toc_depth": "2-2"}})
    body = converter.convert(markdown_text(language))
    title = re.search("<h1.*?>(.*?)</h1>", body)[1]
    first = body.index("<h2")
    return (f'<!DOCTYPE html>\n<html lang="{language}">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width">\n'
            f"<title>{title}</title>\n<style>{STYLE}</style>\n</head>\n<body>\n<main>\n{body[:first]}<nav>{converter.toc}</nav>\n"
            f"{body[first:]}\n</main>\n</body>\n</html>\n")


def readable(language: str) -> str:
    """Entre versiones de GitHub se enlaza con .md."""
    return re.sub(r"\]\((es|en|zh)\.html\)", r"](\1.md)", markdown_text(language))


def main() -> None:
    for language in LANGUAGES:
        (HERE / f"{language}.html").write_text(page(language), "utf-8", newline="\n")
        (HERE / f"{language}.md").write_text(readable(language), "utf-8", newline="\n")


if __name__ == "__main__":
    main()
