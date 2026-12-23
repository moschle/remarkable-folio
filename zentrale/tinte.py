"""Handschrift und Markierungen vom reMarkable in ein PDF schreiben, für den Mailversand."""
from io import BytesIO

from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject, RectangleObject
from rmscene import read_tree
from rmscene import scene_items as si
from rmscene.text import TextDocument

PUNKT = 72 / 227             # Einheit der .rm-Datei in PDF-Punkten; am Gerät an Textmarkierungen gemessen
BLATT = (1404, 1872)         # leere, eingefügte Seite
WEG = {si.Pen.ERASER, si.Pen.ERASER_AREA}
FARBE = {si.PenColor.GRAY: "0.5 0.5 0.5", si.PenColor.WHITE: "1 1 1", si.PenColor.BLUE: "0.04 0.36 0.76", si.PenColor.RED: "0.85 0.03 0.03",
         si.PenColor.GREEN_2: "0.2 0.6 0.2", si.PenColor.CYAN: "0.2 0.65 0.8", si.PenColor.MAGENTA: "0.7 0.2 0.6", si.PenColor.YELLOW_2: "0.9 0.8 0.1"}
MARKER = {si.PenColor.GREEN: "0.7 0.95 0.6", si.PenColor.PINK: "1 0.75 0.85", si.PenColor.GRAY: "0.82 0.82 0.82",
          si.PenColor.GRAY_OVERLAP: "0.82 0.82 0.82"}


def _rgb(teil, sonst):
    if teil.color_rgba:
        return " ".join(f"{x / 255:.3f}" for x in teil.color_rgba[:3])
    return sonst


def _teile(gruppe):
    for k in gruppe.children.values():
        if isinstance(k, si.Group):
            if k.visible.value:
                yield from _teile(k)
        elif isinstance(k, (si.Line, si.GlyphRange)):
            yield k


def zeichnung(baum):
    """-> (PDF-Befehle, Umriss) in Geräteeinheiten: x ab Seitenmitte, y nach unten. Ohne Zeichnung ("", None)."""
    hell, dunkel, xs, ys = [], [], [], []
    for t in _teile(baum.root):
        if isinstance(t, si.GlyphRange):
            hell.append(f"{_rgb(t, MARKER.get(t.color, '1 0.93 0.4'))} rg")
            xs += [x for r in t.rectangles for x in (r.x, r.x + r.w)]
            ys += [y for r in t.rectangles for y in (r.y, r.y + r.h)]
            hell += [f"{r.x:.1f} {r.y:.1f} {r.w:.1f} {r.h:.1f} re f" for r in t.rectangles]
            continue
        if t.tool in WEG or not t.points:
            continue
        xs += [q.x for q in t.points]
        ys += [q.y for q in t.points]
        if si.Pen.is_highlighter(t.tool) or t.tool == si.Pen.SHADER:
            p = t.points
            hell.append(f"{_rgb(t, MARKER.get(t.color, '1 0.93 0.4'))} RG {max(4, p[0].width / 4):.1f} w "
                        + _weg([(q.x, q.y) for q in p]) + " S")
        else:
            dunkel.append(f"{_rgb(t, FARBE.get(t.color, '0 0 0'))} RG")
            dunkel.append(_strich(t.points, t.tool))
    if not hell and not dunkel:
        return "", None
    # Markierungen dunkeln nur ab, der Text darunter bleibt lesbar
    return "1 J 1 j\nq /FolioM gs 0 J\n" + "\n".join(hell) + "\nQ\n" + "\n".join(dunkel), (min(xs), min(ys), max(xs), max(ys))


def _weg(p):
    if len(p) == 1:
        p = p * 2
    return f"{p[0][0]:.1f} {p[0][1]:.1f} m " + " ".join(f"{x:.1f} {y:.1f} l" for x, y in p[1:])


def _strich(punkte, stift):
    """Linienzug, neue Breite nur bei merklicher Änderung."""
    druck = stift not in (si.Pen.FINELINER_1, si.Pen.FINELINER_2)
    aus, stueck, breite = [], [], None
    for q in punkte:
        b = max(1.0, q.width / 4 * (0.6 + 0.4 * q.pressure / 255 if druck else 1))
        if breite is None:
            breite = b
        stueck.append((q.x, q.y))
        if abs(b - breite) > 0.15 * breite and len(stueck) > 1:
            aus.append(f"{breite:.1f} w {_weg(stueck)} S")
            stueck, breite = [stueck[-1]], b
    if len(stueck) > 1 or not aus:
        aus.append(f"{breite:.1f} w {_weg(stueck)} S")
    return "\n".join(aus)


