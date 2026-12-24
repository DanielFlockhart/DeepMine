// Keep the reference and the in-browser checker on the same v1 field definitions.
import sample from "./observation.json";

export const observation = sample;

type Control = {
  name: string;
  help: string;
} & (
  | { type: "boolean" }
  | { type: "pair" }
  | { type: "integer" | "number"; min: number; max: number }
);

export const controls: Control[] = [
  {
    name: "forward",
    type: "number",
    min: -1,
    max: 1,
    help: "Move backward (−1) or forward (+1).",
  },
  {
    name: "strafe",
    type: "number",
    min: -1,
    max: 1,
    help: "Strafe left (+1) or right (-1). Use fractional values for finer control.",
  },
  {
    name: "yaw",
    type: "number",
    min: -90,
    max: 90,
    help: "Turn right (positive) or left (negative) in degrees relative to the current view.",
  },
  {
    name: "pitch",
    type: "number",
    min: -90,
    max: 90,
    help: "Look up (negative) or down (positive) by this many degrees.",
  },
  { name: "jump", type: "boolean", help: "Hold jump." },
  { name: "sprint", type: "boolean", help: "Request sprinting while moving." },
  { name: "sneak", type: "boolean", help: "Hold sneak." },
  {
    name: "attack",
    type: "boolean",
    help: "Attack or mine in the direction you face. Incompatible with use.",
  },
  {
    name: "use",
    type: "boolean",
    help: "Use an item, block with a shield or place a block. Incompatible with attack.",
  },
  {
    name: "glide",
    type: "boolean",
    help: "Try to start gliding with an elytra.",
  },
  {
    name: "slot",
    type: "integer",
    min: 0,
    max: 8,
    help: "Select a hotbar slot. Omit to keep the current selection.",
  },
  {
    name: "move",
    type: "pair",
    help: "Exchange inventory slot 0–35 with hotbar slot 0–8. For example, [12, 2] swaps slots 12 and 2.",
  },
  {
    name: "swap",
    type: "boolean",
    help: "Swap the main hand and offhand once.",
  },
  {
    name: "drop",
    type: "boolean",
    help: "Drop one item from the selected stack.",
  },
];

export function formatType(control: Control) {
  if (control.type === "pair") return "[int, int]";
  if (control.type === "boolean") return "boolean";
  return `${control.type} · ${control.min} to ${control.max}`;
}

const slot = (n: unknown, max: number) =>
  typeof n === "number" && Number.isInteger(n) && n >= 0 && n <= max;

// Check the documented JSON types. Never execute a player's code or send their draft.
export function checkAction(text: string): string | null {
  if (!text.trim()) return "Enter one JSON object.";
  if (/[\r\n]/.test(text.replace(/\r?\n$/, "")))
    return "Send one line per tick. Remove internal line breaks.";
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
    return "Send a JSON object with a tick field.";
  if (action.tick !== sample.tick)
    return `Echo the input tick as the number ${sample.tick}.`;
  for (const [key, value] of Object.entries(action)) {
    if (key === "tick") continue;
    const control = controls.find((field) => field.name === key);
    if (!control)
      return `Unknown field “${key.slice(0, 60)}”. Use only the controls below.`;
    if (control.type === "boolean") {
      if (typeof value !== "boolean") return `${key} must be true or false.`;
    } else if (control.type === "pair") {
      if (
        value !== null &&
        !(
          Array.isArray(value) &&
          value.length === 2 &&
          slot(value[0], 35) &&
          slot(value[1], 8)
        )
      )
        return "move needs two integers, [inventory 0–35, hotbar 0–8].";
    } else {
      if (control.name === "slot" && value === null) continue;
      if (
        typeof value !== "number" ||
        value < control.min ||
        value > control.max ||
        (control.type === "integer" && !Number.isInteger(value))
      )
        return `${key} needs ${control.type === "integer" ? "an integer" : "a number"} from ${control.min} to ${control.max}.`;
    }
  }
  if (action.attack && action.use)
    return "Choose attack or use. They cannot both be true.";
  return null;
}

export const trainingExample = `import json
from sdk import Practice, freeze, metric

game = Practice()
gain = 0.5

def save():
    freeze(json.dumps({"gain": gain}).encode())

save()  # The server can take time to start.
frame = game.reset(scenario=0, seed=7)
for step in range(100):
    me = frame["observations"][0]
    if not all(frame["alive"]):
        break
    if any(e["type"] == "player" for e in me["visible"]):
        gain = min(1.0, gain + 0.01)
        save()
    metric(step=step, gain=gain)
    frame = game.step({"yaw": 10 * gain}, {"strafe": 0.5})`;

export const inferenceExample = `import json
from pathlib import Path
from sdk import serve

gain = json.loads(Path("/model").read_bytes())["gain"]

def policy(obs):
    seen = any(e["type"] == "player" for e in obs["visible"])
    if not seen:
        return {"yaw": 10 * gain}
    return {"forward": 1, "attack": obs["self"]["cooldown"] > 0.92}

serve(policy)  # Prints READY, echoes tick and flushes each line.`;

export const smokeExample = `import json
from pathlib import Path
import compete

# Use the unmodified starter with a sample gain and strafe direction.
compete.gain = 0.5
compete.direction = 1
obs = json.loads(Path("observation.json").read_text())
action = compete.policy(obs)
print(json.dumps({**action, "tick": obs["tick"]}))`;

export const manifestExample = `name: Kestrel
version: "1.0"
protocol: v1
image: "ghcr.io/your-team/kestrel@sha256:<64 lowercase hex digits>"
training: [python, -u, train.py]
inference: [python, -u, compete.py]`;
