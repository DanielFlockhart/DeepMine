"""Export only the synthetic tour and static client for Firebase Hosting."""

import json
import os
import shutil
import sys
from pathlib import Path

from deepmine import tour
from deepmine.game import terrain


def export(target):
    source = Path(os.environ["DM_STATIC"])
    target.mkdir(parents=True, exist_ok=True)
    if any(target.iterdir()):
        raise RuntimeError("Use an empty Firebase output directory")
    for name in ("standalone.js", "standalone.css", "inventory.json"):
        shutil.copyfile(source / name, target / name)
    html = (source / "index.html").read_text(encoding="utf-8")
    if "<html " not in html:
        raise RuntimeError("Missing HTML root")
    (target / "index.html").write_text(
        html.replace("<html ", "<html data-tour ", 1), encoding="utf-8"
    )

    def save(name, payload):
        (target / name).write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")

    data = tour.state()
    assert data["tour"] and not data["admin"]
    save("state.json", data)
    for index, scenario in enumerate(data["scenarios"]):
        save(f"preview-{index}.json", terrain(scenario, 314))
    for index in range(len(data["cups"]["tour"]["fixtures"])):
        save(f"replay-{index}.json", tour.replay(index))


if __name__ == "__main__":
    export(Path(sys.argv[1]))
