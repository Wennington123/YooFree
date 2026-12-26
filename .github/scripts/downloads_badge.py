#!/usr/bin/env python3
"""Contador acumulado de downloads das releases.

O shields /github/downloads/total soma os assets que existem AGORA. Como o
alias android-latest recria o APK com --clobber, o contador do asset zera e o
total cai. Aqui mantemos, por asset, o maior valor ja visto e acumulamos em
`lost` o que foi apagado/reiniciado, entao o total so cresce.

O badge publica o total arredondado para baixo em degraus de 1k (1k+, 2k+...)
para nao fingir precisao: o contador nao inclui F-Droid e outras lojas, e o
numero exato so mudaria o badge (e geraria commit) a cada download.
"""
import json
import os
import subprocess


def badge_message(total: int) -> str:
    if total < 1000:
        return str(total)
    return f"{total // 1000}k+"

STATE = ".github/downloads-state.json"
BADGE = ".github/downloads.json"
# Valor historico antes deste contador existir (o total tinha caido de 630
# para 599 quando o alias foi recriado). Serve de piso inicial.
HISTORICAL_FLOOR = 630

repo = os.environ["GITHUB_REPOSITORY"]
out = subprocess.check_output(
    ["gh", "api", "--paginate", "--slurp", f"repos/{repo}/releases?per_page=100"],
    text=True,
)
pages = json.loads(out)
releases = [rel for page in pages for rel in page]

current = {}
for rel in releases:
    tag = rel["tag_name"]
    for asset in rel.get("assets", []):
        current[f"{tag}/{asset['name']}"] = asset["download_count"]

state = {"counts": {}, "lost": 0}
if os.path.exists(STATE):
    with open(STATE) as f:
        state = json.load(f)

counts = state.get("counts", {})
lost = state.get("lost", 0)
total_now = sum(current.values())
if not counts:
    lost = max(0, HISTORICAL_FLOOR - total_now)

# Asset que reiniciou (contador menor): o valor anterior vira historico.
for key, value in current.items():
    previous = counts.get(key, 0)
    if value < previous:
        lost += previous
# Asset que sumiu da API: idem.
for key, previous in counts.items():
    if key not in current:
        lost += previous

total = sum(current.values()) + lost

with open(STATE, "w") as f:
    json.dump({"counts": current, "lost": lost}, f, indent=2, sort_keys=True)
    f.write("\n")

with open(BADGE, "w") as f:
    json.dump(
        {
            "schemaVersion": 1,
            "label": "downloads GitHub",
            "message": badge_message(total),
            "color": "green",
        },
        f,
        indent=2,
    )
    f.write("\n")

print(
    f"assets={len(current)} atuais={sum(current.values())} historico={lost} "
    f"total={total} badge={badge_message(total)}"
)
