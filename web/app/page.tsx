"use client";
import React, { useState as state, useEffect, useMemo } from "react";
import {
  FiBookOpen,
  FiGrid,
  FiBox,
  FiActivity,
  FiLayers,
  FiMonitor,
  FiAward,
  FiServer,
  FiPlus,
  FiSettings,
  FiLogOut,
  FiPlay,
  FiChevronRight,
  FiDownload,
  FiFlag,
  FiFilm,
  FiArrowRight,
  FiCopy,
} from "react-icons/fi";
import { parse, stringify } from "yaml";
import { Rating, RatingTrend, standings } from "./Elo";
import { Guide, useGuide } from "./Guide";
import { Inventory } from "./Inventory";
import { World, skyline } from "./World";

const tabs = [
  "Overview",
  "Competitions",
  "My agents",
  "Training",
  "Scenarios",
  "Arena",
  "Replays",
  "Rankings",
  "Infrastructure",
  "Settings",
  "Documentation",
];
const docsTab = tabs.length - 1;
const icons = [
  FiGrid,
  FiFlag,
  FiBox,
  FiActivity,
  FiLayers,
  FiMonitor,
  FiFilm,
  FiAward,
  FiServer,
  FiSettings,
  FiBookOpen,
];
const landscape = skyline();
const staticTour =
  typeof document !== "undefined" &&
  document.documentElement.hasAttribute("data-tour");

async function sample(name: string) {
  const response = await fetch("/" + name + ".json");
  if (!response.ok) throw Error("Could not load the sample tournament");
  return response.json();
}
const list = (x: any): any[] => Object.values(x || {});
const duration = (s: number) =>
  s >= 3600
    ? (s / 3600).toFixed(1) + " h"
    : s >= 60
      ? Math.floor(s / 60) + "m " + Math.floor(s % 60) + "s"
      : Math.floor(s) + "s";
