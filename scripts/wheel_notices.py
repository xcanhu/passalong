"""Collect the Windows wheels' licenses, including credits embedded in native builds."""

from importlib.metadata import distribution, version
from pathlib import Path


LICENSES = Path(__file__).resolve().parents[1] / "licenses" / "wheels"

# Third-party Python distributions present in the frozen application's import table.
# proxy-tools ships its BSD text upstream but omits it from its wheel.
WHEELS = (
    "bottle", "cffi", "clr-loader", "packaging", "Pillow", "pycparser",
    "pythonnet", "pywebview", "setuptools", "typing-extensions",
)


def collect() -> dict[str, str]:
    notices = {}
    for name in WHEELS:
        dist = distribution(name)
        files = [
            path for path in dist.files or ()
            if path.parts[0].endswith(".dist-info")
            and (path.name.upper().startswith(("LICENSE", "COPYING", "NOTICE", "AUTHORS"))
                 or "licenses" in path.parts[1:-1])
        ]
        if not files:
            raise ValueError(f"No license files in the installed {name} {dist.version} wheel")
        for path in files:
            key = f"wheels/{name}-{dist.version}/{'/'.join(path.parts[1:])}"
            notices[key] = dist.locate_file(path).read_text(encoding="utf-8-sig")

    # Some distributions do not install all their component licenses as wheel metadata.
    # These copies come from the matching upstream releases and can be packaged offline.
    for name, reviewed, filename in (
        ("proxy-tools", "0.1.0", "proxy-tools-0.1.0.txt"),
        ("cffi", "2.1.1", "cffi-2.1.1-libffi.txt"),
        ("setuptools", "65.5.0", "setuptools-65.5.0-vendored.txt"),
    ):
        if version(name) != reviewed:
            raise ValueError(f"Review bundled license texts for {name} {version(name)}")
        notices[f"wheels/{filename}"] = (LICENSES / filename).read_text(encoding="utf-8")

    # The Windows Pillow wheel appends codec notices to its own LICENSE; the sdist
    # and pure project license do not contain them. Require the binary wheel's text.
    pillow = distribution("Pillow")
    pillow_license = notices[f"wheels/Pillow-{pillow.version}/licenses/LICENSE"]
    for component in ("freetype", "libjpeg-turbo", "libavif", "libwebp", "openjpeg"):
        if f"===== {component}-" not in pillow_license:
            raise ValueError(f"Missing {component} license in the Windows Pillow wheel")
    notices["wheels/Pillow-image-credits.txt"] = (
        "This software is based in part on the work of the Independent JPEG Group.\n"
        "This software is based in part on the work of the FreeType Team (https://freetype.org).\n"
        "PIL.IcoImagePlugin incorporates Win32IconImagePlugin, copyright 2008 Bryan Davis, "
        "licensed under the Apache License, Version 2.0."
    )

    # Preserve the Hatchling MIT notice carried in packaging's license parser source.
    parser = distribution("packaging").locate_file("packaging/licenses/__init__.py")
    header = parser.read_text(encoding="utf-8").partition("from __future__")[0]
    if "Permission is hereby granted" not in header or "Ofek Lev" not in header:
        raise ValueError("Review the license parser attribution in the packaging wheel")
    notices["wheels/packaging-Hatchling.txt"] = header.strip()
    return notices
