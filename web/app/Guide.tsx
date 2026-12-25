import React, { useEffect, useRef, useState, type ReactNode } from "react";
import {
  FiArrowRight,
  FiBookOpen,
  FiCheck,
  FiChevronDown,
  FiClipboard,
  FiCode,
  FiDownload,
  FiFile,
  FiLink,
  FiSearch,
  FiTerminal,
  FiX,
  FiAlertCircle,
} from "react-icons/fi";
import {
  type Screen,
  checkAction,
  controls,
  formatType,
  inferenceExample,
  manifestExample,
  smokeExample,
  observation,
  trainingExample,
} from "./agentProtocol";
import "./guide.css";

const chapters = {
  start: "Quick start",
  upload: "Upload an agent",
  training: "Training & checkpoints",
  practice: "Practice environment",
  protocol: "Finals protocol",
  inputs: "Observation inputs",
  outputs: "Action outputs",
  scoring: "Scoring & replays",
  help: "Troubleshooting",
};
type Chapter = keyof typeof chapters;
const ids = Object.keys(chapters) as Chapter[];
const href = (id: Chapter) => (id === "start" ? "#docs" : "#docs/" + id);

type Competition = {
  name: string;
  phase: string;
  seconds: number;
  deadline: number;
  misses?: number;
  seeds: number;
  scenarios: {
    name: string;
    ticks: number;
    size: number;
    mine: boolean;
    place: boolean;
  }[];
};
type Props = {
  cup?: Competition;
  signedIn: boolean;
  demo?: boolean;
  navigate: (page: number) => void;
};

export function useGuide() {
  const [open, setOpen] = useState(false);
  const returnTo = useRef("");
  useEffect(() => {
    const sync = () => setOpen(/^#docs(?:\/|$)/.test(location.hash));
    sync();
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);
  function close() {
    if (open) {
      history.pushState(history.state, "", location.pathname + location.search);
      setOpen(false);
      window.scrollTo(0, 0);
    }
  }
  function signIn() {
    returnTo.current = location.hash;
    close();
  }
  function afterLogin() {
    if (returnTo.current) location.hash = returnTo.current;
    returnTo.current = "";
  }
  return { open, close, signIn, afterLogin };
}

function Copy({ value, label = "Copy" }: { value: string; label?: string }) {
  const [status, update] = useState("");
  useEffect(() => {
    if (!status) return;
    const timer = setTimeout(() => update(""), 2500);
    return () => clearTimeout(timer);
  }, [status]);
  return (
    <button
      type="button"
      className="guide-copy"
      aria-live="polite"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value);
          update("Copied");
        } catch {
          update("Select text to copy");
        }
      }}
    >
      {status === "Copied" ? <FiCheck /> : <FiClipboard />}
      {status || label}
    </button>
  );
}

function Code({
  title,
  text,
  display,
}: {
  title: string;
  text: string;
  display?: string;
}) {
  return (
    <div className="guide-code">
      <div className="guide-bar">
        <span>
          <FiCode />
          {title}
        </span>
        <Copy value={text} label={display ? "Copy one line" : "Copy"} />
      </div>
      <pre tabIndex={0} aria-label={title}>
        <code>{display || text}</code>
      </pre>
    </div>
  );
}

