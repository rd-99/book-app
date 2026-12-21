class EpubError(ValueError):
    """The file can't be read as an EPUB at all (not a zip, no package, no spine, too large).

    A readable EPUB whose content looks wrong is not an error: ``parse_epub`` returns it with
    the problems listed in its report.
    """


class EpubTooLargeError(EpubError):
    """An entry, or the archive as a whole, is over our limits."""


class EncryptedEpubError(EpubError):
    """The book's text is encrypted (DRM), so there's nothing to read."""