const label = (s: string) => s.replaceAll("_", " ");
function saveFile(s: any, name: string) {
  let a = document.createElement("a");
  a.download = name + ".yaml";
  a.href = URL.createObjectURL(new Blob([stringify(s)]));
  a.click();
  URL.revokeObjectURL(a.href);
}
async function api(url: string, data?: any) {
  const r = await fetch(
    "/api/" + url,
    data === undefined
      ? { cache: "no-store" }
      : {
          method: "POST",
          headers: {
            "Content-Type":
              data instanceof File ? "application/zip" : "application/json",
            "X-DeepMine": "1",
          },
          body: data instanceof File ? data : JSON.stringify(data),
        },
  );
  const payload = await r.json();
  if (!r.ok)
    throw Error(
      typeof payload.detail === "string"
        ? payload.detail
        : JSON.stringify(payload.detail),
    );
  return payload;
}
function Logo() {
  return (
    <div className="logo">
      <FiBox /> DeepMine
    </div>
  );
}
function Field({ title, value, set, type = "text", ...rest }: any) {
  return (
    <label>
      {title}
      <input
        type={type}
        value={value ?? ""}
        onChange={(e) =>
          set(type === "number" ? Number(e.target.value) : e.target.value)
        }
        {...rest}
      />
    </label>
  );
}
function Picks({ options, value, set }: any) {
  return (
    <select value={value} onChange={(e) => set(e.target.value)}>
      {options.map((o: string) => (
        <option key={o} value={o}>
          {label(o)}
        </option>
      ))}
    </select>
  );
}
function Head({ title, children }: any) {
  return (
    <div className="between">
      <h2>{title}</h2>
      {children}
    </div>
  );
}
function Chip({ children }: any) {
  return <span className="chip">{children}</span>;
}
function Table({ rows, headers, className }: any) {
  return (
    <div className="scroll">
      <table className={className}>
        <thead>
          <tr>
            {headers.map((h: string) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row: any, i: number) => (
            <tr key={i}>
              {row.map((v: any, j: number) => (
                <td key={j} data-label={className && headers[j]}>
                  {v}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <p>No results yet.</p>}
    </div>
  );
}
function Rankings({ cup, full = false }: any) {
  const scores = standings(cup);
  return (
    <section className="standings">
      <Head title="Standings">
        <Chip>
          {scores.length} {scores.length === 1 ? "entrant" : "entrants"}
        </Chip>
      </Head>
      <Table
        className="leaderboard"
        headers={[
          "Rank",
          "Agent",
          "Elo",
          ...(full ? ["Trend"] : []),
          "W / D / L",
          "Score",
          "Damage",
        ]}
        rows={scores.map((r) => [
          r.rank ? "#" + r.rank : <span title="Unranked">—</span>,
          <b className="ranked-agent">
            {cup.entries[r.name].name} <small>{r.name}</small>
          </b>,
          <Rating row={r} />,
          ...(full ? [<RatingTrend history={r.eloHistory} />] : []),
          [r.wins, r.draws, r.losses].join(" / "),
          r.score.toFixed(1) + "%",
          r.damage.toFixed(1),
        ])}
      />
      {scores.length > 0 && !scores[0].rank && (
        <p>Agents enter the rankings after their first rated duel.</p>
      )}
      {full && (
        <details>
          <summary>How Elo works</summary>
          <p>
            Each agent starts at 1,500 in this competition. Beat an equally
            rated opponent to gain 16 points. Beating a stronger opponent earns
            more. A draw moves unequal ratings closer together. Each duel counts
            separately, including forfeits, unless both agents forfeit. Equal
            displayed ratings share a rank.
          </p>
          <p>
            The signed number shows the last rated duel’s change. The trend
            covers up to 12 duels. Score averages the points percentages across
            styles and has no effect on rank.
          </p>
        </details>
      )}
      {full &&
        (["styles", "against"] as const).map((k) => (
          <React.Fragment key={k}>
            <h3>{k === "styles" ? "Style breakdown" : "Head to head"}</h3>
            <Table
              headers={[
                "Entrant",
                k === "styles" ? "Style" : "Opponent",
                "Points earned",
              ]}
              rows={scores.flatMap((r) =>
                Object.keys(r[k]).map((n) => [
                  r.name,
                  n,
                  r[k][n].toFixed(2) + "%",
                ]),
              )}
            />
          </React.Fragment>
        ))}
    </section>
  );
}

function Studio({ data, action }: any) {
  const [s, set] = state<any>(data.scenarios[0]),
    [template, setTemplate] = state(0),
    [slot, pick] = state("0"),
    [catalog, items] = state<string[]>([]),
    [yaml, source] = state(""),
    [blocks, map] = state<any[]>([]);
  const edit = (key: string, value: any) => set({ ...s, [key]: value });
  useEffect(() => {
    if (!data.tour) api("catalog").then(items);
    else
      items(
        Array.from(
          new Set<string>(
            data.scenarios.flatMap((v: any) =>
              list(v.inventory).map((i) => i.id),
            ),
          ),
        ),
      );
  }, []);
  useEffect(() => {
    let dead = false;
    const t = setTimeout(
      () =>
        (staticTour
          ? sample("preview-" + data.scenarios.indexOf(s))
          : api("preview", s)
        )
          .then((b) => {
            if (!dead) map(b);
          })
          .catch(() => map([])),
      300,
    );
    return () => {
      dead = true;
      clearTimeout(t);
    };
  }, [s]);
  const it = { id: "", count: 1, enchantments: {}, ...s.inventory[slot] };
  const stacks = list(s.inventory).filter((i) => i.id);
  const totems = stacks.reduce(
    (total, stack) =>
      total + (stack.id === "totem_of_undying" ? (stack.count ?? 1) : 0),
    0,
  );
  const loadScenario = (scenario: any, index: number) => {
    set(scenario);
    setTemplate(index);
    pick("0");
    source("");
  };
  const item = (patch: any) =>
    edit("inventory", { ...s.inventory, [slot]: { ...it, ...patch } });
  const field = (k: string, title = k) => (
    <Field
      key={k}
      title={title}
      type={typeof s[k] === "number" ? "number" : "text"}
      value={s[k]}
      set={(v: any) => edit(k, v)}
    />
  );
  return (
    <>
      <div className="between">
        <select
          aria-label="Template"
          value={template}
          onChange={(e) =>
            loadScenario(data.scenarios[+e.target.value], +e.target.value)
          }
        >
          {template === -1 && (
            <option value={-1} disabled>
              Imported YAML
            </option>
          )}
          {data.scenarios.map((v: any, i: number) => (
            <option value={i} key={i}>
              {v.name}
            </option>
          ))}
        </select>
        <div className="buttons">
          {!staticTour && (
            <button onClick={() => source(stringify(s))}>Edit YAML</button>
          )}
          <button onClick={() => saveFile(s, s.name)}>
            <FiDownload /> Export
          </button>
          {data.admin && (
            <button
              className="primary"
              onClick={() => action("scenarios", s, "Saved as a new version")}
            >
              Save version
            </button>
          )}
        </div>
      </div>
      {yaml !== "" && (
        <section>
          <label>
            Import scenario
            <input
              type="file"
              accept=".yaml,.yml,.json"
              onChange={async (e) => {
                const f = e.target.files?.[0];
                if (f) source(await f.text());
              }}
            />
          </label>
          <textarea
            aria-label="Scenario YAML"
            value={yaml}
            onChange={(e) => source(e.target.value || " ")}
          />
          <button
            onClick={async () => {
              try {
                const parsed = parse(yaml);
                const result = await api("preview?normalize=true", parsed);
                // Older consoles return the terrain alone.
                const imported = Array.isArray(result)
                  ? { ...data.scenarios[0], ...parsed }
                  : result;
                const encoded = JSON.stringify(imported);
                loadScenario(
                  imported,
                  data.scenarios.findIndex(
                    (scene: any) => JSON.stringify(scene) === encoded,
                  ),
                );
              } catch (e) {
                alert(e);
              }
            }}
          >
            Apply YAML
          </button>{" "}
          <button onClick={() => source("")}>Cancel</button>
        </section>
      )}
      <div className="split">
        <section inert={staticTour}>
          <Head title="World settings" />
          <div className="fields">
            {field("name")}
            <label>
              Effects (JSON)
              <input
                key={JSON.stringify(s.effects)}
                defaultValue={JSON.stringify(s.effects)}
                onBlur={(e) => {
                  try {
                    edit("effects", JSON.parse(e.target.value));
                  } catch {
                    alert("Use a JSON object");
                  }
                }}
              />
            </label>
            <label>
              Terrain
              <Picks
                options={"plains forest islands towers canyon water ruins caves bridges nether end hills".split(
                  " ",
                )}
                value={s.terrain}
                set={(v: string) => edit("terrain", v)}
              />
            </label>
            {[
              "size",
              "distance",
              "elevation",
              "cover",
              "ticks",
              "health",
              "hunger",
              "time",
            ].map((k) => field(k))}
            {Object.entries({
              dimension: ["overworld", "the_nether", "the_end"],
              weather: ["clear", "rain", "thunder"],
              difficulty: ["easy", "normal", "hard"],
            }).map(([k, options]) => (
              <label key={k}>
                {k}
                <Picks
                  options={options}
                  value={s[k]}
                  set={(v: string) => edit(k, v)}
                />
              </label>
            ))}
          </div>
          <div className="buttons">
            {["regen", "place", "mine"].map((k) => (
              <label key={k}>
                <input
                  type="checkbox"
                  checked={s[k]}
                  onChange={() => edit(k, !s[k])}
                />
                {k}
              </label>
            ))}
          </div>
        </section>
        <section>
          <Head title="Spawn preview">
            <Chip>
              {s.size} × {s.size}
            </Chip>
          </Head>
          <div className="map">
            {blocks.length ? (
              <World
                blocks={blocks}
                cave={s.terrain === "caves"}
                arenaSize={s.size}
                players={[-1, 1].map((v) => ({
                  pos: [v * Math.floor(s.distance / 2) + 0.5, 101, 0.5],
                  yaw: v * 90,
                  main: s.inventory[0],
                  offhand: s.inventory.offhand,
                }))}
              />
            ) : (
              <p>Check scenario settings</p>
            )}
          </div>
          <p>Drag to orbit. Scroll to zoom.</p>
        </section>
      </div>
      <section className="loadout">
        <Head title="Loadout">
          <div className="buttons">
            {totems > 0 && (
              <Chip>
                {totems} {totems === 1 ? "totem" : "totems"}
              </Chip>
            )}
            <Chip>{stacks.length} / 41 slots filled</Chip>
          </div>
        </Head>
        <Inventory
          stacks={s.inventory}
          selected={slot}
          select={pick}
          change={staticTour ? undefined : (next) => edit("inventory", next)}
        >
          <div className="fields" inert={staticTour}>
            <Field
              title="Item ID"
              list="items"
              value={it.id}
              set={(id: string) => item({ id })}
            />
            <datalist id="items">
              {catalog.map((x) => (
                <option key={x}>{x}</option>
              ))}
            </datalist>
            <Field
              title="Count"
              type="number"
              min={1}
              max={99}
              value={it.count}
              set={(count: number) => item({ count })}
            />
            <Field
              title="Potion"
              value={it.potion || ""}
              set={(x: string) => item({ potion: x || null })}
            />
            <label>
              Enchantments (JSON)
              <textarea
                rows={2}
                spellCheck={false}
                key={slot + JSON.stringify(it.enchantments)}
                defaultValue={JSON.stringify(it.enchantments).replaceAll(
                  ",",
                  ", ",
                )}
                onBlur={(e) => {
                  if (e.target.value === e.target.defaultValue) return;
                  try {
                    const values = JSON.parse(e.target.value);
                    if (
                      !values ||
                      typeof values !== "object" ||
                      Array.isArray(values) ||
                      !Object.entries(values).every(
                        ([id, level]) =>
                          /^[a-z0-9_]{1,80}$/.test(id) &&
                          typeof level === "number" &&
                          Number.isInteger(level) &&
                          level >= 1 &&
                          level <= 255,
                      )
                    )
                      throw Error();
                    item({ enchantments: values });
                  } catch {
                    e.target.value = e.target.defaultValue;
                    alert(
                      'Enter enchantments as a JSON object, for example {"sharpness":5}.',
                    );
                  }
                }}
              />
            </label>
          </div>
          {!staticTour && (
            <button
              disabled={!s.inventory[slot]}
              onClick={() => {
                const v = { ...s.inventory };
                delete v[slot];
                edit("inventory", v);
              }}
            >
              Clear slot
            </button>
          )}
          <p>
            {staticTour
              ? "Select a slot to inspect its contents."
              : "Select a slot to edit it. Drag items to move or swap them."}
          </p>
        </Inventory>
      </section>
    </>
  );
}

function Watch({ cup, index, tour }: any) {
  const [frames, add] = state<any[]>([]),
    [t, seek] = state(0),
    [playing, play] = state(true),
    [speed, rate] = state(1),
    [follow, set] = state(-1),
    [error, fail] = state("");
  const f = cup.fixtures[index];
  const url = tour ? "tour/" + index : "cups/" + cup.id + "/replay/" + index;
  useEffect(() => {
    let dead = false,
      offset = 0,
      timeout: any;
    async function more() {
      try {
        let r = staticTour
          ? await sample("replay-" + index)
          : await api(url + "?offset=" + offset);
        if (dead) return;
        if (r.frames.length) {
          add((a) => a.concat(r.frames));
          offset = r.offset;
          fail("");
        }
        if (!tour && !r.done)
          timeout = setTimeout(more, r.frames.length ? 20 : 1200);
      } catch {
        if (!dead) {
          fail("Waiting for the first frame…");
          if (!("winner" in f)) timeout = setTimeout(more, 1500);
        }
      }
    }
    more();
    return () => {
      dead = true;
      clearTimeout(timeout);
    };
  }, [url]);
  useEffect(() => {
    if (!playing) return;
    let id = setInterval(
      () => seek((i) => Math.min(i + 1, Math.max(0, frames.length - 1))),
      50 / speed,
    );
    return () => clearInterval(id);
  }, [playing, speed, frames.length]);
  const frame = frames[t];
  const changes = useMemo(
    () => frames.flatMap((f, i) => (f.changes?.length ? [i] : [])),
    [frames],
  );
  const last = changes.filter((i) => i <= t).at(-1);
  const blocks = useMemo(() => {
    if (last === undefined) return frames[0]?.blocks || [];
    const m = new Map();
    for (const fr of frames.slice(0, last + 1))
      for (const [x, y, z, h, id] of fr.blocks || fr.changes || [])
        for (let a = y; a <= h; a++) {
          let k = [x, a, z].join();
          if (id === "air") m.delete(k);
          else m.set(k, [x, a, z, a, id]);
        }
    return Array.from(m.values());
  }, [last, frames[0]]);
  return (
    <section>
      <Head title={cup.scenarios[f.style].name + "  /  Round " + (index + 1)}>
        <Chip>Tick {t}</Chip>
      </Head>
      {cup.spectator && cup.live === index && (
        <p>
          Minecraft Java 26.4.1 - Connect to{" "}
          <code>{cup.spectator.address}</code>{" "}
          {cup.spectator.lobby ? (
            <>
              and use <code>/trigger watch</code> in the lobby.
            </>
          ) : (
            "on the worker or through an SSH tunnel."
          )}{" "}
          Approved players have {cup.spectator.wait}s to join before the duel.
        </p>
      )}
      {error}
      {frame && (
        <>
          <div className="between">
            {frame.players.map((p: any, i: number) => (
              <div key={i}>
                <b>{f.sides[i]}</b> · {p.health.toFixed(1)} HP · {p.main.id} ·{" "}
                {frame.damage[i].toFixed(1)} dealt
              </div>
            ))}
          </div>
          <div className="map big">
            <World
              blocks={blocks}
              cave={cup.scenarios[f.style].terrain === "caves"}
              arenaSize={cup.scenarios[f.style].size}
              players={frame.players}
              entities={frame.entities}
              follow={follow}
            />
          </div>
          <input
            aria-label="Timeline"
            type="range"
            min="0"
            max={frames.length - 1}
            value={t}
            onChange={(e) => {
              seek(+e.target.value);
              play(false);
            }}
          />
          <div className="buttons">
            <button
              onClick={() => {
                if (t === frames.length - 1) {
                  seek(0);
                  play(true);
                } else play(!playing);
              }}
            >
              {t === frames.length - 1 ? "Restart" : playing ? "Pause" : "Play"}
            </button>
            {[0.5, 1, 2, 4].map((x) => (
              <button
                className={x === speed ? "active" : ""}
                key={x}
                onClick={() => rate(x)}
              >
                {x}×
              </button>
            ))}
            <select value={follow} onChange={(e) => set(+e.target.value)}>
              <option value={-1}>Orbit camera</option>
              {f.sides.map((n: string, i: number) => (
                <option key={n} value={i}>
                  Follow {n}
                </option>
              ))}
            </select>
            {!tour && "winner" in f && (
              <a href={"/api/" + url + "?offset=-1"}>Download replay</a>
            )}
          </div>
          {frame.hits?.map((hit: any, i: number) => (
            <p key={i}>
              {f.sides[hit.target]} took {hit.amount.toFixed(1)} damage ·{" "}
              {hit.source}
            </p>
          ))}
          {f.misses && (
            <p>
              Missed decisions ·{" "}
              {f.sides
                .map((n: string, i: number) => n + " " + f.misses[i])
                .join(" / ")}
            </p>
          )}
          <details>
            <summary>Inventories and actions</summary>
            <pre>
              {JSON.stringify(
                { players: frame.players, actions: frame.actions },
                null,
                2,
              )}
            </pre>
          </details>
        </>
      )}
    </section>
  );
}

function Progress({ entry, cup }: any) {
  const [metric, choose] = state("");
  if (!entry) return <section>Submit an agent to track training.</section>;
  const rows = entry.metrics || [],
    keys = Array.from(
      new Set<string>(rows.flatMap((r: any) => Object.keys(r))),
    ).filter((k) => k !== "seconds");
  const k = metric || keys[0],
    series = rows.filter((r: any) => k in r).map((r: any) => r[k]),
    max = Math.max(...series),
    min = Math.min(...series);
  return (
    <section>
      <Head title={entry.name}>
        <Chip>{entry.status}</Chip>
      </Head>
      <p>
        {duration(entry.elapsed)} used · {duration(cup.seconds - entry.elapsed)}{" "}
        remaining
      </p>
      <progress value={entry.elapsed} max={cup.seconds} />
      {keys.length > 0 && (
        <>
          <Head title={k + " · " + series.at(-1)}>
            <Picks options={keys} value={k} set={choose} />
          </Head>
          <svg viewBox="0 0 640 150" width="100%">
            <polyline
              fill="none"
              stroke="#acf875"
              strokeWidth="2"
              points={series
                .map((v: number, i: number) =>
                  [
                    (i * 638) / Math.max(1, series.length - 1),
                    140 - (130 * (v - min)) / (max - min || 1),
                  ].join(),
                )
                .join(" ")}
            />
          </svg>
        </>
      )}
      {entry.hash && <p>Frozen SHA-256 · {entry.hash}</p>}
      <h3>Training log</h3>
      <pre>{entry.logs?.join("\n") || "No log lines yet"}</pre>
    </section>
  );
}
const example = stringify({
  name: "Kestrel",
  version: "2.0",
  image: "sha256:<64 hex characters>",
  training: ["python", "train.py"],
  inference: ["python", "compete.py"],
  protocol: "v2",
});
function Upload({ cup, entry, action }: any) {
  const [file, choose] = state<File>(),
    [busy, setBusy] = state(false);
  return (
    <section>
      <Head title="Upload a Python agent">
        <a href="/api/starter.zip">Download starter ZIP</a>
      </Head>
      <p>
        Include train.py and compete.py at the top level. Up to 8 MiB
        compressed, 16 MiB expanded. The starter uses Minecraft practice and
        needs time for the server to start. Use the{" "}
        <a href="#docs/inputs">v2 player screen</a> and{" "}
        <a href="#docs/outputs">keyboard and mouse controls</a>.
      </p>
      {entry && entry.protocol !== "v2" && (
        <p role="alert">
          This entry uses the old protocol. Update your agent and resubmit
          before the competition starts.
        </p>
      )}
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (!file || busy) return;
          const fields = new FormData(e.currentTarget);
          const query = new URLSearchParams({
            agent: String(fields.get("agent")),
            version: String(fields.get("version")),
          });
          setBusy(true);
          try {
            await action(
              "cups/" + cup.id + "/upload?" + query,
              file,
              "Agent uploaded",
            );
          } finally {
            setBusy(false);
          }
        }}
      >
        <div className="fields">
          <label>
            Agent name
            <input
              name="agent"
              required
              maxLength={55}
              defaultValue={entry?.name}
            />
          </label>
          <label>
            Version
            <input
              name="version"
              required
              maxLength={55}
              defaultValue={entry?.version || "1.0"}
            />
          </label>
          <label>
            Python ZIP
            <input
              type="file"
              accept=".zip"
              required
              onChange={(e) => choose(e.target.files?.[0])}
            />
          </label>
        </div>
        {file && file.size > 8388608 && <p>Choose a ZIP smaller than 8 MiB.</p>}
        <button
          className="primary"
          disabled={busy || !file || file.size > 8388608}
        >
          {busy ? "Uploading..." : entry ? "Replace with ZIP" : "Submit ZIP"}
        </button>
      </form>
      {entry?.archive && (
        <p>
          Source SHA-256{" "}
          <code style={{ overflowWrap: "anywhere" }}>{entry.archive}</code>
        </p>
      )}
    </section>
  );
}

function Batch({ cup, data, action }: any) {
  const [busy, setBusy] = state(false);
  const path = "cups/" + cup.id + "/batch";
  if (cup.cloud && cup.phase !== "Paused")
    return (
      <p>
        Google Batch <code>{cup.cloud.job}</code> ({cup.cloud.profile},{" "}
        {cup.cloud.minutes} min)
        {cup.tunnel && cup.phase !== "Finished" && (
          <span style={{ display: "block" }}>
            Operator tunnel <code>{cup.tunnel}</code>
          </span>
        )}
        {cup.phase !== "Finished" && (
          <button
            onClick={() =>
              action(path + "/status", {}, "", (s: string) =>
                alert("Batch job " + s.toLowerCase()),
              )
            }
          >
            Check job
          </button>
        )}
      </p>
    );
  if (
    !Object.keys(data.cloud || {}).length ||
    !(cup.phase === "Open" || (cup.phase === "Paused" && cup.cloud))
  )
    return null;
  return (
    <details>
      <summary>Run on Google Cloud</summary>
      <p>
        One temporary machine runs training and finals. The time limit includes
        startup and applies to the whole competition. Google charges for
        compute, storage and network usage.
      </p>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy) return;
          const fields = new FormData(e.currentTarget);
          const minutes = Number(fields.get("minutes")),
            profile = fields.get("profile");
          if (
            !confirm(
              "Lock entries and launch a paid " +
                profile +
                " job for up to " +
                minutes +
                " minutes?",
            )
          )
            return;
          setBusy(true);
          try {
            await action(
              path,
              {
                profile,
                minutes,
                viewers: String(fields.get("viewers") || "").replaceAll(
                  " ",
                  "",
                ),
                accept_eula: fields.has("eula"),
                approve_cost: fields.has("cost"),
              },
              "Batch job submitted",
            );
          } finally {
            setBusy(false);
          }
        }}
      >
        <div className="fields">
          <label>
            Hardware
            <select name="profile">
              {Object.entries(data.cloud)
                .filter(([k]) => !cup.cloud || k === cup.cloud.profile)
                .map(([k, m]: any) => (
                  <option key={k} value={k}>
                    {k === "cpu"
                      ? "CPU"
                      : k === "t4"
                        ? "T4 training, CPU finals"
                        : "Two T4 GPUs"}{" "}
                    ({m})
                  </option>
                ))}
            </select>
          </label>
          <label>
            Maximum minutes
            <input
              name="minutes"
              type="number"
              min={1}
              max={data.batchMinutes}
              required
              defaultValue={Math.min(30, data.batchMinutes)}
            />
          </label>
        </div>
        <p>
          <label>
            {cup.listed
              ? "Minecraft spectators (required)"
              : "Minecraft spectators (optional)"}
            <input
              name="viewers"
              required={!!cup.listed}
              maxLength={255}
              defaultValue={cup.cloud?.viewers || ""}
              placeholder="Comma-separated account names"
            />
          </label>
          {cup.listed ? (
            <>
              Listed finals give these players 90 seconds to join from the lobby
              at <code>{data.lobby}</code>. Only enter approved lobby names.
            </>
          ) : (
            "Allow 90 seconds per duel for joining. Requires operator SSH access through Google IAP. Leave blank for browser viewing only."
          )}
        </p>
        <p>
          <label>
            <input type="checkbox" name="eula" required /> I accept the{" "}
            <a
              target="_blank"
              rel="noreferrer"
              href="https://www.minecraft.net/en-us/eula"
            >
              Minecraft EULA
            </a>{" "}
            for this job.
          </label>
        </p>
        <p>
          <label>
            <input type="checkbox" name="cost" required /> I authorize Google
            Cloud charges for this run.
          </label>
        </p>
        <button disabled={busy || Object.keys(cup.entries).length < 2}>
          {busy ? "Submitting..." : "Launch paid job"}
        </button>
      </form>
    </details>
  );
}

