"""Builds small synthetic EPUBs in memory for the parser tests. No real book text."""

import io
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from urllib.parse import quote

XHTML = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head><title>doc</title></head>
<body{attrs}>{body}</body>
</html>
"""

CONTAINER = """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""


@dataclass(frozen=True)
class Doc:
    name: str
    body: str = ""
    linear: bool = True
    body_attrs: str = ""
    raw: bytes | None = None  # the whole file, for malformed-XHTML tests


# (label, href) or (label, href, children)
type TocEntry = tuple[str, str] | tuple[str, str, Sequence["TocEntry"]]


def words(tag: str, count: int = 40) -> str:
    """``count`` distinct made-up words, so word counts are exact and paragraphs unique."""
    return " ".join(f"{tag}w{i}" for i in range(count))


def paragraphs(tag: str, count: int = 10, size: int = 40) -> str:
    return "".join(f"<p>{words(f'{tag}p{i}', size)}</p>" for i in range(count))


def chapter(anchor: str, title: str, tag: str, count: int = 10, size: int = 40) -> str:
    return f'<section id="{anchor}"><h1>{title}</h1>{paragraphs(tag, count, size)}</section>'


def build_epub(  # noqa: PLR0913
    docs: Sequence[Doc],
    toc: Sequence[TocEntry] = (),
    *,
    version: int = 3,
    page_list: Sequence[tuple[str, str]] = (),
    title: str | None = "A Test Book",
    creators: Sequence[tuple[str, str]] = (("Test Author", "aut"),),
    identifiers: Sequence[tuple[str, str]] = (),
    extra_metadata: str = "",
    guide: Sequence[tuple[str, str]] = (),
    landmarks: Sequence[tuple[str, str]] = (),
    extra_files: Mapping[str, str | bytes] | None = None,
) -> bytes:
    """``extra_files`` are added as they are, by their path in the archive."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as epub:
        epub.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip")
        epub.writestr("META-INF/container.xml", CONTAINER)
        for doc in docs:
            content = doc.raw or XHTML.format(attrs=doc.body_attrs, body=doc.body).encode()
            epub.writestr(f"OEBPS/{doc.name}", content)
        if version == 3:
            epub.writestr("OEBPS/nav.xhtml", _nav(toc, page_list, landmarks))
        else:
            epub.writestr("OEBPS/toc.ncx", _ncx(toc, page_list))
        epub.writestr(
            "OEBPS/content.opf",
            _opf(docs, version, title, creators, identifiers, extra_metadata, guide),
        )
        for name, content in (extra_files or {}).items():
            epub.writestr(name, content)
    return buffer.getvalue()


AES = "http://www.w3.org/2001/04/xmlenc#aes128-cbc"  # what DRM schemes encrypt content with
FONT_OBFUSCATION = "http://www.idpf.org/2008/embedding"


def encryption_xml(encrypted: Mapping[str, str]) -> str:
    """``META-INF/encryption.xml`` for entries of the archive, each with its algorithm."""
    entries = "".join(
        f'<enc:EncryptedData><enc:EncryptionMethod Algorithm="{algorithm}"/>'
        f'<enc:CipherData><enc:CipherReference URI="{quote(path)}"/></enc:CipherData>'
        "</enc:EncryptedData>"
        for path, algorithm in encrypted.items()
    )
    return (
        '<?xml version="1.0"?>'
        '<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
        f'xmlns:enc="http://www.w3.org/2001/04/xmlenc#">{entries}</encryption>'
    )


def _opf(  # noqa: PLR0913, PLR0917
    docs: Sequence[Doc],
    version: int,
    title: str | None,
    creators: Sequence[tuple[str, str]],
    identifiers: Sequence[tuple[str, str]],
    extra_metadata: str,
    guide: Sequence[tuple[str, str]],
) -> str:
    meta = ['<dc:identifier id="uid">urn:uuid:00000000-0000-0000-0000-000000000000</dc:identifier>']
    if title is not None:
        meta.append(f"<dc:title>{title}</dc:title>")
    for name, role in creators:
        meta.append(f'<dc:creator opf:role="{role}">{name}</dc:creator>')
    for scheme, value in identifiers:
        scheme_attr = f' opf:scheme="{scheme}"' if scheme else ""
        meta.append(f"<dc:identifier{scheme_attr}>{value}</dc:identifier>")
    meta.append("<dc:language>en</dc:language>")
    meta.append(extra_metadata)
    items = [
        f'<item id="d{i}" href="{quote(doc.name)}" media-type="application/xhtml+xml"/>'
        for i, doc in enumerate(docs)
    ]
    if version == 3:
        items.append(
            '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
        )
        spine_attrs = ""
    else:
        items.append('<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>')
        spine_attrs = ' toc="ncx"'
    refs = "".join(
        f'<itemref idref="d{i}"{"" if doc.linear else ' linear="no"'}/>'
        for i, doc in enumerate(docs)
    )
    guide_xml = "".join(f'<reference type="{kind}" href="{href}"/>' for kind, href in guide)
    return f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="{version}.0" unique-identifier="uid">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:opf="http://www.idpf.org/2007/opf">
    {"".join(meta)}
  </metadata>
  <manifest>{"".join(items)}</manifest>
  <spine{spine_attrs}>{refs}</spine>
  <guide>{guide_xml}</guide>
</package>
"""


def _nav_list(entries: Sequence[TocEntry]) -> str:
    items = []
    for entry in entries:
        label, href = entry[0], entry[1]
        children = _nav_list(entry[2]) if len(entry) == 3 else ""
        items.append(f'<li><a href="{href}">{label}</a>{children}</li>')
    return f"<ol>{''.join(items)}</ol>"


def _nav(
    toc: Sequence[TocEntry],
    page_list: Sequence[tuple[str, str]],
    landmarks: Sequence[tuple[str, str]],
) -> str:
    pages = "".join(f'<li><a href="{href}">{label}</a></li>' for label, href in page_list)
    marks = "".join(
        f'<li><a epub:type="{kind}" href="{href}">{kind}</a></li>' for kind, href in landmarks
    )
    body = f'<nav epub:type="toc"><h1>Contents</h1>{_nav_list(toc)}</nav>'
    if page_list:
        body += f'<nav epub:type="page-list"><ol>{pages}</ol></nav>'
    if landmarks:
        body += f'<nav epub:type="landmarks"><ol>{marks}</ol></nav>'
    return XHTML.format(attrs="", body=body)


def _ncx_points(entries: Sequence[TocEntry], counter: list[int]) -> str:
    points = []
    for entry in entries:
        counter[0] += 1
        label, href = entry[0], entry[1]
        children = _ncx_points(entry[2], counter) if len(entry) == 3 else ""
        points.append(
            f'<navPoint id="n{counter[0]}" playOrder="{counter[0]}">'
            f"<navLabel><text>{label}</text></navLabel>"
            f'<content src="{href}"/>{children}</navPoint>'
        )
    return "".join(points)


def _ncx(toc: Sequence[TocEntry], page_list: Sequence[tuple[str, str]]) -> str:
    targets = "".join(
        f'<pageTarget id="pg{i}" type="normal" value="{label}">'
        f'<navLabel><text>{label}</text></navLabel><content src="{href}"/></pageTarget>'
        for i, (label, href) in enumerate(page_list)
    )
    page_xml = f"<pageList>{targets}</pageList>" if page_list else ""
    return f"""<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
  <head/><docTitle><text>Unknown</text></docTitle>
  <navMap>{_ncx_points(toc, [0])}</navMap>
  {page_xml}
</ncx>
"""
