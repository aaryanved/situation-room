import { useEffect, useMemo, useState } from "react";
import { fetchBootstrap, fetchCoverage, fetchSituation } from "./api";
import { confidenceLabel, percent } from "./format";
import { Minimap } from "./Minimap";
import type { Bootstrap, Coverage, Layers, Query, Situation } from "./types";

const LAYER_DEFAULTS: Layers = {
  plants: true,
  ourKills: true,
  theirKills: false,
  ourDeaths: false,
  ourUtility: true,
  theirUtility: false,
  aim: true,
  operator: true,
};

const LABELS: Record<string, string> = {
  any: "Any",
  pistol: "Pistol",
  eco: "Eco",
  force: "Force",
  "anti-eco": "Anti-eco",
  full: "Full",
  "man-down": "Man down",
  even: "Even",
  "man-up": "Man up",
  calm: "Calm",
  close: "Close",
  "must-win": "Must-win",
  "a-hit": "A hit",
  "b-hit": "B hit",
  "a-retake": "A retake",
  "b-retake": "B retake",
  mid: "Mid",
  attack: "Attack",
  defense: "Defense",
};

const FILTER_FIELDS: { key: keyof Pick<Query, "economy" | "numbers" | "pressure" | "pattern">; label: string }[] = [
  { key: "economy", label: "Economy" },
  { key: "numbers", label: "Numbers" },
  { key: "pressure", label: "Score pressure" },
  { key: "pattern", label: "Pattern" },
];

