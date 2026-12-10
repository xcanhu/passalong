"""Read the redistribution notices for the Windows CPython/PyInstaller build."""

import platform
import re
import sqlite3
import ssl
import sys
import unicodedata
import zlib
from importlib.metadata import distribution
from pathlib import Path
from urllib.request import urlopen


SNAPSHOTS = Path(__file__).resolve().parents[1] / "licenses" / "runtime"


def _upstream(url):
    with urlopen(url, timeout=30) as response:
        return response.read().decode("utf-8-sig").replace("\r\n", "\n")


def _versioned_notice(snapshot, url):
    path = SNAPSHOTS / snapshot
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return f"Source: {url}\n\n{_upstream(url)}"


def collect() -> dict[str, str]:
    if sys.platform != "win32" or sys.implementation.name != "cpython":
        raise RuntimeError("Generate Windows runtime notices using the CPython that builds the executable.")

    version = platform.python_version()
    source = f"https://raw.githubusercontent.com/python/cpython/v{version}"
    # Some python.org installers ship CR-CR-LF rather than CR-LF line endings.
    python_license = (Path(sys.base_prefix) / "LICENSE.txt").read_bytes().replace(b"\r\r\n", b"\n")
    python_license = python_license.decode("utf-8-sig").replace("\r\n", "\n")
    # The Windows installer appends native library notices to the PSF license.
    for required in ("Microsoft Distributable Code", "libffi", "bzip2", "Apache License"):
        if required not in python_license:
            raise RuntimeError(f"The CPython Windows license set is missing the notice for {required}.")

    pyinstaller = distribution("pyinstaller")
    copying = next(file for file in pyinstaller.files if file.name == "COPYING.txt")
    notices = {
        "CPython.txt": (
            f"CPython {version}, Windows binary distribution\n"
            f"https://www.python.org/downloads/release/python-{version.replace('.', '')}/\n\n"
            "The CPython runtime is redistributed without changes. The Windows build's "
            "Additional Conditions for Microsoft Distributable Code also apply to its Microsoft "
            "Visual C++ runtime. These terms must be accepted when using or redistributing "
            "the included Microsoft components.\n\n" + python_license
        ),
        "PyInstaller.txt": (
            f"PyInstaller {pyinstaller.version} bootloader, loader modules and run-time hooks\n"
            f"https://pyinstaller.org/en/v{pyinstaller.version}/license.html\n\n"
            + copying.read_text(encoding="utf-8")
        ),
        "OpenSSL.txt": (
            f"{ssl.OPENSSL_VERSION}\nhttps://www.openssl.org/\n\n"
            "The Apache License 2.0 for OpenSSL 3 is reproduced in the CPython Windows "
            "distribution license and the incorporated software notices.\n"
        ),
        "SQLite.txt": (
            f"SQLite {sqlite3.sqlite_version}\nhttps://www.sqlite.org/copyright.html\n\n"
            "The SQLite authors dedicate SQLite to the public domain.\n"
        ),
        "Unicode.txt": (SNAPSHOTS / "unicode.txt").read_text(encoding="utf-8"),
    }
    if ssl.OPENSSL_VERSION_INFO[0] != 3:
        raise RuntimeError("Review the bundled OpenSSL license for this build.")

    # The release interpreter works offline. Other CPython versions read the matching
    # tagged source rather than silently inheriting native notices from another build.
    if version == "3.11.9":
        incorporated = (SNAPSHOTS / "cpython-incorporated.txt").read_text(encoding="utf-8")
        xz_version = "5.2.5"
    else:
        url = f"{source}/Doc/license.rst"
        chapter = _upstream(url)
        heading = "Licenses and Acknowledgements for Incorporated Software\n==="
        chapter = chapter[chapter.index(heading):]
        if "include::" in chapter:
            raise RuntimeError("Resolve included license files for this CPython version.")
        incorporated = f"Source: {url}\n\n{chapter}"
        externals = _upstream(f"{source}/PCbuild/get_externals.bat")
        xz = re.search(r"^set libraries=.*?\bxz-([\d.]+)\s*$", externals, re.MULTILINE)
        if xz is None:
            raise RuntimeError("Could not identify the liblzma used by this CPython.")
        xz_version = xz.group(1)
    notices["CPython-incorporated-software.txt"] = incorporated
    notices["Expat.txt"] = _versioned_notice(
        f"expat-cpython-{version}.txt", f"{source}/Modules/expat/COPYING"
    )
    zlib_version = zlib.ZLIB_RUNTIME_VERSION
    native_sources = "https://raw.githubusercontent.com/python/cpython-source-deps"
    notices["zlib.txt"] = _versioned_notice(
        f"zlib-{zlib_version}.txt", f"{native_sources}/zlib-{zlib_version}/LICENSE"
    )
    notices["liblzma.txt"] = _versioned_notice(
        f"xz-{xz_version}.txt", f"{native_sources}/xz-{xz_version}/COPYING"
    )
    ucd = unicodedata.unidata_version
    notices["Unicode-data.txt"] = _versioned_notice(
        f"unicode-data-{ucd}.txt", f"https://www.unicode.org/Public/{ucd}/ucd/ReadMe.txt"
    )
    return notices
