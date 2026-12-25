type Result = {
  sides: [string, string];
  winner?: 0 | 1 | null;
  forfeit?: number[];
};

type Standing = {
  name: string;
  elo: number;
  eloHistory: number[];
  rank: number | null;
  wins: number;
  draws: number;
  losses: number;
  damage: number;
  score: number;
  styles: Record<string, number>;
  against: Record<string, number>;
};

// Old demo exports and running consoles can still serve points-only snapshots.
// Use the server's rankings directly once it supplies Elo.
export function standings(cup: { standings: Standing[]; fixtures?: Result[] }) {
  if (!cup.standings.length || cup.standings[0].elo != null)
    return cup.standings;
  const rows = cup.standings.map((s) => ({
    ...s,
    elo: 1500,
    eloHistory: [1500],
  }));
  const byName = new Map(rows.map((r) => [r.name, r]));
  for (const f of cup.fixtures ?? []) {
    if (f.winner === undefined || f.forfeit?.length === 2) continue;
    const a = byName.get(f.sides[0])!;
    const b = byName.get(f.sides[1])!;
    const expected = 1 / (1 + 10 ** ((b.elo - a.elo) / 400));
    const change = 32 * ((f.winner === null ? 0.5 : 1 - f.winner) - expected);
    a.elo += change;
    b.elo -= change;
    for (const row of [a, b]) {
      row.eloHistory.push(Math.round(row.elo));
      if (row.eloHistory.length > 13) row.eloHistory.shift();
    }
  }
  for (const r of rows) r.elo = Math.round(r.elo);
  const unranked = (r: Standing) => Number(r.eloHistory.length === 1);
  rows.sort(
    (a, b) =>
      unranked(a) - unranked(b) || b.elo - a.elo || (a.name < b.name ? -1 : 1),
  );
  rows.forEach((r, i) => {
    r.rank = unranked(r)
      ? null
      : rows[i - 1]?.elo === r.elo
        ? rows[i - 1].rank
        : i + 1;
  });
  return rows;
}

export function Rating({ row }: { row: Standing }) {
  const previous = row.eloHistory.at(-2);
  const change = previous === undefined ? null : row.elo - previous;
  return (
    <span className="elo">
      <strong>{row.elo.toLocaleString("en-US")}</strong>
      {change !== null && (
        <span
          className={change > 0 ? "gain" : change < 0 ? "loss" : ""}
          title={"Last rated duel, from " + previous + " to " + row.elo}
        >
          {change > 0 ? "+" : ""}
          {change}
        </span>
      )}
    </span>
  );
}

export function RatingTrend({ history }: { history: number[] }) {
  if (history.length < 2) return "—";
  const min = Math.min(...history);
  const max = Math.max(...history);
  const y = (value: number) =>
    16 + (24 * ((max + min) / 2 - value)) / Math.max(max - min, 20);
  const points = history.map((v, i) =>
    [3 + (i * 106) / (history.length - 1), y(v)].join(","),
  );
  const latest = history[history.length - 1];
  const title = "Recent Elo " + history.join(" → ");
  return (
    <svg
      className="elo-trend"
      width="112"
      height="32"
      viewBox="0 0 112 32"
      role="img"
      aria-label={title}
    >
      <title>{title}</title>
      <path
        d={`M3 ${y(history[0])}h106`}
        stroke="#526070"
        strokeDasharray="3 3"
      />
      <g className={latest >= history[0] ? "gain" : "loss"}>
        <polyline
          points={points.join(" ")}
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinejoin="round"
        />
        <circle cx="109" cy={y(latest)} r="3" fill="currentColor" />
      </g>
    </svg>
  );
}
