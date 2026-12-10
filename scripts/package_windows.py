"""Bundle the Windows executable and its redistribution notices."""

from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

import runtime_notices
import webview_notices
import wheel_notices


ROOT = Path(__file__).resolve().parents[1]


def write_notices(output):
    sections = [
        "PassAlong for Windows — third-party licenses and notices\n"
        "Windows 版 PassAlong 第三方许可证与版权声明\n\n"
        "PassAlong's own MIT license is in LICENSE.txt. The following texts "
        "apply to components included in the Windows distribution."
    ]
    for module in (runtime_notices, wheel_notices, webview_notices):
        notices = module.collect()
        if not notices:
            raise ValueError(f"No notices collected by {module.__name__}")
        for component, contents in sorted(notices.items()):
            if not contents.strip():
                raise ValueError(f"Empty notice: {component}")
            sections.append(f"{'=' * 72}\n{component}\n{'=' * 72}\n\n{contents.rstrip()}")
    output.write_text("\n\n".join(sections) + "\n", encoding="utf-8", newline="\n")


def main(dist):
    license_file = dist / "LICENSE.txt"
    license_file.write_bytes((ROOT / "LICENSE").read_bytes())
    notices = dist / "THIRD_PARTY_NOTICES.txt"
    write_notices(notices)
    archive = dist / "PassAlong-windows-x64.zip"
    pending = archive.with_suffix(".zip.tmp")
    with ZipFile(pending, "w", compression=ZIP_DEFLATED) as bundle:
        for path in (dist / "PassAlong.exe", license_file, notices):
            bundle.write(path, arcname=path.name)
    pending.replace(archive)
    print(f"Created {archive.name} with executable and licenses.")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist")