export default function App() {
  const [data, load] = state<any>(),
    [tab, setTab] = state(0),
    [selected, select] = state(""),
    [notice, say] = state(""),
    [code, setCode] = state(""),
    [index, watch] = state(0),
    [manifest, write] = state(example),
    [query, search] = state(""),
    [form, edit] = state<any>({
      name: "",
      seconds: 180,
      seeds: 1,
      deadline: 50,
      misses: 20,
    }),
    [kits, toggle] = state<number[]>([0]);
  const guide = useGuide();
  const page = guide.open ? docsTab : tab;
  function go(next: number) {
    if (next === docsTab) {
      location.hash = "docs";
      window.scrollTo(0, 0);
      return;
    }
    guide.close();
    setTab(next);
  }
  const refresh = () =>
    (staticTour ? sample("state") : api("state"))
      .then(load)
      .catch(() => load(null));
  useEffect(() => {
    refresh();
  }, []);
  useEffect(() => {
    if (!data?.user || data.tour) return;
    if (data.pollSeconds) {
      const poll = () => {
        if (!document.hidden) refresh();
      };
      const timer = setInterval(poll, data.pollSeconds * 1000);
      document.addEventListener("visibilitychange", poll);
      return () => {
        clearInterval(timer);
        document.removeEventListener("visibilitychange", poll);
      };
    }
    const ws = new WebSocket(
      (location.protocol === "https:" ? "wss://" : "ws://") +
        location.host +
        "/api/events",
    );
    ws.onmessage = (e) => load(JSON.parse(e.data));
    const timer = setInterval(() => {
      if (ws.readyState !== 1) refresh();
    }, 4000);
    return () => {
      ws.close();
      clearInterval(timer);
    };
  }, [data?.user, data?.tour, data?.pollSeconds]);
  async function action(
    url: string,
    value: any,
    msg = "",
    done?: (v: any) => void,
  ) {
    try {
      let v = await api(url, value);
      await refresh();
      say(msg);
      done?.(v);
    } catch (e: any) {
      say(e.message);
    }
  }
  const note = notice && (
    <button className="note" onClick={() => say("")}>
      {notice} ×
    </button>
  );
  if (data === undefined) return <Logo />;
  if (!data && guide.open)
    return (
      <main className="guide-public">
        <header className="between">
          <Logo />
          <button onClick={guide.signIn}>
            Sign in <FiArrowRight />
          </button>
        </header>
        <div className="content">
          <div className="between">
            <h1>Documentation</h1>
            <span className="guide-version">Agent protocol v2</span>
          </div>
          <Guide signedIn={false} navigate={guide.signIn} />
        </div>
      </main>
    );
  if (!data && staticTour)
    return (
      <main>
        <p>Could not load the sample tournament.</p>
        <button onClick={refresh}>Try again</button>
      </main>
    );
  if (!data)
    return (
      <main className="login">
        <div className="art">
          <World blocks={landscape} hero />
        </div>
        <section>
          <Logo />
          <h1>Competition console</h1>
          <p>Sign in or use your invitation to join.</p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              action(
                "login",
                Object.fromEntries(new FormData(e.currentTarget)),
                "",
                guide.afterLogin,
              );
            }}
          >
            <label>
              Username
              <input required name="name" autoComplete="username" />
            </label>
            <label>
              Password
              <input
                type="password"
                name="password"
                required
                minLength={10}
                autoComplete="current-password"
              />
            </label>
            <label>
              Invitation or setup code
              <input name="invite" placeholder="First sign-in only" />
            </label>
            <button className="primary">
              Continue <FiArrowRight />
            </button>
            <button type="button" onClick={() => api("tour").then(load)}>
              Explore demo
            </button>
          </form>
          <a className="guide-access" href="#docs">
            <FiBookOpen />
            Competitor documentation
          </a>
          {note}
        </section>
      </main>
    );
  const cups = list(data.cups),
    cup = data.cups[selected] || cups.at(-1),
    entry = cup?.entries[data.user],
    fixtures: any[] = cup?.fixtures || [],
    finished = fixtures.filter((f) => "winner" in f),
    worker = data.worker,
    online = worker.lastSeen * 1000 > Date.now() - 17000;
  const replay = (i: number) => {
    watch(i);
    go(6);
  };
  const rounds = (
    <section>
      <Head title="Match history">
        <input
          type="search"
          placeholder="Filter rounds"
          value={query}
          onChange={(e) => search(e.target.value)}
        />
      </Head>
      <Table
        headers={["Round", "Style", "Duel", "Winner", "Result", "Replay"]}
        rows={fixtures.flatMap((f, i) => {
          const k = cup.scenarios[f.style].name;
          return "winner" in f &&
            (k + f.sides.join(" ")).toLowerCase().includes(query.toLowerCase())
            ? [
                [
                  i + 1,
                  k,
                  f.sides.join(" vs "),
                  f.forfeit?.length === 2
                    ? "No winner"
                    : f.sides[f.winner] || "Draw",
                  f.reason,
                  <button onClick={() => replay(i)}>
                    <FiPlay /> Watch
                  </button>,
                ],
              ]
            : [];
        })}
      />
    </section>
  );
  return (
    <div className="shell">
      <aside>
        <Logo />
        <nav>
          {tabs.map((tab, i) => {
            const Icon = icons[i];
            return (
              <React.Fragment key={tab}>
                {[0, 5, 8].includes(i) && (
                  <small>
                    {i === 0 ? "Workspace" : i === 5 ? "Competition" : "System"}
                  </small>
                )}
                <button
                  onClick={() => {
                    go(i);
                    say("");
                  }}
                  aria-current={i === page ? "page" : undefined}
                  className={i === page ? "active" : ""}
                >
                  <Icon />
                  {tab}
                </button>
              </React.Fragment>
            );
          })}
        </nav>
        <button
          onClick={() => {
            if (staticTour) window.location.reload();
            else if (data.tour) load(null);
            else action("logout", {});
            go(0);
            select("");
            setCode("");
            write(example);
          }}
        >
          <FiLogOut />
          {staticTour ? "Restart demo" : data.tour ? "Exit demo" : "Sign out"}
        </button>
      </aside>
      <main>
        <header className="between">
          <span>
            DeepMine <FiChevronRight /> {tabs[page]}
          </span>
          <div className="buttons">
            {cups.length > 0 && (
              <select
                aria-label="Competition"
                value={cup.id}
                onChange={(e) => {
                  select(e.target.value);
                  watch(0);
                }}
              >
                {cups.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            )}
            <span className="avatar">{data.user[0]}</span>
            {data.user}
          </div>
        </header>
        {data.tour && (
          <div className="banner">
            Read-only demo · Synthetic match and training data
          </div>
        )}
        <div className="content">
          <div className="between">
            <h1>{tabs[page]}</h1>
            {guide.open && (
              <span className="guide-version">Agent protocol v2</span>
            )}
            {(page === 2 || page === 3) && (
              <a
                className="guide-access"
                href={page === 2 ? "#docs/upload" : "#docs/training"}
              >
                <FiBookOpen />
                {page === 2 ? "Submission guide" : "Training guide"}
              </a>
            )}
            {data.admin && page === 0 && (
              <button className="primary" onClick={() => go(1)}>
                <FiPlus /> New competition
              </button>
            )}
          </div>
          {note}
          {guide.open && (
            <Guide
              cup={cup}
              signedIn={!data.tour}
              demo={data.tour}
              navigate={go}
            />
          )}
          {page === 0 && (
            <>
              <div className="hero">
                <div className="art">
                  <World blocks={landscape} hero />
                </div>
                <div className="copy">
                  <small>JAVA EDITION &nbsp; / &nbsp; 26.4.1</small>
                  <h1>{cup?.name || "Your first tournament"}</h1>
                  <p>
                    {cup
                      ? cup.phase +
                        "   ·   " +
                        cup.scenarios.map((s: any) => s.name).join(" / ")
                      : "Choose your kits, set a training budget and invite your opponents."}
                  </p>
                  <button
                    className="primary"
                    onClick={() =>
                      cup && finished.length
                        ? replay(fixtures.findLastIndex((f) => "winner" in f))
                        : go(cup ? 2 : 1)
                    }
                  >
                    {finished.length ? (
                      <>
                        <FiPlay /> Watch latest duel
                      </>
                    ) : cup ? (
                      "My submission"
                    ) : (
                      "Set up competition"
                    )}
                  </button>
                </div>
              </div>
              <div className="stats">
                {[
                  ["Entrants", list(cup?.entries).length],
                  ["Training budget", cup ? duration(cup.seconds) : "—"],
                  ["Styles available", data.scenarios.length],
                  ["Rounds played", finished.length + " / " + fixtures.length],
                ].map(([k, v]) => (
                  <section key={k}>
                    <small>{k}</small>
                    <h2>{v}</h2>
                  </section>
                ))}
              </div>
              {cup && <Rankings cup={cup} />}
              <section>
                <Head title="Scenario library">
                  <button onClick={() => go(4)}>
                    Open editor <FiArrowRight />
                  </button>
                </Head>
                <div className="buttons">
                  {data.scenarios.slice(0, 12).map((s: any) => (
                    <Chip key={s.name}>{s.name}</Chip>
                  ))}
                </div>
              </section>
            </>
          )}
          {!cup && [2, 3, 5, 6, 7].includes(page) && (
            <section>
              Once a competition is created, it will appear here.
            </section>
          )}
          {page === 1 && (
            <>
              {cups.map((c) => (
                <section key={c.id}>
                  <Head title={c.name}>
                    <Chip>{c.phase}</Chip>
                  </Head>
                  <p>{c.scenarios.map((s: any) => s.name).join(" · ")}</p>
                  <p>
                    {duration(c.seconds)} per entrant · {c.deadline} ms per
                    decision · {c.seeds} seeds per style
                  </p>
                  <p>
                    Entrants ·{" "}
                    {Object.keys(c.entries).join(", ") ||
                      "Waiting for submissions"}
                  </p>
                  {c.error && <p>{c.error}</p>}
                  {c.listed && <Chip>Listed in Minecraft</Chip>}
                  {data.admin && data.lobby && c.phase === "Open" && (
                    <button
                      onClick={() => {
                        if (
                          !c.listed &&
                          !confirm(
                            "Show the competition name and phase in the Minecraft lobby? Only named spectators can watch finals.",
                          )
                        )
                          return;
                        action(
                          "cups/" + c.id + "/listing",
                          { listed: !c.listed },
                          c.listed ? "Removed from lobby" : "Listed in lobby",
                        );
                      }}
                    >
                      {c.listed
                        ? "Remove from lobby"
                        : "List in Minecraft lobby"}
                    </button>
                  )}
                  {data.admin && <Batch cup={c} data={data} action={action} />}
                  <div className="buttons">
                    <button
                      onClick={() => {
                        select(c.id);
                        go(2);
                      }}
                    >
                      View entries
                    </button>
                    {data.admin &&
                      !c.cloud &&
                      !c.listed &&
                      ["Open", "Paused"].includes(c.phase) && (
                        <button
                          className="primary"
                          onClick={() => {
                            if (
                              confirm(
                                "Lock submissions and queue this competition?",
                              )
                            )
                              action("cups/" + c.id + "/start", {});
                          }}
                        >
                          {c.phase === "Open"
                            ? "Queue on own worker"
                            : "Resume"}
                        </button>
                      )}
                    <button
                      onClick={() =>
                        saveFile({ ...c, standings: standings(c) }, c.name)
                      }
                    >
                      Export manifest
                    </button>
                  </div>
                </section>
              ))}
              {data.admin && (
                <section>
                  <Head title="New competition" />
                  <div className="fields">
                    {Object.keys(form).map((k) => (
                      <Field
                        key={k}
                        title={
                          (
                            {
                              seconds: "Training seconds",
                              seeds: "Seeds per style",
                              deadline: "Decision window (ms)",
                              misses: "Forfeit after misses",
                            } as any
                          )[k] || k
                        }
                        value={form[k]}
                        type={k === "name" ? "text" : "number"}
                        set={(v: any) => edit({ ...form, [k]: v })}
                      />
                    ))}
                  </div>
                  <h3>Included styles</h3>
                  <div className="buttons">
                    {data.scenarios.map((s: any, i: number) => (
                      <button
                        key={i}
                        className={kits.includes(i) ? "active" : ""}
                        onClick={() =>
                          toggle(
                            kits.includes(i)
                              ? kits.filter((x) => x !== i)
                              : [...kits, i],
                          )
                        }
                      >
                        {s.name}
                      </button>
                    ))}
                  </div>
                  <button
                    className="primary"
                    onClick={() =>
                      action(
                        "cups",
                        {
                          ...form,
                          scenarios: kits.map((i) => data.scenarios[i]),
                        },
                        "Competition created",
                        select,
                      )
                    }
                  >
                    Create competition
                  </button>
                </section>
              )}
            </>
          )}
          {page === 2 && cup && (
            <>
              <section>
                <Head title="Entrants" />
                <Table
                  headers={["Owner", "Agent", "Version", "Status"]}
                  rows={Object.entries(cup.entries).map(([n, e]: any) => [
                    n,
                    e.name,
                    e.version,
                    e.status,
                  ])}
                />
              </section>
              {cup.phase === "Open" && data.uploads && (
                <Upload key={cup.id} cup={cup} entry={entry} action={action} />
              )}
              {cup.phase === "Open" && (
                <section>
                  <Head title="Submit a Docker image" />
                  <p>
                    Paste a manifest with an immutable image digest or import a
                    YAML file.
                  </p>
                  <input
                    type="file"
                    accept=".yaml,.yml,.json"
                    onChange={async (e) =>
                      write(await e.target.files![0].text())
                    }
                  />
                  <textarea
                    value={manifest}
                    onChange={(e) => write(e.target.value)}
                  />
                  <button
                    className="primary"
                    onClick={() => {
                      try {
                        action(
                          "cups/" + cup.id + "/entry",
                          parse(manifest),
                          "Agent submitted",
                        );
                      } catch (e) {
                        say(String(e));
                      }
                    }}
                  >
                    {entry ? "Replace entry" : "Submit agent"}
                  </button>
                </section>
              )}
            </>
          )}
          {page === 3 && cup && (
            <Progress key={cup.id} entry={entry} cup={cup} />
          )}
          {page === 4 && <Studio data={data} action={action} />}
          {page === 5 && data.lobby && (
            <section>
              <Head title="Minecraft lobby">
                <Chip>Java 26.4.1</Chip>
              </Head>
              <p>
                Join <code>{data.lobby}:25565</code> with an approved account.
                Use <code>/trigger schedule</code> to browse competitions or{" "}
                <code>/trigger watch</code> to enter a live final. Match access
                is by player name.
              </p>
              <button
                onClick={async () => {
                  try {
                    await navigator.clipboard.writeText(data.lobby + ":25565");
                    say("Lobby address copied");
                  } catch {
                    say("Copy the address above");
                  }
                }}
              >
                <FiCopy />
                Copy address
              </button>
            </section>
          )}
          {page === 5 &&
            cup &&
            (cup.live != null && cup.phase === "Finals" ? (
              <Watch
                cup={cup}
                key={cup.id + cup.live + cup.fixtures[cup.live].recording}
                index={cup.live}
              />
            ) : (
              <section>
                <Head title="No live duel" />
                <p>Live playback starts automatically when a final begins.</p>
                <button onClick={() => go(6)}>Browse replays</button>
              </section>
            ))}
          {page === 6 && cup && (
            <>
              {fixtures[index] && "winner" in fixtures[index] && (
                <Watch
                  cup={cup}
                  index={index}
                  key={cup.id + index}
                  tour={data.tour}
                />
              )}
              {rounds}
            </>
          )}
          {page === 7 && cup && <Rankings cup={cup} full />}
          {page === 8 && (
            <section>
              <Head title="Competition worker">
                <Chip>{online ? "Connected" : "Offline"}</Chip>
              </Head>
              <Table
                headers={["Resource", "Value"]}
                rows={Object.entries(worker)}
              />
              <h3>Run queue</h3>
              {cups.map((c) => (
                <p key={c.id}>
                  {c.name} · {c.phase}
                </p>
              ))}
            </section>
          )}
          {page === 9 && (
            <section>
              <Head title={data.user}>
                <Chip>{data.admin ? "Administrator" : "Competitor"}</Chip>
              </Head>
              {data.admin && (
                <>
                  <p>
                    Generate a single-use code and share it privately with your
                    competitor.
                  </p>
                  <button onClick={() => action("invite", {}, "", setCode)}>
                    Create invitation
                  </button>
                  {code && (
                    <button onClick={() => navigator.clipboard.writeText(code)}>
                      <FiCopy /> {code}
                    </button>
                  )}
                </>
              )}
            </section>
          )}
        </div>
      </main>
    </div>
  );
}
