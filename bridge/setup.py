"""Build from Mojang's unmodified server, Fabric and Carpet. Requires Java 25."""

import argparse
import hashlib
import os
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

src = Path(__file__).resolve().parent
dest = Path(os.getenv("DM_GAME", ".local/game")).resolve()
mods = dest / "mods"
mods.mkdir(exist_ok=True, parents=True)


def get(url, path, sha, algo="sha256"):
    def valid(p):
        with p.open("rb") as f:
            return hashlib.file_digest(f, algo).hexdigest() == sha

    if path.exists() and valid(path):
        return
    tmp = path.with_suffix(".partial")
    urllib.request.urlretrieve(url, tmp)
    if not valid(tmp):
        raise RuntimeError("Checksum mismatch " + path.name)
    tmp.replace(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--accept-eula", action="store_true", help="I accept https://www.minecraft.net/en-us/eula"
    )
    parser.add_argument(
        "--ecj", type=Path, help="Use a local Eclipse compiler jar with Java 25 support"
    )
    args = parser.parse_args()
    compiler = ["java", "-jar", str(args.ecj), "-25"] if args.ecj else ["javac", "--release", "25"]
    server = dest / "server.jar"
    sha = "20079a472e74225dc17f924ae69eb7710b372f58"
    get("https://piston-data.mojang.com/v1/objects/" + sha + "/server.jar", server, sha, "sha1")
    carpet = mods / "carpet.jar"
    get(
        "https://cdn.modrinth.com/data/TQTTVgYE/versions/3vL3AIxh/fabric-carpet-26.4.1%2Bv261219.jar",
        carpet,
        "78c1cd329f56136dc7674ae1b9d984a507078c67",
        "sha1",
    )
    mixin = dest / "mixin.jar"
    get(
        "https://maven.fabricmc.net/net/fabricmc/sponge-mixin/0.17.5+mixin.0.8.7/sponge-mixin-0.17.5+mixin.0.8.7.jar",
        mixin,
        "03f0065023bfc3045d71bfb99872451d9ad5a0800a5a0dac34ab8c7d5c134f5d",
    )
    launcher = dest / "fabric-server-launch.jar"
    get(
        "https://meta.fabricmc.net/v2/versions/loader/26.4.1/0.20.1/2.0.1/server/jar",
        launcher,
        "4915a5af8af1ee618b7a7efc7d8cb9fb123fa1675e5cc77faea2876d362903ed",
    )
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(server) as bundle:
        jars = [bundle.extract(n, tmp) for n in bundle.namelist() if n.endswith(".jar")]
        output = Path(tmp) / "classes"
        subprocess.run(
            [
                *compiler,
                "-proc:none",
                "-cp",
                os.pathsep.join([str(carpet), str(mixin), *jars]),
                "-d",
                output,
                *src.glob("*.java"),
            ],
            check=True,
        )
        with zipfile.ZipFile(mods / "deepmine.jar", "w") as mod:
            for f in sorted(output.rglob("*.class")):
                mod.writestr(zipfile.ZipInfo(f.relative_to(output).as_posix()), f.read_bytes())
            for f in sorted(src.glob("*.json")):
                mod.writestr(zipfile.ZipInfo(f.name), f.read_bytes())
    if args.accept_eula:
        (dest / "eula.txt").write_text("eula=true\n")


if __name__ == "__main__":
    main()