export function App() {
  const [boot, setBoot] = useState<Bootstrap | null>(null);
  const [query, setQuery] = useState<Query | null>(null);
  const [view, setView] = useState<Situation | null>(null);
  const [grid, setGrid] = useState<Coverage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [roundId, setRoundId] = useState<string | null>(null);
  const [layers, setLayers] = useState<Layers>(LAYER_DEFAULTS);

  useEffect(() => {
    fetchBootstrap()
      .then((payload) => {
        setBoot(payload);
        const preset = payload.presets.find((item) => item.id === payload.default_preset) ?? payload.presets[0];
        setQuery(preset?.query ?? null);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    if (!query) return;
    setRoundId(null);
    setError(null);
    fetchSituation(query)
      .then(setView)
      .catch((err: Error) => setError(err.message));
    fetchCoverage(query)
      .then(setGrid)
      .catch((err: Error) => setError(err.message));
  }, [query]);

  const team = boot?.teams.find((item) => item.id === query?.team_id) ?? null;

  const cellLookup = useMemo(() => {
    const map = new Map<string, number>();
    for (const cell of grid?.cells ?? []) map.set(`${cell.economy}:${cell.pattern}`, cell.n);
    return map;
  }, [grid]);

  if (!boot || !query) {
    return (
      <main className="shell">
        <p className="status">{error ?? "Opening the room…"}</p>
      </main>
    );
  }

  function update(partial: Partial<Query>) {
    setQuery((current) => (current ? { ...current, ...partial } : current));
  }

  function chooseTeam(teamId: string) {
    const next = boot?.teams.find((item) => item.id === teamId);
    if (!next || !query) return;
    const map = next.maps.some((item) => item.name === query.map) ? query.map : (next.maps[0]?.name ?? query.map);
    update({ team_id: teamId, map });
  }

  const level = view?.cohort.confidence ?? "weak";
  const shownRounds = roundId ? view?.rounds.filter((row) => row.round_id === roundId) : view?.rounds;

  return (
    <main className="shell">
      <header className="top">
        <div>
          <p className="eyebrow">Similar-round scouting</p>
          <h1>Situation Room</h1>
        </div>
        <p className="lede">
          Pick the round you are about to play. The map is only the rounds that match, and the badge says whether there are enough of them.
        </p>
      </header>

      {boot.provenance.synthetic && (
        <p className="banner" role="status">
          {boot.provenance.label}
        </p>
      )}
      {error && <p className="banner error">{error}</p>}

      <div className="presets">
        {boot.presets.map((preset) => {
          const active = sameQuery(preset.query, query);
          return (
            <button key={preset.id} type="button" className={active ? "preset active" : "preset"} aria-pressed={active} onClick={() => setQuery(preset.query)}>
              <strong>{preset.label}</strong>
              <span>{preset.detail}</span>
            </button>
          );
        })}
      </div>

      <section className="layout">
        <aside className="panel controls">
          <label>
            Opponent
            <select value={query.team_id} onChange={(event) => chooseTeam(event.target.value)}>
              {boot.teams.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name} ({item.rounds})
                </option>
              ))}
            </select>
          </label>
          <label>
            Map
            <select value={query.map} onChange={(event) => update({ map: event.target.value })}>
              {(team?.maps ?? []).map((item) => (
                <option key={item.name} value={item.name}>
                  {item.name}
                  {item.schematic ? "" : " · uncalibrated"}
                </option>
              ))}
            </select>
          </label>
          <div className="segmented" role="group" aria-label="Side">
            {boot.filters.side.map((side) => (
              <button key={side} type="button" aria-pressed={query.side === side} className={query.side === side ? "on" : ""} onClick={() => update({ side })}>
                {LABELS[side] ?? side}
              </button>
            ))}
          </div>

          {FILTER_FIELDS.map((field) => (
            <fieldset key={field.key}>
              <legend>{field.label}</legend>
              <div className="chips">
                {boot.filters[field.key].map((value) => (
                  <button
                    key={value}
                    type="button"
                    aria-pressed={query[field.key] === value}
                    className={query[field.key] === value ? "on" : ""}
                    onClick={() => update({ [field.key]: value })}
                  >
                    {LABELS[value] ?? value}
                  </button>
                ))}
              </div>
            </fieldset>
          ))}

        </aside>

        <section className="stage">
          <div className="stage-bar">
            <p className={`badge ${level}`}>
              <span>{confidenceLabel(level)}</span>
              <strong>n = {view?.cohort.n ?? 0}</strong>
            </p>
            {view?.cohort.wilson && (
              <p className="interval">
                {view.cohort.headline} {percent(view.cohort.rate)}
                <span>
                  {" "}
                  · 95% {percent(view.cohort.wilson.low)}–{percent(view.cohort.wilson.high)}
                </span>
              </p>
            )}
            {roundId && (
              <button type="button" className="texty" onClick={() => setRoundId(null)}>
                Show all {view?.cohort.n ?? 0} rounds
              </button>
            )}
          </div>
          {view?.cohort.wilson && <WilsonBar rate={view.cohort.rate} low={view.cohort.wilson.low} high={view.cohort.wilson.high} />}
          {view?.blocked && <p className="blocked">{view.blocked}</p>}
          {view?.cohort.caution && (
            <p className="caution" role="status">
              {view.cohort.caution}
            </p>
          )}
          <Minimap
            diagram={view?.diagram ?? null}
            points={view?.points ?? []}
            clusters={view?.clusters ?? []}
            layers={layers}
            weak={level === "weak"}
            roundId={roundId}
          />
          <p className="fine">{view?.diagram?.note}</p>
          <div className="layers">
            {(
              [
                ["plants", "Plants"],
                ["ourKills", "Our kills"],
                ["theirKills", "Their kills"],
                ["ourDeaths", "Our deaths"],
                ["ourUtility", "Our utility"],
                ["theirUtility", "Their utility"],
                ["aim", "Aim at cast"],
                ["operator", "Highlight Operator"],
              ] as const
            ).map(([key, label]) => (
              <label key={key} className="check">
                <input
                  type="checkbox"
                  checked={layers[key]}
                  onChange={() => setLayers((current) => ({ ...current, [key]: !current[key] }))}
                />
                {label}
              </label>
            ))}
          </div>
        </section>

        <aside className="panel read">
          <h2>{view?.cohort.headline ?? "Round win rate"}</h2>
          <p className="narrative" aria-live="polite">
            {view?.cohort.narrative}
          </p>
          <dl>
            <div>
              <dt>Operator kills</dt>
              <dd>{view?.operator_kills ?? 0}</dd>
            </div>
            <div>
              <dt>Roster in these rounds</dt>
              <dd>{view?.agents.length ? view.agents.map((agent) => `${agent.name} ${agent.rounds}`).join(" · ") : "—"}</dd>
            </div>
          </dl>
          <h3>Outside this filter</h3>
          <p className="fine">Nearest rounds on the same side and map. They are not in the rate above.</p>
          <ul className="neighbours">
            {(view?.neighbours ?? []).map((item) => (
              <li key={item.round_id}>
                <span>
                  R{item.round_number} vs {item.opponent}
                </span>
                <span>
                  {LABELS[item.economy] ?? item.economy} · {LABELS[item.pattern] ?? item.pattern}
                </span>
                <span>{item.distance.toFixed(2)}</span>
              </li>
            ))}
            {view && view.neighbours.length === 0 && <li className="empty">No neighbours outside this filter.</li>}
          </ul>
        </aside>
      </section>

      <section className="tape">
        <header>
          <h2>Sample sizes</h2>
          <p>
            {query.map} · {LABELS[query.side] ?? query.side}
            {grid ? ` · ${grid.other} unlabelled` : ""}
          </p>
        </header>
        <div className="tape-scroll">
          <table className="sizes">
            <thead>
              <tr>
                <th>Economy</th>
                {boot.filters.pattern
                  .filter((item) => item !== "any")
                  .map((pattern) => (
                    <th key={pattern}>{LABELS[pattern]}</th>
                  ))}
              </tr>
            </thead>
            <tbody>
              {boot.filters.economy
                .filter((item) => item !== "any")
                .map((economy) => (
                  <tr key={economy}>
                    <th>{LABELS[economy]}</th>
                    {boot.filters.pattern
                      .filter((item) => item !== "any")
                      .map((pattern) => {
                        const n = cellLookup.get(`${economy}:${pattern}`) ?? 0;
                        const selected = query.economy === economy && query.pattern === pattern;
                        return (
                          <td key={pattern}>
                            <button
                              type="button"
                              className={`cell ${n < 8 ? "thin" : ""} ${selected ? "on" : ""}`}
                              aria-label={`${LABELS[economy]} ${LABELS[pattern]}, ${n} rounds`}
                              onClick={() => update({ economy, pattern })}
                            >
                              {n}
                            </button>
                          </td>
                        );
                      })}
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="tape">
        <header>
          <h2>Matched rounds</h2>
          <p>{shownRounds?.length ?? 0} shown</p>
        </header>
        <div className="tape-scroll">
          <table>
            <thead>
              <tr>
                <th>Round</th>
                <th>Opponent</th>
                <th>Score</th>
                <th>Buy</th>
                <th>Numbers</th>
                <th>Pressure</th>
                <th>Result</th>
              </tr>
            </thead>
            <tbody>
              {(shownRounds ?? []).map((row) => (
                <tr key={row.round_id} className={roundId === row.round_id ? "on" : ""} onClick={() => setRoundId(row.round_id)}>
                  <td>R{row.round_number}</td>
                  <td>{row.opponent}</td>
                  <td>
                    {row.score_for}–{row.score_against}
                  </td>
                  <td>{LABELS[row.economy] ?? row.economy}</td>
                  <td>
                    {LABELS[row.numbers] ?? row.numbers} ({row.man_diff > 0 ? `+${row.man_diff}` : row.man_diff})
                  </td>
                  <td>{LABELS[row.pressure] ?? row.pressure}</td>
                  <td>{row.won == null ? "—" : row.won ? "Won" : "Lost"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <footer>
        <p>
          Situation Room is an unofficial fan tool. It is not affiliated with or endorsed by Riot Games, GRID, Cloud9, or JetBrains. Map drawings are original. Ability marks are cast position and aim, not landing spots. Agent and weapon names are shown as text from the feed.
        </p>
      </footer>
    </main>
  );
}

function WilsonBar({ rate, low, high }: { rate: number | null; low: number; high: number }) {
  const left = `${low * 100}%`;
  const width = `${Math.max(0, (high - low) * 100)}%`;
  const point = rate == null ? null : `${rate * 100}%`;
  return (
    <div className="wilson" aria-hidden="true">
      <span className="wilson-range" style={{ left, width }} />
      {point && <span className="wilson-point" style={{ left: point }} />}
    </div>
  );
}

function sameQuery(a: Query, b: Query): boolean {
  return (
    a.team_id === b.team_id &&
    a.map === b.map &&
    a.side === b.side &&
    a.economy === b.economy &&
    a.numbers === b.numbers &&
    a.pressure === b.pressure &&
    a.pattern === b.pattern
  );
}
