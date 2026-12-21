"""The EPUB container: zip, OPF package, navigation (TOC, page list, landmarks), metadata.

Everything is read in memory with size limits, and XML is parsed with entity resolution,
DTD loading and network access off. Book files are untrusted input.
"""

import codecs
import posixpath
import re
import zipfile
from collections.abc import Iterable
from dataclasses import dataclass
from html.entities import html5
from io import BytesIO
from pathlib import Path
from types import TracebackType
from typing import Self
from urllib.parse import unquote

from lxml import etree

from pipeline.epub.errors import EncryptedEpubError, EpubError, EpubTooLargeError

# Limits on what we read out of the archive (images are never read).
MAX_ENTRY_BYTES = 32 * 1024 * 1024
MAX_TOTAL_BYTES = 256 * 1024 * 1024
MAX_ENTRIES = 20_000

OPF_NS = "http://www.idpf.org/2007/opf"
DC_NS = "http://purl.org/dc/elements/1.1/"
NCX_NS = "http://www.daisy.org/z3986/2005/ncx/"
CONTAINER_NS = "urn:oasis:names:tc:opendocument:xmlns:container"
OPS_NS = "http://www.idpf.org/2007/ops"
XMLENC_NS = "http://www.w3.org/2001/04/xmlenc#"
ENCRYPTION_PATH = "META-INF/encryption.xml"
# Scrambled embedded fonts aren't DRM: the text is in the clear.
FONT_OBFUSCATION = frozenset(
    {"http://www.idpf.org/2008/embedding", "http://ns.adobe.com/pdf/enc#RC"}
)
EPUB_TYPE = f"{{{OPS_NS}}}type"

XHTML_MEDIA_TYPES = frozenset({"application/xhtml+xml", "text/html"})
NCX_MEDIA_TYPE = "application/x-dtbncx+xml"

_WHITESPACE = re.compile(r"\s+")
_XML_DECLARATION = re.compile(r"^\s*<\?xml[^>]*\?>")
_DECLARED_ENCODING = re.compile(rb"""(?:encoding|charset)\s*=\s*["']?([\w.:-]+)""", re.IGNORECASE)
_LATIN_1 = frozenset({"iso8859-1", "ascii"})  # codecs names; in practice these mean Windows-1252
_XML_ENTITIES = frozenset({"amp", "lt", "gt", "quot", "apos"})
_NAMED_ENTITY = re.compile(r"&(\w+);")
_BARE_AMPERSAND = re.compile(r"&(?!#?\w+;)")


def xml_parser(*, recover: bool = False) -> etree.XMLParser:
    return etree.XMLParser(
        recover=recover,
        resolve_entities=False,
        load_dtd=False,
        no_network=True,
        remove_comments=True,
        remove_pis=True,
        huge_tree=False,
    )


def html_parser() -> etree.HTMLParser:
    return etree.HTMLParser(
        no_network=True, remove_comments=True, remove_pis=True, encoding="utf-8"
    )


def as_utf8(data: bytes) -> bytes:
    """The document as UTF-8, whatever encoding it is in or says it is in.

    Old files often hold Windows-1252 text with no declaration or a wrong one. Read as UTF-8,
    their quotes and accents would be lost, and the reader's text wouldn't match the book.
    """
    declared = _declared_encoding(data)
    if declared.startswith("utf-16"):
        text = data.decode(declared, errors="replace")
    else:
        text = data.decode("utf-8-sig", errors="replace")
        bad = text.count("\ufffd")
        if bad == 0 and declared == "utf-8":
            return data
        # Mostly valid sequences: UTF-8 with a damaged byte, not another encoding.
        if bad and sum(char > "\x7f" for char in text) - bad <= bad:
            fallback = "cp1252" if declared == "utf-8" or declared in _LATIN_1 else declared
            text = data.decode(fallback, errors="replace")
    return _XML_DECLARATION.sub("", text).encode()