def _lege_auf(w, seite, befehle, umriss):
    m, alt_rand = _lage(seite), [float(x) for x in seite.cropbox]
    # Notizen neben oder unter der Seite: das Blatt wächst mit, der alte Inhalt bleibt auf seine Fläche beschnitten
    a, b, c, d, e, f = m
    ecken = [(a * x + c * y + e, b * x + d * y + f) for x in umriss[::2] for y in umriss[1::2]]
    px, py = [p[0] for p in ecken], [p[1] for p in ecken]
    rand = [alt_rand[0] if min(px) >= alt_rand[0] else min(px) - 12, alt_rand[1] if min(py) >= alt_rand[1] else min(py) - 12,
            alt_rand[2] if max(px) <= alt_rand[2] else max(px) + 12, alt_rand[3] if max(py) <= alt_rand[3] else max(py) + 12]
    if rand != alt_rand:
        for kasten in ("/MediaBox", "/CropBox"):
            seite[NameObject(kasten)] = RectangleObject(rand)
        for kasten in ("/TrimBox", "/BleedBox", "/ArtBox"):
            seite.pop(kasten, None)
    l, u, r, o = alt_rand
    form = DecodedStreamObject()
    form.set_data(f"q {' '.join(f'{x:.6f}' for x in m)} cm\n{befehle}\nQ".encode())
    gs = DictionaryObject({NameObject("/BM"): NameObject("/Multiply")})
    form.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Form"),
                 NameObject("/BBox"): RectangleObject([-20000, -20000, 20000, 20000]),
                 NameObject("/Resources"): DictionaryObject({NameObject("/ExtGState"): DictionaryObject({NameObject("/FolioM"): gs})})})
    ref = w._add_object(form.flate_encode())
    alt = seite.get("/Contents")
    alt = alt.get_object() if alt is not None else None
    if alt is None:
        teile = []
    elif isinstance(alt, ArrayObject):
        teile = list(alt)
    else:
        teile = [seite.raw_get("/Contents")]
    def strom(t):
        s = DecodedStreamObject()
        s.set_data(t)
        return w._add_object(s)
    # eigene Kopie der Ressourcen: mehrere Seiten teilen sich oft eine
    res = DictionaryObject(seite["/Resources"].get_object() if "/Resources" in seite else {})
    xo = DictionaryObject(res["/XObject"].get_object() if "/XObject" in res else {})
    name, i = "/FolioTinte", 1
    while name in xo:            # ein früher verschicktes, noch einmal beschriebenes PDF
        i += 1
        name = f"/FolioTinte{i}"
    xo[NameObject(name)] = ref
    res[NameObject("/XObject")] = xo
    seite[NameObject("/Resources")] = res
    seite[NameObject("/Contents")] = ArrayObject([strom(f"q {l} {u} {r - l} {o - u} re W n\n".encode()), *teile, strom(f"\nQ q {name} Do Q\n".encode())])


def _lage(seite):
    """Abbildung der Gerätepunkte auf die Seite, Drehung eingerechnet."""
    l, u, r, o = (float(x) for x in seite.cropbox)
    d, s = seite.rotation % 360, PUNKT
    if d == 90:
        return (0, s, s, 0, l, (u + o) / 2)
    if d == 180:
        return (-s, 0, 0, s, (l + r) / 2, u)
    if d == 270:
        return (0, -s, -s, 0, r, (u + o) / 2)
    return (s, 0, 0, -s, (l + r) / 2, o)


class AltesFormat(ValueError):
    pass


def lies(roh):
    """.rm-Bytes -> Baum, None ohne Inhalt."""
    if not roh:
        return None
    if not roh.startswith(b"reMarkable .lines file, version=6"):
        # Kopf 43 Bytes, Zahl der Ebenen, je Ebene die Zahl der Striche: eine leere alte Seite stört nicht
        if roh.startswith(b"reMarkable .lines file, version=") and not any(roh[47:]):
            return None
        raise AltesFormat
    return read_tree(BytesIO(roh))


