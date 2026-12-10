"""Collect notices for components embedded in the Windows webview and .NET wheels."""

from importlib.metadata import version
from pathlib import Path


LICENSES = Path(__file__).resolve().parents[1] / "licenses" / "webview"


def collect() -> dict[str, str]:
    for wheel, reviewed in (("pywebview", "6.2.1"), ("pythonnet", "3.2.1")):
        if version(wheel) != reviewed:
            raise ValueError(f"Review bundled webview/.NET notices for {wheel} {version(wheel)}")

    # The two JS headers retain notices with different years from their npm LICENSE files.
    components = (
        ("domjson-0.1.2", "https://registry.npmjs.org/domjson/-/domjson-0.1.2.tgz",
         "domJSON.js: Copyright (c) 2013 Alex Zaslavsky", ("LICENSE.txt",)),
        ("symbol-es6-0.1.2", "https://registry.npmjs.org/symbol-es6/-/symbol-es6-0.1.2.tgz",
         "Symbol-ES6: Copyright (c) 2017-2018 Rousan Ali", ("LICENSE.txt",)),
        ("native-promise-only-0.8.1", "https://getify.mit-license.org/",
         "Native Promise Only v0.8.1 (c) Kyle Simpson", ("LICENSE.txt",)),
        ("Microsoft.Web.WebView2-1.0.3856.49",
         "https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.3856.49",
         "WebView2 SDK (.NET assemblies and native loaders)", ("LICENSE.txt", "NOTICE.txt")),
        ("Lost.Compat.NullabilityAttributes-0.0.4",
         "https://www.nuget.org/packages/Lost.Compat.NullabilityAttributes/0.0.4",
         "Nullability attributes compiled into Python.Runtime.dll", ("LICENSE.txt",)),
    )
    notices = {}
    for component, source, attribution, files in components:
        for filename in files:
            path = LICENSES / component / filename
            notices[f"webview/{component}/{filename}"] = (
                f"{attribution}\n{source}\n\n" + path.read_text(encoding="utf-8")
            )
    return notices