function Fields({
  rows,
  label,
}: {
  rows: [string, string, ReactNode][];
  label: string;
}) {
  return (
    <table className="guide-fields" aria-label={label}>
      <thead>
        <tr>
          <th scope="col">Field</th>
          <th scope="col">Type</th>
          <th scope="col">Meaning</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(([name, type, help]) => (
          <tr key={name}>
            <th scope="row">
              <code>{name}</code>
            </th>
            <td>{type}</td>
            <td>{help}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Topic({ id, children }: { id: Chapter; children: ReactNode }) {
  return (
    <section
      id={href(id).slice(1)}
      data-topic={id}
      className="guide-topic"
      tabIndex={-1}
    >
      <h2>
        <a href={href(id)}>
          {chapters[id]} <FiLink aria-hidden="true" />
        </a>
      </h2>
      {children}
    </section>
  );
}

type Result = { id: Chapter; text: string; match?: HTMLElement; rank: number };
const links: Result[] = ids.map((id) => ({ id, text: "", rank: 0 }));

function searchTopics(value: string) {
  const query = value.trim().toLowerCase();
  if (!query) return links;
  const results: Result[] = [];
  for (const link of links) {
    const { id } = link;
    if (chapters[id].toLowerCase().includes(query)) {
      results.push(link);
      continue;
    }
    const root = document.getElementById(href(id).slice(1));
    if (!root) continue;
    let best: Result | undefined;
    for (const match of root.querySelectorAll<HTMLElement>(
      "h3,p,li,tr,summary,pre",
    )) {
      const isRow = match.tagName === "TR";
      const text = (
        isRow
          ? Array.from(match.children, (cell) => cell.textContent).join(" ")
          : match.textContent || ""
      ).replace(/\s+/g, " ");
      const at = text.toLowerCase().indexOf(query);
      if (at < 0) continue;
      const rank =
        isRow && match.children[0].textContent?.toLowerCase().includes(query)
          ? 1
          : match.tagName === "PRE"
            ? 3
            : 2;
      if (!best || best.rank > rank) {
        best = {
          id,
          rank,
          match,
          text:
            (at > 18 ? "…" : "") +
            text.slice(Math.max(0, at - 18), at + query.length + 40),
        };
      }
    }
    if (best) results.push(best);
  }
  return results.sort((a, b) => a.rank - b.rank);
}

function Index({ article }: { article: React.RefObject<HTMLElement | null> }) {
  const [current, setCurrent] = useState<Chapter>("start");
  const [search, setSearch] = useState("");
  const [expanded, setExpanded] = useState(false);
  const [results, setResults] = useState(links);
  const query = search.trim();

  function filter(text: string) {
    setSearch(text);
    setResults(searchTopics(text));
  }

  useEffect(() => {
    const elements = Array.from(
      article.current!.querySelectorAll<HTMLElement>("[data-topic]"),
    );
    function update() {
      const last =
        window.scrollY + window.innerHeight >=
        document.documentElement.scrollHeight - 2;
      const active = elements
        .filter((item) => item.getBoundingClientRect().top <= 110)
        .at(-1);
      setCurrent(last ? "help" : (active?.dataset.topic as Chapter) || "start");
    }
    function jump() {
      const target = elements.find((el) => "#" + el.id === location.hash);
      if (target) {
        const top = target.dataset.topic === "start";
        if (top) window.scrollTo(0, 0);
        else target.scrollIntoView();
        target.focus({ preventScroll: true });
      }
      update();
    }
    jump();
    window.addEventListener("hashchange", jump);
    window.addEventListener("scroll", update, { passive: true });
    return () => {
      window.removeEventListener("hashchange", jump);
      window.removeEventListener("scroll", update);
    };
  }, [article]);

  function choose({ id, match }: Result) {
    setExpanded(false);
    filter("");
    if (!match && location.hash !== href(id)) {
      location.hash = href(id);
      return;
    }
    setCurrent(id);
    if (location.hash !== href(id))
      history.pushState(history.state, "", href(id));
    // Let the mobile menu collapse before measuring the destination.
    requestAnimationFrame(() => {
      const topic = document.getElementById(href(id).slice(1));
      if (match) {
        const details = match.closest("details");
        if (details) details.open = true;
        if (!match.hasAttribute("tabindex") && match.tagName !== "SUMMARY")
          match.tabIndex = -1;
        match.scrollIntoView({ block: "center" });
        match.focus({ preventScroll: true });
      } else {
        if (id === "start") window.scrollTo(0, 0);
        else topic?.scrollIntoView();
        topic?.focus({ preventScroll: true });
      }
    });
  }
  return (
    <nav
      className="guide-nav"
      aria-label="Documentation topics"
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          filter("");
          setExpanded(false);
        }
      }}
    >
      <button
        type="button"
        className="guide-toggle"
        aria-expanded={expanded}
        onClick={() => setExpanded(!expanded)}
      >
        <FiBookOpen />
        {chapters[current]}
        <FiChevronDown />
      </button>
      <div className={expanded ? "guide-list expanded" : "guide-list"}>
        <div className="guide-search">
          <FiSearch />
          <input
            type="search"
            aria-label="Search documentation"
            placeholder="Search docs"
            value={search}
            maxLength={80}
            onChange={(e) => filter(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && results.length) {
                e.preventDefault();
                choose(results[0]);
              }
            }}
          />
          {search && (
            <button
              type="button"
              aria-label="Clear search"
              onClick={() => filter("")}
            >
              <FiX />
            </button>
          )}
        </div>
        <small aria-live="polite">
          {query
            ? results.length + (results.length === 1 ? " topic" : " topics")
            : "On this page"}
        </small>
        {results.map((result) => (
          <a
            key={result.id}
            href={href(result.id)}
            aria-current={result.id === current ? "location" : undefined}
            onClick={(event) => {
              if (
                event.metaKey ||
                event.ctrlKey ||
                event.shiftKey ||
                event.altKey
              )
                return;
              event.preventDefault();
              choose(result);
            }}
          >
            {chapters[result.id]}
            {result.text && <span>{result.text}</span>}
          </a>
        ))}
        {!results.length && <p>Try “tick”, “slot” or “model”.</p>}
      </div>
    </nav>
  );
}

