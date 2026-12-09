"""
Generador liviano de reportes PDF 1.4 en Python puro (sin dependencias externas)
con identidad visual AgroKODIT (Paleta oficial, soporte español WinAnsi/cp1252
y paginación automática).
"""

from django.http import HttpResponse
from django.utils import timezone


PAGE_W = 595.28   # A4 portrait width (pt)
PAGE_H = 841.89   # A4 portrait height (pt)
MARGIN_X = 40.0
CONTENT_W = PAGE_W - 2 * MARGIN_X

# Paleta AgroKODIT en RGB normalizado (0..1)
C_BOSQUE = (0.059, 0.247, 0.133)      # #0F3F22
C_VERDE = (0.090, 0.349, 0.184)       # #17592F
C_VERDE_SUAVE = (0.902, 0.949, 0.910) # #E6F2E8
C_FRUTA = (0.918, 0.345, 0.047)       # #EA580C
C_SUPERFICIE = (0.957, 0.965, 0.953)  # #F4F6F3
C_FILA_ALT = (0.978, 0.984, 0.976)    # #F9FBF9
C_BORDE = (0.788, 0.827, 0.796)       # #C9D3CB
C_TEXTO = (0.059, 0.122, 0.090)       # #0F1F17
C_TEXTO2 = (0.231, 0.298, 0.259)      # #3B4C42
C_BLANCO = (1.0, 1.0, 1.0)


def _pdf_escape(text):
    """Codifica texto a cp1252/WinAnsi escapando caracteres especiales PDF."""
    if text is None:
        text = ""
    s = str(text)
    raw = s.encode("cp1252", errors="replace")
    out = bytearray()
    for b in raw:
        if b in (ord("\\"), ord("("), ord(")")):
            out.append(ord("\\"))
        out.append(b)
    return out.decode("latin1")


def _truncate(text, max_chars):
    s = str(text or "")
    if len(s) <= max_chars:
        return s
    return s[: max(1, max_chars - 1)] + "."


