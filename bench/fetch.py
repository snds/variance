"""Fetch the benchmark icon sets from npm (raw icons are never committed).

    python bench/fetch.py <cache dir>

Downloads each package's tarball once into <cache dir>/<package>/ and
prints the version used. Sets and licences:
  Lucide (ISC), Tabler (MIT), Heroicons (MIT), Phosphor (MIT),
  Material Symbols (Apache-2.0; outlined at wght 100, 400 and 700).
"""
import io, json, os, sys, tarfile, urllib.request

PACKAGES = {
    "lucide": ("lucide-static", "1.83.0"),
    "tabler": ("@tabler/icons", "3.53.0"),
    "heroicons": ("heroicons", "2.2.0"),
    "phosphor": ("@phosphor-icons/core", "2.1.1"),
    "material-100": ("@material-symbols/svg-100", "0.49.0"),
    "material-400": ("@material-symbols/svg-400", "0.49.0"),
    "material-700": ("@material-symbols/svg-700", "0.49.0"),
    "material-200": ("@material-symbols/svg-200", "0.49.0"),
    "material-300": ("@material-symbols/svg-300", "0.49.0"),
    "material-500": ("@material-symbols/svg-500", "0.49.0"),
    "material-600": ("@material-symbols/svg-600", "0.49.0"),
}

def fetch(cache):
    for key, (pkg, ver) in PACKAGES.items():
        out = os.path.join(cache, key)
        if os.path.isdir(out): continue
        meta = json.load(urllib.request.urlopen(f"https://registry.npmjs.org/{pkg}/{ver}", timeout=60))
        data = urllib.request.urlopen(meta["dist"]["tarball"], timeout=600).read()
        with tarfile.open(fileobj=io.BytesIO(data)) as t:
            # only plain .svg files and licences, never links or paths outside `out`
            for m in t.getmembers():
                if not m.isfile() or ".." in m.name or m.name.startswith("/"): continue
                if m.name.endswith(".svg") or os.path.basename(m.name).upper().startswith("LICENSE"):
                    t.extract(m, out, filter="data") if hasattr(tarfile, "data_filter") else t.extract(m, out)
        print(key, pkg, ver)

if __name__ == "__main__":
    fetch(sys.argv[1])