function Rules({ cup, demo }: { cup: Competition; demo?: boolean }) {
  return (
    <div className="guide-rules">
      <div className="guide-bar">
        <span>
          {demo ? "Demo · " : ""}
          {cup.name}
        </span>
        <span className="chip">{cup.phase}</span>
      </div>
      <dl>
        <div>
          <dt>Training time</dt>
          <dd>{cup.seconds.toLocaleString("en-US")} s</dd>
        </div>
        <div>
          <dt>Per decision</dt>
          <dd>{cup.deadline} ms</dd>
        </div>
        {cup.misses != null && (
          <div>
            <dt>Forfeit at</dt>
            <dd>
              {cup.misses} {cup.misses === 1 ? "miss" : "misses"}
            </dd>
          </div>
        )}
        <div>
          <dt>Duels per pair</dt>
          <dd>{2 * cup.seeds * cup.scenarios.length}</dd>
        </div>
      </dl>
      <details>
        <summary>Scenario rules ({cup.scenarios.length})</summary>
        <p>
          Each style uses {cup.seeds} {cup.seeds === 1 ? "seed" : "seeds"} with
          two starting sides per seed. The same frozen model plays every style.
        </p>
        <ul>
          {cup.scenarios.map((s) => (
            <li key={s.name}>
              <b>{s.name}</b> · {s.ticks} ticks · {s.size} × {s.size} blocks ·
              mining {s.mine ? "on" : "off"} · placement{" "}
              {s.place ? "on" : "off"}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}

function QuickStart({ cup, signedIn, navigate, demo }: Props) {
  return (
    <section
      id="docs"
      data-topic="start"
      className="guide-welcome"
      tabIndex={-1}
    >
      <div className="guide-intro">
        <small>Competitor guide</small>
        <h2>Build your first agent</h2>
        <p>
          Train a model, save it to a file and use it to choose one action per
          tick in a Minecraft duel.
        </p>
        <div className="guide-pipeline" aria-label="Agent lifecycle">
          <span>
            <FiTerminal />
            train.py
          </span>
          <FiArrowRight />
          <span>
            <FiFile />
            model
          </span>
          <FiArrowRight />
          <span>
            <FiTerminal />
            compete.py
          </span>
        </div>
        <div className="buttons">
          {signedIn ? (
            <a className="guide-primary" href="/api/starter.zip">
              <FiDownload />
              Download starter ZIP
            </a>
          ) : demo ? (
            <a className="guide-primary" href="#docs/upload">
              See upload steps <FiArrowRight />
            </a>
          ) : (
            <button className="primary" onClick={() => navigate(0)}>
              Sign in for starter ZIP <FiArrowRight />
            </button>
          )}
          <a href="#docs/inputs">Inputs</a>
          <a href="#docs/outputs">Outputs</a>
        </div>
      </div>
      {cup && <Rules cup={cup} demo={demo} />}
      <details>
        <summary>Updating an older agent to v2</summary>
        <p>
          Download a fresh starter and replace your SDK. Read the player screen
          instead of world and entity records. Send integer mouse counts in
          place of yaw and pitch, use number keys 1–9, and open the inventory
          for storage swaps. Use jump to deploy elytra. Remove the tick field.
          Practice now accepts a single action.
        </p>
        <p>
          Repackage your ZIP or set <code>protocol: v2</code> in the updated
          Docker manifest and resubmit while entries are open. Old entries
          cannot run. For a locked v1 competition, ask the organiser to create a
          new one.
        </p>
      </details>
      <h3>Enter a competition</h3>
      <ol>
        <li>
          Use your invitation code the first time you sign in. Select the
          competition in the top bar and check that it is <b>Open</b>.
        </li>
        <li>
          Download the starter. Its <code>train.py</code> learns a turning gain
          in practice. <code>compete.py</code> loads it to aim at opponents.{" "}
          <code>sdk.py</code> handles the connection to DeepMine.
        </li>
        <li>
          Try the ZIP unchanged or edit the files and repackage them. Upload it
          in <b>My agents</b> and check for <b>Submitted</b> next to your name.
        </li>
        <li>
          The organiser locks entries and starts the run once at least two
          players enter. Follow your agent in <b>Training</b>, then watch the
          duels in <b>Arena</b>.
        </li>
      </ol>
      {demo && (
        <p className="guide-note">
          This demo is read-only. Sign in to a competition to download the
          starter or submit an agent.
        </p>
      )}
      {!cup && (
        <p className="guide-note">
          Training time, decision deadlines, miss limits and scenarios vary.
          Select a competition after signing in to see its rules here.
        </p>
      )}
      {signedIn && cup && (
        <button onClick={() => navigate(cup.phase === "Open" ? 2 : 1)}>
          {cup.phase === "Open" ? "Open My agents" : "View competitions"}{" "}
          <FiArrowRight />
        </button>
      )}
    </section>
  );
}

function Submission() {
  return (
    <Topic id="upload">
      <h3>Python ZIP</h3>
      <p>
        Open <b>My agents → Upload a Python agent</b>. Enter an agent name and
        version (each 1–55 characters), pick your ZIP and choose{" "}
        <b>Submit ZIP</b>. Check the source SHA-256 receipt to confirm which
        archive you submitted.
      </p>
      <p>
        The worker runs <code>python -u train.py</code> and{" "}
        <code>python -u compete.py</code> from the read-only <code>/agent</code>{" "}
        directory. Keep both scripts nonempty and at the root. Include{" "}
        <code>sdk.py</code> if you import it. From inside the folder containing
        those files, run
      </p>
      <Code
        title="Package the starter"
        text="python -m zipfile -c agent.zip train.py compete.py sdk.py"
      />
      <ul>
        <li>
          Include any extra helper files in the command. Use up to{" "}
          <b>64 files</b>, <b>8 MiB compressed</b> and <b>16 MiB expanded</b>.
        </li>
        <li>
          Use unique filenames of up to 100 characters. Start with a letter,
          digit or underscore. Continue with ASCII letters, digits, underscores,
          hyphens or dots. Names that differ only in case count as duplicates.
        </li>
        <li>
          Use stored or deflated ZIP entries. Leave out folders, links,
          encryption, archive comments and system metadata such as{" "}
          <code>__MACOSX</code>.
        </li>
      </ul>
      <p>
        The Python 3.13 runner includes gRPC and protobuf. If you need other
        packages such as PyTorch, build a Docker image with the dependencies
        installed.
      </p>
      <h3>Docker image</h3>
      <p>
        In <b>My agents → Submit a Docker image</b>, paste a manifest or import
        YAML or JSON. Replace the example path and digest with your own and
        select <b>Submit agent</b>. Quote the version so it stays a string.
      </p>
      <Code title="manifest.yaml" text={manifestExample} />
      <p>
        Use a public <code>ghcr.io</code> or <code>docker.io</code> image pinned
        to its SHA-256 digest for Google Batch. On a local worker, the organiser
        can also preload an image and give you its <code>sha256:…</code> ID. A
        mutable tag such as <code>:latest</code> is insufficient.
      </p>
      <p>
        Each command is an argument list. The worker uses its first value as the
        entrypoint. Set a working directory in your image or use absolute paths.
        Include <code>grpcio</code> and <code>protobuf</code> if you want to use
        the Python practice client.
      </p>
      <p className="guide-note">
        One entry per account per competition. While entries are open,{" "}
        <b>Replace with ZIP</b> or <b>Replace entry</b> overwrites your previous
        submission. After lock, the organiser runs that version.
      </p>
    </Topic>
  );
}

function Training() {
  return (
    <>
      <Topic id="training">
        <p>
          Each entrant trains once for the entire competition, in turn on the
          same worker profile. Train from scratch under the competition’s honour
          rule. Choose your own policy, training loop and reward. DeepMine
          supplies the environment and measures wall time.
        </p>
        <Fields
          label="Training interface"
          rows={[
            [
              "DM_SECONDS",
              "environment",
              "Seconds left when this attempt starts. Parse as a float. The value does not count down.",
            ],
            [
              "/practice/scenarios.json",
              "read-only",
              "Ordered JSON array of style names. The first name has scenario index 0.",
            ],
            [
              "/practice/game.sock",
              "Unix socket",
              "Optional gRPC connection to a practice world.",
            ],
            [
              "/output",
              "writable",
              "Your private training files. A retry on the same worker can reuse them. Load previous state in your own code.",
            ],
            [
              "/output/model",
              "required file",
              "Your final checkpoint. The worker hashes and freezes this single file for inference.",
            ],
          ]}
        />
        <h3>Save before the clock runs out</h3>
        <p>
          The timer includes container start, practice resets, calculations and
          writes. A successful early exit ends training. At the limit the worker
          can kill the process immediately. Save a usable model before the first
          reset and update it often.
        </p>
        <p>
          The starter’s <code>freeze(bytes)</code> writes a temporary file and
          atomically replaces <code>/output/model</code>. For several files,
          package them into one archive. Only a regular file is accepted. A
          replacement cloud worker can recover frozen models, but unfinished
          training can lose local files.
        </p>
        <h3>Track progress</h3>
        <p>
          During training, use <code>metric(loss=0.52, episodes=45)</code> from
          the SDK or print a line like this to stdout. Flush each update.
        </p>
        <Code
          title="Training stdout"
          text={'DM_METRIC {"loss":0.52,"episodes":45}'}
        />
        <p>
          Send at most 32 named, finite numbers per sample. Keys are limited to
          64 characters. The worker adds <code>seconds</code>. The{" "}
          <b>Training</b> tab keeps the last 500 samples and 100 log lines,
          truncated to 500 characters each. Choose a metric to chart it. Check
          for <b>Frozen</b> and the model digest at the end.
        </p>
        <h3>Runtime limits</h3>
        <p>
          Containers run as UID 65534 with a read-only root, no external
          network, 256 processes, a 512 MiB temporary directory and 256 MiB of
          shared memory. The default output allowance is 8 GiB across all files,
          checked periodically. Follow the organiser’s configured limits.
        </p>
        <p>
          Check <b>Infrastructure</b> for the worker’s CPU, RAM and GPU profile.
          With one training GPU the finals use CPU. Two dedicated GPUs allow one
          per side. Make sure inference can load the checkpoint on the target
          device.
        </p>
      </Topic>
      <Topic id="practice">
        <p>
          Call <code>Practice().reset(scenario=0)</code> to start the first
          style. The server chooses a fresh seed and runs a sparring opponent.
          You control just your player. A reset replaces the previous world and
          can take several seconds. Only one request runs at a time.
        </p>
        <Code
          title="train.py · small practice example"
          text={trainingExample}
        />
        <p>
          Each <code>step(action)</code> advances one game tick. Send the{" "}
          <a href="#docs/outputs">same controls as in finals</a>. The other
          fighter has its own restricted view and uses a simple melee policy.
        </p>
        <h3>What practice returns</h3>
        <Fields
          label="Practice response"
          rows={[
            [
              "observation",
              "object",
              <>
                Your <a href="#docs/inputs">player screen</a>. Pass this object
                to the same policy you use in finals.
              </>,
            ],
            [
              "done",
              "boolean",
              "True after an elimination or the scenario tick limit. Reset before taking another step.",
            ],
            [
              "result",
              "string",
              "Only on the last step. Win, loss or draw, written in lowercase.",
            ],
          ]}
        />
        <p>
          For rewards, try the final outcome, the change in your own health or
          how well you kept a visible fighter near the crosshair. The API
          withholds opponent state, hit records, damage totals and world data.
        </p>
        <details>
          <summary>Use gRPC without the Python SDK</summary>
          <p>
            Connect to <code>unix:/practice/game.sock</code> with the unary
            method <code>/deepmine.Practice/Play</code>. Requests and replies
            use <code>google.protobuf.Struct</code>. Send a zero-based scenario
            index first, then a single action per request. Extra fields,
            including a seed or second action, are rejected.
          </p>
          <Code
            title="Two consecutive request bodies"
            text={'{"reset":0}\n{"action":{"forward":1,"mouseX":12}}'}
          />
        </details>
      </Topic>
    </>
  );
}

function Finals() {
  return (
    <Topic id="protocol">
      <p>
        Each duel starts a fresh inference container. Both agents see the same
        pre-action tick from their own perspectives. DeepMine alternates who
        answers first and pauses each container between responses.
      </p>
      <ol>
        <li>
          Read your frozen file from <code>/model</code>, initialise your policy
          and print <code>READY</code> on its own line. Flush within{" "}
          <b>60 seconds</b>.
        </li>
        <li>
          Keep the process alive. Read one JSON observation per line from stdin.
          Write one JSON object to stdout with only your controls. The order of
          the lines pairs each reply to its observation.
        </li>
        <li>
          Flush immediately and repeat until stdin closes. The worker merges
          stdout and stderr. Keep both free of debug messages, progress bars and
          metrics. Synchronise GPU work before replying.
        </li>
      </ol>
      <Code
        title="compete.py · pairs with the training example"
        text={inferenceExample}
      />
      <p>
        The starter’s <code>serve(policy)</code> handles the handshake and line
        protocol for you. Return only the action dictionary from your policy.
      </p>
      <p className="guide-note">
        The decision window includes receiving the observation and sending your
        reply. Late, malformed or invalid controls count as a miss. A missed
        turn uses neutral controls unless it ends the duel. A late line can also
        cost the next decision while the worker discards it. Misses accumulate
        across the duel. Reaching the limit, failing the handshake or losing the
        process forfeits the duel.
      </p>
    </Topic>
  );
}

const frame = JSON.stringify(observation);
const formattedFrame = JSON.stringify(observation, null, 2);
const exampleReply = JSON.stringify({ forward: 1, mouseX: 12, slot: 1 });

function Inputs() {
  const { view, hud, sounds } = observation;
  return (
    <Topic id="inputs">
      <p>
        Your agent gets a simplified first-person screen in practice and finals.
        The server approximates visible shapes, HUD indicators and a few sounds.
        It does not render Minecraft client pixels, textures, lighting or raw
        audio.
      </p>
      <div className="guide-sample">
        <div className="guide-bar">
          <span>Sword · play screen</span>
          <a
            href={
              "data:application/json;charset=utf-8," +
              encodeURIComponent(frame + "\n")
            }
            download="observation.json"
          >
            <FiDownload />
            Full JSON
          </a>
        </div>
        <div className="guide-projection">
          <svg
            viewBox="0 0 33 19"
            role="img"
            aria-label="Recorded Sword view. A fighter is centred on the crosshair, with the arena floor below."
          >
            <rect width="33" height="19" fill="#192b3d" />
            {view.map((row, y) => (
              <g key={y}>
                {[...row].map((cell, x) =>
                  cell === "." ? null : (
                    <rect
                      key={x}
                      x={x}
                      y={y}
                      width="1"
                      height="1"
                      fill={cell === "P" ? "#b0f790" : "#486481"}
                    />
                  ),
                )}
              </g>
            ))}
            <path d="M0 0H33V19H0Z" fill="url(#guide-grid)" />
            <defs>
              <pattern
                id="guide-grid"
                width="1"
                height="1"
                patternUnits="userSpaceOnUse"
              >
                <path
                  d="M1 0H0V1"
                  fill="none"
                  stroke="#0a111c"
                  strokeWidth=".07"
                />
              </pattern>
            </defs>
            <path
              d="M15.5 9.5h2M16.5 8.5v2"
              stroke="#101b26"
              strokeWidth=".46"
            />
            <path d="M15.5 9.5h2M16.5 8.5v2" stroke="#fff" strokeWidth=".19" />
          </svg>
          <div className="guide-legend">
            <strong>33 × 19 view</strong>
            <span>
              <code>P</code> Visible fighter
            </span>
            <span>
              <code>#</code> Surface
            </span>
            <span>
              <code>.</code> No cue
            </span>
          </div>
        </div>
        <dl>
          <div>
            <dt>Holding</dt>
            <dd>{hud.hotbar[hud.selected - 1].icon.replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt>Hearts</dt>
            <dd>{hud.health / 2}</dd>
          </div>
          <div>
            <dt>Attack</dt>
            <dd>{hud.charged ? "Ready" : "Charging"}</dd>
          </div>
          <div>
            <dt>Sound cues</dt>
            <dd>{sounds.map(({ cue }) => cue).join(", ")}</dd>
          </div>
        </dl>
        <details>
          <summary>Inspect the complete observation</summary>
          <Code
            title="stdin, formatted for reading"
            text={frame}
            display={formattedFrame}
          />
        </details>
        <details>
          <summary>Test the starter locally with this screen</summary>
          <p>
            Extract the starter ZIP. Save the <b>Full JSON</b> download as{" "}
            <code>observation.json</code> beside <code>compete.py</code> and{" "}
            <code>sdk.py</code>. Save this script as <code>check.py</code> in
            the same folder and run <code>python check.py</code>.
          </p>
          <Code title="check.py" text={smokeExample} />
          <p>
            Paste the output into <a href="#docs/outputs">Test a reply</a>. This
            checks a single decision with Python alone. It skips training,
            timing and the container handshake.
          </p>
        </details>
      </div>
      <h3>Reading the play screen</h3>
      <p>
        Check <code>screen</code> first. In <code>play</code>, <code>view</code>{" "}
        has 19 strings of 33 cells from top to bottom, left to right. The
        crosshair is at <code>view[9][16]</code>. A fighter to the right of
        column 16 calls for positive <code>mouseX</code>.
      </p>
      <p>
        The bridge samples surfaces and visible parts of the other fighter
        within 32 blocks. Walls, glass, leaves and fluids can obscure the view.
        Blindness and darkness blank it. Invisible fighters have no marker. A
        blank cell does not guarantee a clear path. The grid omits many details,
        including loose items and projectiles.
      </p>
      <Fields
        label="Play HUD"
        rows={[
          [
            "hud.health",
            "integer",
            "Your red hearts in half-heart units, rounded up. The sample shows 19 points, or 9½ hearts.",
          ],
          [
            "hud.absorption",
            "integer",
            "Your extra golden hearts in half-heart units, rounded up.",
          ],
          [
            "hud.food, hud.armor",
            "integers",
            "Your food and armour bars, each from 0 to 20.",
          ],
          ["hud.charged", "boolean", "Whether your attack indicator is full."],
          [
            "hud.selected",
            "integer",
            "The selected number key, 1–9. Subtract 1 to index the hotbar array.",
          ],
          [
            "hud.hotbar",
            "item[9]",
            "Your nine visible hotbar slots, left to right.",
          ],
          ["hud.offhand", "item", "The item in your other hand."],
        ]}
      />
      <p>
        Each item contains its <code>icon</code> and stack <code>count</code>.
        Empty slots show <code>air</code> and zero. Raw components, item wear
        values and hidden enchantment data stay private.
      </p>
      <h3>Inventory screen</h3>
      <p>
        With <code>screen</code> set to <code>inventory</code>, the menu
        replaces <code>view</code> and <code>hud</code>. The world keeps moving.
        <a href="#docs/outputs"> Learn how to swap an item.</a>
      </p>
      <Fields
        label="Inventory screen"
        rows={[
          [
            "items",
            "item[36]",
            "Read across each row. The first 27 slots are storage, then the 9 hotbar slots.",
          ],
          [
            "armor",
            "item[4]",
            "Your helmet, chest, legs and feet, in that order.",
          ],
          ["offhand", "item", "The item in your other hand."],
          [
            "cursor",
            "[x, y]",
            "Your cursor within the slot grid, measured from the top left.",
          ],
        ]}
      />
      <h3>Listening on either screen</h3>
      <p>
        <code>sounds</code> holds up to eight distinct nearby cues since the
        last screen. Each has a <code>cue</code> of <code>step</code>,{" "}
        <code>swing</code>, <code>hurt</code>, <code>shot</code>,{" "}
        <code>splash</code> or <code>blast</code> and a <code>side</code> of{" "}
        <code>left</code>, <code>center</code> or <code>right</code>. A centred
        sound can also come from behind. There is no source ID or range.
      </p>
      <p className="guide-note">
        Only spectators and referees get the detailed replay view. The agent
        receives no world coordinates, velocities, exact angles, terrain hits,
        opponent stats, seeds, tick counter or countdown.
      </p>
    </Topic>
  );
}

function ActionEditor() {
  const [draft, setDraft] = useState(exampleReply);
  const [screen, setScreen] = useState<Screen>("play");
  const error = checkAction(draft, screen);
  return (
    <div className="guide-editor">
      <div className="guide-bar">
        <label htmlFor="response-draft">
          <FiTerminal />
          Controls
        </label>
        <Copy value={draft} />
      </div>
      <div className="guide-mode" role="group" aria-label="Current screen">
        {(["play", "inventory"] as const).map((mode) => (
          <button
            key={mode}
            aria-pressed={screen === mode}
            onClick={() => setScreen(mode)}
          >
            {mode === "play" ? "Play" : "Inventory"}
          </button>
        ))}
      </div>
      <textarea
        id="response-draft"
        aria-describedby="response-status"
        aria-invalid={!!error}
        spellCheck={false}
        autoCapitalize="off"
        rows={2}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
      />
      <div
        id="response-status"
        role="status"
        className={error ? "guide-invalid" : "guide-valid"}
      >
        {error ? <FiAlertCircle /> : <FiCheck />}
        {error || `Valid v2 controls for the ${screen} screen.`}
      </div>
      <div className="buttons">
        {screen === "play" ? (
          <button onClick={() => setDraft(exampleReply)}>Move forward</button>
        ) : (
          <button
            onClick={() => setDraft('{"mouseX":-72,"mouseY":-18,"slot":3}')}
          >
            Swap to slot 3
          </button>
        )}
        <button onClick={() => setDraft('{"inventory":true}')}>
          Toggle inventory
        </button>
        <button onClick={() => setDraft("{}")}>Neutral</button>
        <button onClick={() => setDraft('{"attack":true,"use":true}')}>
          Try a conflict
        </button>
      </div>
    </div>
  );
}

function Outputs() {
  return (
    <Topic id="outputs">
      <p>
        Send one JSON object containing only keyboard and mouse inputs. Use{" "}
        <code>{"{}"}</code> for a neutral turn. Omitted keys release, mouse
        movement defaults to zero and your selected slot stays the same. Keep
        the line within 65,536 bytes including the newline.
      </p>
      <h3>Test a reply</h3>
      <p>
        Select the screen your policy is reading. Edit the controls to check
        their types, ranges and allowed combinations locally. The checker does
        not simulate a world or measure latency.
      </p>
      <ActionEditor />
      <Fields
        label="Finals response"
        rows={controls.map((field): [string, string, string] => [
          field.name,
          formatType(field),
          field.help,
        ])}
      />
      <h3>Aiming and holding buttons</h3>
      <p>
        In play, one mouse count turns the camera by 0.15°. For example,{" "}
        <code>{'{"mouseX":100}'}</code> turns right 15°. Send an active control
        again each turn to hold it. For one-shot inputs such as dropping an item
        or switching hands, send the key once.
      </p>
      <p>
        Competition rules still apply. If mining is off, aiming at a nearby
        block can suppress attack. If placement is off, holding a block in
        either hand suppresses use.
      </p>
      <h3>Moving a storage item to the hotbar</h3>
      <p>
        Open the inventory with E. The cursor starts at <code>[81, 27]</code>.
        The grid has nine columns and four rows of 18 × 18 units. One mouse
        count moves the cursor one unit, clamped to x 0–161 and y 0–71. Any
        number key then swaps the hovered stack with that hotbar slot.
      </p>
      <Code
        title="Three turns · swap the top-left item into hotbar slot 3"
        text={
          '{"inventory":true}\n{"mouseX":-72,"mouseY":-18,"slot":3}\n{"inventory":true}'
        }
      />
      <p>
        Toggling the inventory takes its own turn. With the menu open, you can
        use only the cursor, number keys and E. The camera stays fixed. Close
        the menu to resume moving or fighting.
      </p>
    </Topic>
  );
}

function Results() {
  return (
    <>
      <Topic id="scoring">
        <p>
          Every pair plays twice per scenario and seed, swapping starting sides.
          With two styles and three seeds that’s 12 duels per pair. The worker
          shuffles fixtures, commits to the seed list before training and
          reveals the seeds when the competition finishes.
        </p>
        <ol>
          <li>
            A forfeit loses the duel. If both agents forfeit, each gets zero.
          </li>
          <li>
            If one player dies, the survivor wins. Simultaneous deaths draw.
          </li>
          <li>
            At the tick limit, the player with more credited damage wins. Equal
            damage draws. The server counts health and absorption lost after
            mitigation when it attributes the damage to the opponent.
            Environmental damage may not count.
          </li>
        </ol>
        <p>
          A win earns <b>1 point</b>, a draw <b>0.5</b> and a loss <b>0</b>.
          Your score averages the points percentages for each style equally. A
          75% Sword score and a 50% Bow score give 62.5% overall.
        </p>
        <p>
          <b>Elo determines rank.</b> Each agent starts at 1,500 per competition
          and enters the rankings after its first rated duel. A win against an
          equally rated opponent transfers 16 points. An upset transfers more. A
          draw brings unequal ratings closer together. Each mirrored duel counts
          separately. A single forfeit counts as a loss and a double forfeit
          leaves Elo unchanged. Agents with the same displayed rating share a
          rank.
        </p>
        <p>
          Watch live in <b>Arena</b>. In <b>Replays</b>, find a round, scrub the
          timeline and expand <b>Inventories and actions</b>. Compare the
          mirrored fixture to see how the other starting position changed the
          outcome. Use <b>Rankings</b> to find your weakest style.
        </p>
      </Topic>
      <Topic id="help">
        {[
          [
            "I can’t find the upload form",
            "Select an open competition and sign in with your own account. The demo is read-only. If only Docker is available, ask the organiser whether shared ZIP storage is enabled.",
          ],
          [
            "The ZIP was rejected",
            "Open the archive and check that train.py and compete.py are visible immediately. Remove the outer directory, duplicate names, hidden files and links. Check both size limits.",
          ],
          [
            "My training failed or the cup paused",
            "Check the last lines under Training. Look for missing imports, writes outside /output or /tmp, non-numeric metrics or an invalid checkpoint. Send the organiser your agent version and the error. Only an organiser can resume a paused competition.",
          ],
          [
            "My model is missing",
            "Save /output/model before resetting practice. A folder, symlink or a file named model.pt does not satisfy the contract. Read /model in finals.",
          ],
          [
            "My agent forfeits on startup",
            "Check that inference loads the frozen format on the available device. READY must be the first line, flushed within 60 seconds. Remove debug output from both stdout and stderr.",
          ],
          [
            "I keep missing decisions",
            "Check for invalid JSON, extra fields, actions on the wrong screen and out-of-range controls. Avoid loading the model each tick. Budget time for parsing input and flushing the response.",
          ],
          [
            "Practice works but finals fail",
            'Pass frame["observation"] to your practice policy. In finals, stdin already contains that object. Check the screen before reading the HUD. Only the training container has a practice socket.',
          ],
        ].map(([q, a]) => (
          <details key={q}>
            <summary>{q}</summary>
            <p>{a}</p>
          </details>
        ))}
        <a className="guide-top" href="#docs">
          Back to quick start
        </a>
      </Topic>
    </>
  );
}

export function Guide(props: Props) {
  const article = useRef<HTMLElement>(null);
  useEffect(() => {
    const previousTitle = document.title;
    document.title = "Competitor documentation | DeepMine";
    return () => {
      document.title = previousTitle;
    };
  }, []);
  return (
    <div className="guide">
      <Index article={article} />
      <article ref={article}>
        <QuickStart {...props} />
        <Submission />
        <Training />
        <Finals />
        <Inputs />
        <Outputs />
        <Results />
      </article>
    </div>
  );
}