def _declared_encoding(data: bytes) -> str:
    """The codec a byte order mark, XML declaration or meta tag names; UTF-8 if none does."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
    match = _DECLARED_ENCODING.search(data[:1024])
    try:
        codec = codecs.lookup(match.group(1).decode()) if match else codecs.lookup("utf-8")
    except LookupError:
        return "utf-8"
    # A UTF-16 declaration without its mark would have been unreadable here, so it's wrong.
    return "utf-8" if codec.name.startswith("utf-16") else codec.name


def parse_xml(data: bytes, where: str) -> etree._Element:
    """Strict XML first, then a repair of the usual mistakes (``Salt & Pepper``, ``&eacute;``)."""
    data = as_utf8(data)
    try:
        return etree.fromstring(data, xml_parser())
    except etree.XMLSyntaxError as error:
        text = _BARE_AMPERSAND.sub("&amp;", _NAMED_ENTITY.sub(_named_entity, data.decode()))
        root = etree.fromstring(text.encode(), xml_parser(recover=True))
        if root is None:
            raise EpubError(f"{where} is not valid XML: {error}") from error
        return root


def _named_entity(match: re.Match[str]) -> str:
    """HTML's named characters, which XML doesn't know."""
    if match.group(1) in _XML_ENTITIES:
        return match.group()
    return html5.get(f"{match.group(1)};", match.group())


def parse_xhtml(data: bytes) -> etree._Element | None:
    """Strict XML first; sloppy files (``&nbsp;`` without a DTD, bad nesting) parse as HTML."""
    data = as_utf8(data)
    try:
        return etree.fromstring(data, xml_parser())
    except etree.XMLSyntaxError:
        try:
            return etree.fromstring(data, html_parser())
        except etree.XMLSyntaxError:
            return None


def localname(element: etree._Element) -> str:
    tag = element.tag
    if not isinstance(tag, str):  # comments, processing instructions, entities
        return ""
    return etree.QName(tag).localname.lower()


def collapse(text: str | None) -> str:
    return _WHITESPACE.sub(" ", text or "").strip()


def epub_types(element: etree._Element) -> list[str]:
    """``epub:type`` tokens, whether the parser kept the namespace (XML) or not (HTML)."""
    value = element.get(EPUB_TYPE) or element.get("epub:type") or ""
    return value.lower().split()


@dataclass(frozen=True, slots=True)
class Link:
    """A navigation entry: a label and a target in a spine document."""

    label: str
    path: str  # zip entry name of the target document
    fragment: str | None


@dataclass(frozen=True, slots=True)
class SpineItem:
    path: str
    linear: bool
    media_type: str


@dataclass(frozen=True, slots=True)
class Metadata:
    title: str | None
    authors: tuple[str, ...]
    isbn: str | None
    language: str | None
    page_source: str | None  # dc:source or pageBreakSource, if the EPUB says


@dataclass(frozen=True, slots=True)
class Package:
    metadata: Metadata
    spine: tuple[SpineItem, ...]
    toc: tuple[Link, ...]
    page_list: tuple[Link, ...]
    landmarks: tuple[Link, ...]  # label is the landmark type, e.g. "copyright-page"


class Archive:
    """A zip file read in memory, entry by entry, within the size limits."""

    def __init__(self, source: Path | bytes) -> None:
        try:
            raw = source if isinstance(source, bytes) else source.read_bytes()
            self._zip = zipfile.ZipFile(BytesIO(raw))
        except (OSError, zipfile.BadZipFile) as error:
            raise EpubError(f"not a readable EPUB (zip) file: {error}") from error
        infos = self._zip.infolist()
        if len(infos) > MAX_ENTRIES:
            raise EpubTooLargeError(f"too many entries in the archive ({len(infos)})")
        self._names = {info.filename: info for info in infos}
        self._lower = {name.lower(): name for name in self._names}
        self._read_total = 0

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._zip.close()

    def resolve(self, name: str) -> str | None:
        """The entry name as stored, tolerating case differences in hrefs."""
        if name in self._names:
            return name
        return self._lower.get(name.lower())

    def read(self, name: str) -> bytes:
        stored = self.resolve(name)
        if stored is None:
            raise EpubError(f"missing file in the archive: {name}")
        info = self._names[stored]
        if info.file_size > MAX_ENTRY_BYTES:
            raise EpubTooLargeError(f"{name} is too large ({info.file_size} bytes)")
        try:
            with self._zip.open(info) as entry:
                data = entry.read(MAX_ENTRY_BYTES + 1)
        except (zipfile.BadZipFile, OSError, NotImplementedError) as error:
            raise EpubError(f"can't read {name}: {error}") from error
        if len(data) > MAX_ENTRY_BYTES:
            raise EpubTooLargeError(f"{name} is too large")
        self._read_total += len(data)
        if self._read_total > MAX_TOTAL_BYTES:
            raise EpubTooLargeError("the archive's text is too large")
        return data


def resolve_href(base: str, href: str) -> tuple[str, str | None]:
    """Resolve ``href`` (relative to the file ``base``) to a zip entry name and fragment."""
    path, _, fragment = href.strip().partition("#")
    path = unquote(path)
    target = posixpath.normpath(posixpath.join(posixpath.dirname(base), path)) if path else base
    return target.lstrip("/"), (unquote(fragment) or None)


def read_package(archive: Archive) -> Package:
    container = parse_xml(archive.read("META-INF/container.xml"), "META-INF/container.xml")
    rootfile = container.find(f".//{{{CONTAINER_NS}}}rootfile")
    if rootfile is None or not rootfile.get("full-path"):
        raise EpubError("META-INF/container.xml names no package (OPF) file")
    opf_path = unquote(rootfile.get("full-path", "")).lstrip("/")
    encrypted = _encrypted_entries(archive)
    _refuse_encrypted(archive, encrypted, [opf_path], "the package")
    opf = parse_xml(archive.read(opf_path), opf_path)

    manifest: dict[str, tuple[str, str, str]] = {}  # id -> (path, media type, properties)
    for item in opf.iterfind(f"{{{OPF_NS}}}manifest/{{{OPF_NS}}}item"):
        item_id, href = item.get("id"), item.get("href")
        if item_id and href:
            path, _ = resolve_href(opf_path, href)
            manifest[item_id] = (
                path,
                (item.get("media-type") or "").lower(),
                item.get("properties") or "",
            )

    spine_element = opf.find(f"{{{OPF_NS}}}spine")
    if spine_element is None:
        raise EpubError("the package has no spine (reading order)")
    spine: list[SpineItem] = []
    for itemref in spine_element.iterfind(f"{{{OPF_NS}}}itemref"):
        entry = manifest.get(itemref.get("idref") or "")
        if entry is None:
            continue  # a spine reference to nothing; common and harmless
        path, media_type, _ = entry
        spine.append(SpineItem(path, itemref.get("linear", "yes").lower() != "no", media_type))
    if not spine:
        raise EpubError("the spine is empty")
    _refuse_encrypted(archive, encrypted, [item.path for item in spine], "the book's text")

    toc: tuple[Link, ...] = ()
    page_list: tuple[Link, ...] = ()
    landmarks: list[Link] = []

    nav_path = next((path for path, _, props in manifest.values() if "nav" in props.split()), None)
    if nav_path and archive.resolve(nav_path):
        toc, page_list, nav_landmarks = _read_nav(archive, nav_path)
        landmarks.extend(nav_landmarks)

    ncx_path = _ncx_path(spine_element, manifest)
    if ncx_path and archive.resolve(ncx_path) and (not toc or not page_list):
        ncx_toc, ncx_pages = _read_ncx(archive, ncx_path)
        toc = toc or ncx_toc
        page_list = page_list or ncx_pages

    for reference in opf.iterfind(f"{{{OPF_NS}}}guide/{{{OPF_NS}}}reference"):
        kind, href = (reference.get("type") or "").lower(), reference.get("href")
        if kind and href:
            path, fragment = resolve_href(opf_path, href)
            landmarks.append(Link(kind, path, fragment))

    return Package(
        metadata=_read_metadata(opf),
        spine=tuple(spine),
        toc=toc,
        page_list=page_list,
        landmarks=tuple(landmarks),
    )


def _encrypted_entries(archive: Archive) -> frozenset[str]:
    """The archive's entries that ``META-INF/encryption.xml`` says are encrypted, by their stored
    names. Obfuscated fonts don't count."""
    if archive.resolve(ENCRYPTION_PATH) is None:
        return frozenset()
    root = parse_xml(archive.read(ENCRYPTION_PATH), ENCRYPTION_PATH)
    entries = set()
    for data in root.iter(f"{{{XMLENC_NS}}}EncryptedData"):
        method = data.find(f"{{{XMLENC_NS}}}EncryptionMethod")
        if method is not None and method.get("Algorithm") in FONT_OBFUSCATION:
            continue
        for reference in data.iter(f"{{{XMLENC_NS}}}CipherReference"):
            # Relative to the archive's root, whatever folder the package is in.
            stored = archive.resolve(unquote(reference.get("URI") or "").lstrip("/"))
            if stored is not None:
                entries.add(stored)
    return frozenset(entries)


