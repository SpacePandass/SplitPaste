"""Release-maintainer pins, independent of OCR download sources.

Populate only after verification through a trusted publisher channel; review
the complete file manifest of a verified extraction. Never trust a digest
from a mirror, end-user import, or an existing install. Empty means disabled.
"""

ARCHIVE_SHA256: dict[str, str] = {}  # suffix '.7z' / '.zip' -> SHA-256
PACK_FILE_SHA256: dict[str, str] = {}  # every regular file, relative POSIX paths
EXTRACTOR_SHA256 = ""  # vetted standalone 7zr.exe, not a PATH executable
