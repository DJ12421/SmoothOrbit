"""Apply SmoothOrbit patches to their pinned upstream revisions."""
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT / "upstream"


def prepare():
    for name, source in json.loads((UPSTREAM / "sources.json").read_text()).items():
        path = ROOT/name
        if not path.exists():
            subprocess.run(["git","clone","--no-checkout",source["url"],str(path)],check=True)
            subprocess.run(["git","-C",str(path),"checkout","--detach",source["commit"]],check=True)
        git = ["git","-C",str(path)]
        if subprocess.check_output(git+["rev-parse","HEAD"],text=True).strip() != source["commit"]:
            raise RuntimeError(f"{name} must be at {source['commit']}")
        patch = str(UPSTREAM / "patches" / (name + ".patch"))
        if subprocess.run(git+["apply","--reverse","--check",patch],capture_output=True).returncode:
            subprocess.run(git+["apply","--check",patch],check=True)
            subprocess.run(git+["apply",patch],check=True)
    src = UPSTREAM / "patches" / "SmoothOrbitBridge.cs"
    dest = ROOT / "WinOrbit/src/WinOrbit" / src.name
    if dest.exists() and dest.read_text(encoding="utf-8") != src.read_text(encoding="utf-8"):
        raise RuntimeError(f"Local changes in {dest}. Compare with {src} before rebuilding.")
    if not dest.exists():
        shutil.copyfile(src,dest)


if __name__ == "__main__":
    prepare()