def _refuse_encrypted(
    archive: Archive, encrypted: frozenset[str], paths: Iterable[str], what: str
) -> None:
    if any(archive.resolve(path) in encrypted for path in paths):
        raise EncryptedEpubError(f"{what} is encrypted (DRM)")


def _ncx_path(spine: etree._Element, manifest: dict[str, tuple[str, str, str]]) -> str | None:
    toc_id = spine.get("toc")
    if toc_id and toc_id in manifest:
        return manifest[toc_id][0]
    return next((path for path, media, _ in manifest.values() if media == NCX_MEDIA_TYPE), None)


def _read_nav(
    archive: Archive, nav_path: str
) -> tuple[tuple[Link, ...], tuple[Link, ...], tuple[Link, ...]]:
    root = parse_xhtml(archive.read(nav_path))
    if root is None:
        return (), (), ()
    found: dict[str, list[Link]] = {"toc": [], "page-list": [], "landmarks": []}
    for nav in root.iter():
        if localname(nav) != "nav":
            continue
        kinds = [kind for kind in epub_types(nav) if kind in found]
        if not kinds:
            continue
        for anchor in nav.iter():
            if localname(anchor) != "a" or not anchor.get("href"):
                continue
            path, fragment = resolve_href(nav_path, anchor.get("href", ""))
            if kinds[0] == "landmarks":
                label = next(iter(epub_types(anchor)), "")
            else:
                label = collapse("".join(anchor.itertext()))
            found[kinds[0]].append(Link(label, path, fragment))
    return tuple(found["toc"]), tuple(found["page-list"]), tuple(found["landmarks"])


