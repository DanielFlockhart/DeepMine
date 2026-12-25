// The player guide and the local checker share these v2 definitions.
import sample from "./observation.json";

export const observation = sample;
export type Screen = "play" | "inventory";

type Control = {
  name: string;
  help: string;
  inMenu?: boolean;
} & ({ type: "boolean" } | { type: "integer"; min: number; max: number });

export const controls: Control[] = [
  {
    name: "forward",
    type: "integer",
    min: -1,
    max: 1,
    help: "W moves forward (+1), S moves backward (−1). Use 0 to release.",
  },
  {
    name: "strafe",
    type: "integer",
    min: -1,
    max: 1,
    help: "A moves left (+1), D moves right (−1). Use 0 to release.",
  },
  {
    name: "mouseX",
    type: "integer",
    min: -600,
    max: 600,
    inMenu: true,
    help: "Relative horizontal mouse counts. Positive turns right or moves the inventory cursor right.",
  },
  {
    name: "mouseY",
    type: "integer",
    min: -600,
    max: 600,
    inMenu: true,
    help: "Relative vertical mouse counts. Positive looks down or moves the inventory cursor down.",
  },
  {
    name: "jump",
    type: "boolean",
    help: "Space. Jump or swim. Release and press again while airborne to try opening equipped elytra.",
  },
  {
    name: "sprint",
    type: "boolean",
    help: "Ctrl. Request a sprint while moving forward. Hunger or obstacles can prevent it.",
  },
  {
    name: "sneak",
    type: "boolean",
    help: "Shift. Hold to sneak. Release sprint first.",
  },
  {
    name: "attack",
    type: "boolean",
    help: "Left click. Strike or mine at the crosshair. A spear jabs and can trigger Lunge even on a miss. Release use first.",
  },
  {
    name: "use",
    type: "boolean",
    help: "Right click. Use an item, block or place. Hold to charge a spear or draw a bow. Release to shoot.",
  },
  {
    name: "slot",
    type: "integer",
    min: 1,
    max: 9,
    inMenu: true,
    help: "Number keys 1–9. Select that hotbar slot in play or swap with the hovered item in inventory.",
  },
  {
    name: "swap",
    type: "boolean",
    help: "F. Exchange the main hand and offhand once. Cannot combine with drop.",
  },
  {
    name: "drop",
    type: "boolean",
    help: "Q. Drop one item from the selected stack.",
  },
  {
    name: "inventory",
    type: "boolean",
    inMenu: true,
    help: "E. Send true on its own to open or close the inventory.",
  },
];

export function formatType(control: Control) {
  if (control.type === "boolean") return "boolean";
  return `integer · ${control.min} to ${control.max}`;
}

// Only validate a line locally. Never execute a player's code or send their draft.
export function checkAction(text: string, screen: Screen): string | null {
  if (!text.trim()) return "Enter one JSON object.";
  if (/[\r\n]/.test(text.replace(/\r?\n$/, "")))
    return "Send one line per decision. Remove internal line breaks.";
  if (
    new TextEncoder().encode(text.endsWith("\n") ? text : text + "\n").length >
    65536
  )
    return "The line exceeds 65,536 bytes including its newline.";
  let action;
  try {
    action = JSON.parse(text);
  } catch {
    return "Invalid JSON. Use double quotes and remove trailing commas.";
  }
  if (!action || typeof action !== "object" || Array.isArray(action))
    return "Send one JSON object. Use {} for neutral controls.";
  for (const [key, value] of Object.entries(action)) {
    const control = controls.find((field) => field.name === key);
    if (!control)
      return `Unknown field “${key.slice(0, 60)}”. Use only the v2 controls below.`;
    if (control.type === "boolean") {
      if (typeof value !== "boolean") return `${key} must be true or false.`;
    } else {
      if (key === "slot" && value === null) continue;
      if (
        typeof value !== "number" ||
        value < control.min ||
        value > control.max ||
        !Number.isInteger(value)
      )
        return `${key} needs an integer from ${control.min} to ${control.max}.`;
    }
    if (value && action.inventory && key !== "inventory")
      return "Toggle inventory on its own.";
    if (value && screen === "inventory" && !control.inMenu)
      return "Close the inventory before playing.";
  }
  if (action.attack && action.use)
    return "Choose attack or use. They cannot both be true.";
  if (action.sprint && action.sneak) return "Choose sprint or sneak.";
  if (action.drop && action.swap) return "Choose swap or drop.";
  return null;
}

export const trainingExample = `import json
from sdk import Practice, freeze, metric

game = Practice()
gain = 0.5
freeze(json.dumps({"gain": gain}).encode())
frame = game.reset(scenario=0)
for step in range(80):
    if frame["done"]:
        metric(win=int(frame["result"] == "win"))
        break
    obs = frame["observation"]
    seen = any("P" in row for row in obs["view"])
    if seen:
        gain = min(1.0, gain + 0.01)
        metric(gain=gain, step=step)
        freeze(json.dumps({"gain": gain}).encode())
    frame = game.step({"forward": 1} if seen else {"mouseX": 80})`;

export const inferenceExample = `import json
from pathlib import Path
from sdk import serve

gain = json.loads(Path("/model").read_bytes())["gain"]

def policy(obs):
    if obs["screen"] == "inventory":
        return {"inventory": True}
    for row in obs["view"]:
        if "P" in row:
            offset = row.index("P") - 16
            return {"forward": 1, "mouseX": round(offset * 20 * gain),
                    "attack": obs["hud"]["charged"]}
    return {"mouseX": 80}

serve(policy)  # Prints READY and flushes one controls object per line.`;

export const smokeExample = `import json
from pathlib import Path
from compete import policy

obs = json.loads(Path("observation.json").read_text())
print(json.dumps(policy(obs, gain=0.5)))`;

export const manifestExample = `name: Kestrel
version: "2.0"
protocol: v2
image: "ghcr.io/your-team/kestrel@sha256:<64 lowercase hex digits>"
training: [python, -u, train.py]
inference: [python, -u, compete.py]`;