def hat_text(baum):
    return bool(baum.root_text) and any("".join(s.s for s in a.contents).strip() for a in TextDocument.from_scene_item(baum.root_text).contents)


def nur_tinte(seiten):
    """Handschrift eines Notizbuchs -> PDF mit einem Blatt je beschriebener Seite, None ohne Handschrift."""
    w = PdfWriter()
    for roh in seiten:
        baum = lies(roh)
        befehle, umriss = zeichnung(baum) if baum else ("", None)
        if befehle:
            _lege_auf(w, w.add_blank_page(BLATT[0] * PUNKT, BLATT[1] * PUNKT), befehle, umriss)
    if not len(w.pages):
        return None
    aus = BytesIO()
    w.write(aus)
    return aus.getvalue()


def haenge_an(pdf, mehr):
    w = PdfWriter(clone_from=PdfReader(BytesIO(pdf)))
    for s in PdfReader(BytesIO(mehr)).pages:
        w.add_page(s)
    aus = BytesIO()
    w.write(aus)
    return aus.getvalue()


def mit_tinte(pdf, blaetter, textseite=None, weg=None):
    """blaetter in der Reihenfolge des Geräts: [(Seite im PDF oder None, .rm-Bytes oder None)].
    Ohne Zeichnung und Umbau kommt das PDF unverändert zurück. textseite(rm) -> PDF für getippten Text.
    weg: am Gerät gelöschte Seiten; fehlt eine andere, passt die Liste nicht zum PDF."""
    leser = PdfReader(BytesIO(pdf))
    if leser.is_encrypted and not leser.decrypt(""):
        raise ValueError("verschlüsselt")
    if any(n is not None and not 0 <= n < len(leser.pages) for n, _ in blaetter):
        raise ValueError("Seite außerhalb")
    if weg is not None and set(range(len(leser.pages))) - {n for n, _ in blaetter} - weg:
        raise ValueError("Seite fehlt")
    baeume = [(n, roh, lies(roh)) for n, roh in blaetter]
    fertig = [(n, roh, *(zeichnung(b) if b else ("", None)), bool(b and textseite and hat_text(b))) for n, roh, b in baeume]
    if not any(z or t for _, _, z, _, t in fertig) and [n for n, *_ in fertig] == list(range(len(leser.pages))):
        return pdf
    w = PdfWriter(clone_from=leser)
    quelle, benutzt, ordnung = list(w.pages), set(), []
    doppelt = [s.indirect_reference.idnum for s in quelle]      # manche PDFs nennen dasselbe Seitenobjekt mehrmals
    doppelt = {i for i, x in enumerate(doppelt) if x in doppelt[:i]}
    for n, roh, z, umriss, t in fertig:
        if n is not None:
            seite = quelle[n]
            if n in benutzt or n in doppelt:       # auf dem Gerät verdoppelte Seite
                seite = w.add_page(leser.pages[n])
            benutzt.add(n)
        else:
            seite = None
            if t:
                for s in PdfReader(BytesIO(textseite(roh))).pages:
                    ordnung.append(w.add_page(s))
            if z or not t:
                seite = w.add_blank_page(BLATT[0] * PUNKT, BLATT[1] * PUNKT)
        if seite is not None:
            if z:
                _lege_auf(w, seite, z, umriss)
            ordnung.append(seite)
    # Seitenbaum flach in der Reihenfolge des Geräts; dort gelöschte Seiten fallen weg
    wurzel = w._root_object["/Pages"]
    knoten = wurzel.get_object()
    eltern = wurzel.indirect_reference if hasattr(wurzel, "indirect_reference") else None
    for s in ordnung:
        for erbe in ("/MediaBox", "/CropBox", "/Rotate", "/Resources"):
            if erbe not in s:
                k = s.get("/Parent")
                while k is not None:
                    k = k.get_object()
                    if erbe in k:
                        s[NameObject(erbe)] = k[erbe]
                        break
                    k = k.get("/Parent")
    for s in ordnung:
        s[NameObject("/Parent")] = eltern
    knoten[NameObject("/Kids")] = ArrayObject([s.indirect_reference for s in ordnung])
    knoten[NameObject("/Count")] = NumberObject(len(ordnung))
    aus = BytesIO()
    w.write(aus)
    return aus.getvalue()