def _read_ncx(archive: Archive, ncx_path: str) -> tuple[tuple[Link, ...], tuple[Link, ...]]:
    root = parse_xml(archive.read(ncx_path), ncx_path)

    def links(tag: str) -> tuple[Link, ...]:
        result = []
        for point in root.iter(f"{{{NCX_NS}}}{tag}"):
            content = point.find(f"{{{NCX_NS}}}content")
            text = point.find(f"{{{NCX_NS}}}navLabel/{{{NCX_NS}}}text")
            if content is None or not content.get("src"):
                continue
            path, fragment = resolve_href(ncx_path, content.get("src", ""))
            label = collapse(text.text if text is not None else "") or point.get("value", "")
            result.append(Link(label, path, fragment))
        return tuple(result)

    return links("navPoint"), links("pageTarget")


def _read_metadata(opf: etree._Element) -> Metadata:
    metadata = opf.find(f"{{{OPF_NS}}}metadata")
    if metadata is None:
        return Metadata(None, (), None, None, None)

    refines: dict[tuple[str, str], str] = {}  # (element id, property) -> value (EPUB 3)
    page_source = None
    for meta in metadata.iter(f"{{{OPF_NS}}}meta"):
        prop, refined = meta.get("property") or "", (meta.get("refines") or "").lstrip("#")
        if refined and prop:
            refines[(refined, prop)] = collapse(meta.text).lower()
        elif prop.split(":")[-1] == "pageBreakSource" and collapse(meta.text):
            page_source = page_source or collapse(meta.text)

    def values(name: str) -> list[etree._Element]:
        return list(metadata.iter(f"{{{DC_NS}}}{name}"))

    titles = [collapse(title.text) for title in values("title") if collapse(title.text)]
    authors = []
    for creator in values("creator"):
        role = (creator.get(f"{{{OPF_NS}}}role") or "").lower() or refines.get(
            (creator.get("id") or "", "role"), ""
        )
        if collapse(creator.text) and role in ("", "aut"):
            authors.append(collapse(creator.text))
    languages = [collapse(lang.text) for lang in values("language") if collapse(lang.text)]
    sources = [collapse(source.text) for source in values("source") if collapse(source.text)]

    isbn = None
    for identifier in values("identifier"):
        scheme = (identifier.get(f"{{{OPF_NS}}}scheme") or "").lower()
        kind = refines.get((identifier.get("id") or "", "identifier-type"), "")
        text = collapse(identifier.text)
        marked = (
            scheme == "isbn"
            or kind in ("isbn", "15")
            or text.lower().startswith(("urn:isbn:", "isbn:"))
        )
        candidate = _clean_isbn(text)
        if candidate and (marked or len(candidate) == 13):  # noqa: PLR2004
            isbn = candidate
            if marked:
                break

    return Metadata(
        title=titles[0] if titles else None,
        authors=tuple(authors),
        isbn=isbn,
        language=languages[0] if languages else None,
        page_source=page_source or (sources[0] if sources else None),
    )


def _clean_isbn(text: str) -> str | None:
    """A valid ISBN-10 or ISBN-13 (check digit verified), digits only, or None."""
    value = re.sub(r"^(urn:)?isbn:?", "", text.strip(), flags=re.IGNORECASE)
    value = re.sub(r"[\s-]", "", value).upper()
    if re.fullmatch(r"97[89]\d{10}", value):
        total = sum(int(digit) * (1 if i % 2 == 0 else 3) for i, digit in enumerate(value))
        return value if total % 10 == 0 else None
    if re.fullmatch(r"\d{9}[\dX]", value):
        total = sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(value))
        return value if total % 11 == 0 else None
    return None