class _PDFCanvas:
    def __init__(self, titulo, subtitulo):
        self.titulo = titulo
        self.subtitulo = subtitulo
        self.pages = []
        self.cmds = []
        self.y = PAGE_H
        self.generado = timezone.localtime().strftime("%d/%m/%Y %H:%M")
        self._new_page(first=True)

    def _rgb_fill(self, c):
        self.cmds.append(f"{c[0]:.3f} {c[1]:.3f} {c[2]:.3f} rg")

    def _rgb_stroke(self, c):
        self.cmds.append(f"{c[0]:.3f} {c[1]:.3f} {c[2]:.3f} RG")

    def _rect(self, x, y, w, h, fill=None, stroke=None, lw=0.6):
        if fill:
            self._rgb_fill(fill)
        if stroke:
            self._rgb_stroke(stroke)
            self.cmds.append(f"{lw:.2f} w")
        op = "B" if (fill and stroke) else ("f" if fill else "S")
        self.cmds.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re {op}")

    def _text(self, x, y, text, size=9, bold=False, color=C_TEXTO):
        font = "F2" if bold else "F1"
        self._rgb_fill(color)
        esc = _pdf_escape(text)
        self.cmds.append(f"BT /{font} {size:.1f} Tf 1 0 0 1 {x:.2f} {y:.2f} Tm ({esc}) Tj ET")

    def _new_page(self, first=False):
        if self.cmds:
            self.pages.append("\n".join(self.cmds))
        self.cmds = []
        if first:
            # Banner corporativo superior
            banner_h = 74
            self._rect(0, PAGE_H - banner_h, PAGE_W, banner_h, fill=C_BOSQUE)
            self._rect(0, PAGE_H - banner_h - 3, PAGE_W, 3, fill=C_FRUTA)
            self._text(MARGIN_X, PAGE_H - 28, "FUNDO AGROKODIT  |  REPORTE OFICIAL", size=8.5, bold=True, color=C_VERDE_SUAVE)
            self._text(MARGIN_X, PAGE_H - 48, self.titulo, size=16, bold=True, color=C_BLANCO)
            self._text(MARGIN_X, PAGE_H - 64, f"{self.subtitulo}   |   Emitido: {self.generado}", size=8.5, bold=False, color=C_VERDE_SUAVE)
            self.y = PAGE_H - banner_h - 24
        else:
            # Cabecera ligera para páginas siguientes
            self._rect(0, PAGE_H - 36, PAGE_W, 36, fill=C_BOSQUE)
            self._text(MARGIN_X, PAGE_H - 22, f"AgroKODIT  |  {self.titulo}", size=10, bold=True, color=C_BLANCO)
            self.y = PAGE_H - 56

    def _ensure_space(self, needed_h):
        if self.y - needed_h < 52:
            self._new_page(first=False)
            return True
        return False

    def draw_kpis(self, kpis):
        """kpis: lista de tuplas (etiqueta, valor)"""
        if not kpis:
            return
        self._ensure_space(60)
        gap = 10
        n = len(kpis)
        card_w = (CONTENT_W - gap * (n - 1)) / n
        card_h = 46
        top_y = self.y - card_h
        for i, (label, value) in enumerate(kpis):
            x = MARGIN_X + i * (card_w + gap)
            self._rect(x, top_y, card_w, card_h, fill=C_SUPERFICIE, stroke=C_BORDE, lw=0.7)
            self._rect(x, top_y + card_h - 3, card_w, 3, fill=C_VERDE)
            self._text(x + 9, top_y + 29, _truncate(label.upper(), 24), size=7.2, bold=True, color=C_TEXTO2)
            self._text(x + 9, top_y + 11, _truncate(str(value), 22), size=13, bold=True, color=C_BOSQUE)
        self.y = top_y - 18

    def draw_table(self, section_title, headers, rows, col_widths):
        """
        section_title: str
        headers: list[str]
        rows: list[list[str]]
        col_widths: list[float] proporciones que suman ~1.0
        """
        widths = [CONTENT_W * w for w in col_widths]
        row_h = 20
        head_h = 22

        self._ensure_space(68)
        self._text(MARGIN_X, self.y, section_title, size=11, bold=True, color=C_BOSQUE)
        self.y -= 10

        def draw_header():
            self._rect(MARGIN_X, self.y - head_h, CONTENT_W, head_h, fill=C_VERDE_SUAVE, stroke=C_BORDE, lw=0.6)
            cx = MARGIN_X
            for h_text, w in zip(headers, widths):
                max_c = max(6, int(w / 4.8))
                self._text(cx + 6, self.y - 14, _truncate(h_text.upper(), max_c), size=7.4, bold=True, color=C_BOSQUE)
                cx += w
            self.y -= head_h

        draw_header()

        if not rows:
            self._rect(MARGIN_X, self.y - 24, CONTENT_W, 24, fill=C_BLANCO, stroke=C_BORDE, lw=0.5)
            self._text(MARGIN_X + 10, self.y - 15, "Sin registros para el período seleccionado.", size=8.5, color=C_TEXTO2)
            self.y -= 38
            return

        for idx, row in enumerate(rows):
            if self._ensure_space(row_h + 6):
                draw_header()
            bg = C_FILA_ALT if idx % 2 == 1 else C_BLANCO
            self._rect(MARGIN_X, self.y - row_h, CONTENT_W, row_h, fill=bg, stroke=C_BORDE, lw=0.35)
            cx = MARGIN_X
            for val, w in zip(row, widths):
                max_c = max(6, int(w / 4.6))
                self._text(cx + 6, self.y - 13.5, _truncate(val, max_c), size=8.2, bold=False, color=C_TEXTO)
                cx += w
            self.y -= row_h

        self.y -= 18

    def build(self):
        if self.cmds:
            self.pages.append("\n".join(self.cmds))
            self.cmds = []

        total_pages = len(self.pages)
        # Añadir pie de página a cada página
        final_pages = []
        for idx, page_stream in enumerate(self.pages, start=1):
            footer = [
                f"{C_BORDE[0]:.3f} {C_BORDE[1]:.3f} {C_BORDE[2]:.3f} RG 0.5 w "
                f"{MARGIN_X:.2f} 34 m {PAGE_W - MARGIN_X:.2f} 34 l S",
                f"{C_TEXTO2[0]:.3f} {C_TEXTO2[1]:.3f} {C_TEXTO2[2]:.3f} rg "
                f"BT /F1 7.5 Tf 1 0 0 1 {MARGIN_X:.2f} 22 Tm ({_pdf_escape('Fundo AgroKODIT - Sistema de Gestión Agrícola')}) Tj ET",
                f"BT /F1 7.5 Tf 1 0 0 1 {PAGE_W - MARGIN_X - 58:.2f} 22 Tm ({_pdf_escape(f'Página {idx} de {total_pages}')}) Tj ET",
            ]
            final_pages.append(page_stream + "\n" + "\n".join(footer))

        # Ensamblar estructura PDF 1.4 válida
        # Objetos:
        # 1: Catalog
        # 2: Pages
        # 3: Font Helvetica (WinAnsiEncoding)
        # 4: Font Helvetica-Bold (WinAnsiEncoding)
        # 5..(5+2N-1): pares (Page, ContentStream)
        objects = []
        page_ids = []
        base_id = 5
        for i in range(total_pages):
            page_ids.append(base_id + i * 2)

        kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
        objects.append("<< /Type /Catalog /Pages 2 0 R >>")
        objects.append(f"<< /Type /Pages /Kids [{kids_str}] /Count {total_pages} >>")
        objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

        for i, stream_str in enumerate(final_pages):
            content_id = base_id + i * 2 + 1
            stream_bytes = stream_str.encode("latin1")
            page_obj = (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W:.2f} {PAGE_H:.2f}] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            )
            content_obj = f"<< /Length {len(stream_bytes)} >>\nstream\n{stream_str}\nendstream"
            objects.append(page_obj)
            objects.append(content_obj)

        pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = [0]
        for idx, obj_body in enumerate(objects, start=1):
            offsets.append(len(pdf))
            pdf.extend(f"{idx} 0 obj\n{obj_body}\nendobj\n".encode("latin1"))

        xref_pos = len(pdf)
        pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin1"))
        pdf.extend(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            pdf.extend(f"{off:010d} 00000 n \n".encode("latin1"))

        pdf.extend(
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin1")
        )
        return bytes(pdf)


def generar_respuesta_pdf(filename, titulo, subtitulo, kpis, secciones):
    """
    secciones: lista de dicts {'titulo': str, 'headers': [...], 'rows': [...], 'widths': [...]}
    """
    canvas = _PDFCanvas(titulo=titulo, subtitulo=subtitulo)
    canvas.draw_kpis(kpis)
    for sec in secciones:
        canvas.draw_table(sec["titulo"], sec["headers"], sec["rows"], sec["widths"])
    pdf_bytes = canvas.build()
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
