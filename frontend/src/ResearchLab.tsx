import { useEffect, useRef, useState } from "react";

type Entrant = { id: string; name: string; stack: number; policy: string };
type Level = {
  hands: number;
  small_blind: number;
  big_blind: number;
  ante: number;
};
type Tournament = {
  id: string;
  name: string;
  status: string;
  completed_hands: number;
  live_players: number;
  total_chips: number;
  prize_pool: number;
  prizes_paid: number;
  unpaid_prizes: number;
  stacks: Record<string, number>;
  awards: Record<string, number>;
  winner: string | null;
  players?: Entrant[];
  tables: { id: string; players: string[]; button: string }[];
  level: Level;
  finishes: { player_id: string; place?: number; prize?: number }[];
  limitations: string[];
};
type Job = {
  id: string;
  status: string;
  completed_iterations: number;
  target_iterations: number;
  error: string | null;
  result?: {
    deep_cfr: { exploitability: number };
    classical_baseline: { exploitability: number };
  } | null;
};
type Reports = {
  "holdem-cfr"?: {
    iterations: number;
    information_sets: number;
    abstraction: { stack: number };
  };
  "recursive-belief"?: { training_examples: number; promoted: boolean };
  "adaptive-kuhn"?: { worst_case_value: number; max_worst_case_loss: number };
  river?: { exploitability: number; iterations: number };
  "deep-cfr"?: {
    deep_cfr: { exploitability: number; iterations: number };
    classical_baseline: { exploitability: number };
    policy_promotion: boolean;
  };
};
async function request<T>(path: string, body?: unknown): Promise<T> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 45000);
  try {
    const response = await fetch("/api" + path, {
      method: body === undefined ? "GET" : "POST",
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    });
    const data = await response.json();
    if (!response.ok)
      throw Error(
        typeof data.detail === "string"
          ? data.detail
          : "Check the tournament inputs and try again.",
      );
    return data as T;
  } finally {
    clearTimeout(timeout);
  }
}
function download(data: unknown, name: string) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
export default function ResearchLab({ onClose }: { onClose: () => void }) {
  const [tab, setTab] = useState("tournament"),
    [entrants, setEntrants] = useState<Entrant[]>(
      Array.from({ length: 6 }, (_, i) => ({
        id: crypto.randomUUID(),
        name: `Player ${i + 1}`,
        stack: 100,
        policy: i === 0 ? "icm" : "random",
      })),
    ),
    [seed, setSeed] = useState(42),
    [payout, setPayout] = useState("100, 60, 40"),
    [levels, setLevels] = useState<Level[]>([
      { hands: 5, small_blind: 1, big_blind: 2, ante: 0 },
      { hands: 5, small_blind: 5, big_blind: 10, ante: 1 },
      { hands: 5, small_blind: 25, big_blind: 50, ante: 5 },
      { hands: 1000, small_blind: 100, big_blind: 200, ante: 20 },
    ]),
    [current, setCurrent] = useState<Tournament | null>(null),
    [saved, setSaved] = useState<Tournament[]>([]),
    [reports, setReports] = useState<Reports>({}),
    [error, setError] = useState(""),
    [busy, setBusy] = useState("");
  const [job, setJob] = useState<Job | null>(null),
    [iterations, setIterations] = useState(20),
    [traversals, setTraversals] = useState(32),
    [epochs, setEpochs] = useState(100);
  const dialog = useRef<HTMLElement>(null),
    paused = useRef(false),
    file = useRef<HTMLInputElement>(null);
  useEffect(() => {
    void request<Job[]>("/research/jobs")
      .then((jobs) => setJob(jobs[0] ?? null))
      .catch((e) => setError(String(e)));
  }, []);
  useEffect(() => {
    if (!job || !["queued", "running"].includes(job.status)) return;
    const timer = setInterval(
      () =>
        void request<Job>("/research/jobs/" + job.id)
          .then(setJob)
          .catch((e) => setError(String(e))),
      750,
    );
    return () => clearInterval(timer);
  }, [job?.id, job?.status]);
  useEffect(() => {
    const prior = document.activeElement as HTMLElement;
    dialog.current?.focus();
    void request<Tournament[]>("/tournaments")
      .then(setSaved)
      .catch((e) => setError(String(e)));
    void request<Reports>("/research/reports")
      .then(setReports)
      .catch((e) => setError(String(e)));
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        paused.current = true;
        onClose();
      }
      if (e.key === "Tab") {
        const nodes = Array.from(
          dialog.current?.querySelectorAll<HTMLElement>(
            'button:not(:disabled),input:not(:disabled),select:not(:disabled),[tabindex="0"]',
          ) ?? [],
        );
        const first = nodes[0],
          last = nodes.at(-1);
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last?.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first?.focus();
        }
      }
    };
    document.addEventListener("keydown", key);
    return () => {
      paused.current = true;
      document.removeEventListener("keydown", key);
      prior?.focus();
    };
  }, [onClose]);
  async function task(label: string, fn: () => Promise<void>) {
    setError("");
    setBusy(label);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy("");
    }
  }
  async function advance(all = false) {
    if (!current) return;
    await task(all ? "Running tournament" : "Playing hand", async () => {
      paused.current = false;
      let next = current;
      for (let batch = 0; batch < (all ? 200 : 1); batch++) {
        if (next.status === "complete" || paused.current) break;
        next = await request<Tournament>(`/tournaments/${next.id}/advance`, {
          revision: next.completed_hands,
          hands: all ? 5 : 1,
        });
        setCurrent(next);
      }
      setSaved(await request<Tournament[]>("/tournaments"));
    });
  }
  const name = (id: string) =>
    current?.players?.find((p) => p.id === id)?.name ??
    entrants.find((p) => p.id === id)?.name ??
    id.slice(0, 12);
  return (
    <div className="modal-backdrop">
      <section
        className="modal lab-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="lab-title"
        tabIndex={-1}
        ref={dialog}
      >
        <div className="section-heading">
          <h2 id="lab-title">Simulation & research</h2>
          <button
            aria-label="Close research lab"
            onClick={() => {
              paused.current = true;
              onClose();
            }}
          >
            Close
          </button>
        </div>
        <div className="mode">
          <button
            aria-pressed={tab === "tournament"}
            onClick={() => setTab("tournament")}
          >
            Tournaments
          </button>
          <button
            aria-pressed={tab === "research"}
            onClick={() => setTab("research")}
          >
            Solver evidence
          </button>
        </div>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {tab === "research" ? (
          <div className="lab-reports">
            <h3>Measured small-game learning</h3>
            <p>
              These models have their own game and validation scope. A
              successful small-game experiment does not solve all of Hold’em.
            </p>
            {reports["deep-cfr"] && (
              <>
                <h4>Deep CFR · Kuhn poker</h4>
                <p>
                  {reports["deep-cfr"].deep_cfr.iterations} training iterations.
                  Exact exploitability:{" "}
                  <strong>
                    {reports["deep-cfr"].deep_cfr.exploitability.toFixed(6)}
                  </strong>{" "}
                  ante chips/hand. Classical CFR+ comparison:{" "}
                  {reports[
                    "deep-cfr"
                  ].classical_baseline.exploitability.toFixed(6)}
                  .
                </p>
                <p>
                  The neural model is{" "}
                  {reports["deep-cfr"].policy_promotion
                    ? "promoted"
                    : "experimental; the stronger classical model remains the baseline"}
                  . Public-belief value/search results include heldout and
                  out-of-distribution tests.
                </p>
              </>
            )}
            {reports.river && (
              <>
                <h4>Hold’em river abstraction</h4>
                <p>
                  {reports.river.iterations} iterations; exploitability{" "}
                  {reports.river.exploitability.toFixed(5)} chips/hand in the
                  selected betting abstraction. Use Advanced → Strategy engine
                  on a heads-up, zero-rake river.
                </p>
              </>
            )}
            {reports["holdem-cfr"] && (
              <>
                <h4>Experimental all-street Hold’em</h4>
                <p>
                  {reports["holdem-cfr"].iterations} iterations ·{" "}
                  {reports["holdem-cfr"].information_sets} information sets ·{" "}
                  {reports["holdem-cfr"].abstraction.stack}-chip starting
                  stacks. Covers preflop through river in a finite abstraction.
                  Sparse coverage, explicit unseen-state fallback, no
                  equilibrium certificate. Select the checkpoint in Advanced
                  mode only for a matching table.
                </p>
              </>
            )}
            {reports["recursive-belief"] && (
              <>
                <h4>Recursive belief learning · Kuhn</h4>
                <p>
                  {reports["recursive-belief"].training_examples} self-play
                  training examples; private conditional value learning and
                  recursive strategy search. Experimental; classical CFR remains
                  the baseline. This is not full Hold’em ReBeL.
                </p>
              </>
            )}
            {reports["adaptive-kuhn"] && (
              <>
                <h4>Measured adaptive response · Kuhn</h4>
                <p>
                  Separate heldout opponents; exact worst-case floor{" "}
                  {reports["adaptive-kuhn"].worst_case_value.toFixed(5)} ante
                  chips per hand, with at most{" "}
                  {reports["adaptive-kuhn"].max_worst_case_loss} ante-chip
                  deterioration versus the baseline. This guarantee applies only
                  to the tested Kuhn game.
                </p>
              </>
            )}
            <h4>Run a local neural experiment</h4>
            <p>
              Trains on Kuhn poker, saves a resumable checkpoint and measures
              exact exploitability. The baseline stays active.
            </p>
            <div className="lab-setup">
              <label className="field">
                Training iterations
                <input
                  aria-label="Neural iterations"
                  type="number"
                  min={1}
                  max={100}
                  value={iterations}
                  onChange={(e) => setIterations(Number(e.target.value))}
                />
              </label>
              <label className="field">
                Traversals per iteration
                <input
                  type="number"
                  min={10}
                  max={128}
                  value={traversals}
                  onChange={(e) => setTraversals(Number(e.target.value))}
                />
              </label>
              <label className="field">
                Training epochs
                <input
                  type="number"
                  min={20}
                  max={300}
                  value={epochs}
                  onChange={(e) => setEpochs(Number(e.target.value))}
                />
              </label>
            </div>
            <div className="lab-actions">
              <button
                disabled={
                  !!busy ||
                  job?.status === "running" ||
                  job?.status === "queued"
                }
                onClick={() =>
                  void task("Starting experiment", async () =>
                    setJob(
                      await request<Job>("/research/jobs", {
                        iterations,
                        traversals,
                        epochs,
                        seed,
                        belief_search: true,
                      }),
                    ),
                  )
                }
              >
                Train neural model
              </button>
              {job && ["running", "queued"].includes(job.status) && (
                <button
                  onClick={() =>
                    void request<Job>(
                      `/research/jobs/${job.id}/cancel`,
                      {},
                    ).then(setJob)
                  }
                >
                  Stop after this iteration
                </button>
              )}
              {job && ["interrupted", "cancelled"].includes(job.status) && (
                <button
                  disabled={!!busy}
                  onClick={() =>
                    void task("Resuming experiment", async () =>
                      setJob(
                        await request<Job>("/research/jobs", {
                          iterations,
                          traversals,
                          epochs,
                          seed,
                          resume_id: job.id,
                          belief_search: true,
                        }),
                      ),
                    )
                  }
                >
                  Resume checkpoint
                </button>
              )}
            </div>
            {job && (
              <p role="status">
                Experiment {job.status}: {job.completed_iterations}/
                {job.target_iterations} iterations. {job.error}
                {job.result &&
                  ` Exact exploitability ${job.result.deep_cfr.exploitability.toFixed(5)}; classical ${job.result.classical_baseline.exploitability.toFixed(5)}. No automatic promotion.`}
              </p>
            )}
            <button
              onClick={() => download(reports, "poker-research-evidence.json")}
            >
              Export measured reports
            </button>
          </div>
        ) : (
          <>
            <p className="hint">
              Local simulated tournaments carry stacks, rotate blinds, balance
              tables and pay prizes. ICM decisions are approximate; external
              play is disabled.
            </p>
            <div className="lab-setup">
              <label className="field">
                Entrants
                <input
                  aria-label="Tournament entrants"
                  type="number"
                  min={2}
                  max={36}
                  value={entrants.length}
                  disabled={!!busy}
                  onChange={(e) => {
                    const count = Math.max(
                      2,
                      Math.min(36, Number(e.target.value)),
                    );
                    setEntrants((old) =>
                      Array.from(
                        { length: count },
                        (_, i) =>
                          old[i] ?? {
                            id: crypto.randomUUID(),
                            name: `Player ${i + 1}`,
                            stack: 100,
                            policy: "random",
                          },
                      ),
                    );
                  }}
                />
              </label>
              <label className="field">
                Seed
                <input
                  type="number"
                  min={0}
                  value={seed}
                  onChange={(e) => setSeed(Number(e.target.value))}
                />
              </label>
              <label className="field">
                Prizes, first place onward
                <input
                  aria-label="Tournament prizes"
                  value={payout}
                  onChange={(e) => setPayout(e.target.value)}
                />
              </label>
            </div>
            <details>
              <summary>Edit entrants and policies</summary>
              <div className="lab-entrants">
                {entrants.map((p, i) => (
                  <div key={p.id}>
                    <input
                      aria-label={`Entrant ${i + 1} name`}
                      value={p.name}
                      onChange={(e) =>
                        setEntrants((a) =>
                          a.map((x, j) =>
                            j === i ? { ...x, name: e.target.value } : x,
                          ),
                        )
                      }
                    />
                    <input
                      aria-label={`Entrant ${i + 1} stack`}
                      type="number"
                      min={1}
                      value={p.stack}
                      onChange={(e) =>
                        setEntrants((a) =>
                          a.map((x, j) =>
                            j === i
                              ? { ...x, stack: Number(e.target.value) }
                              : x,
                          ),
                        )
                      }
                    />
                    <select
                      aria-label={`Entrant ${i + 1} policy`}
                      value={p.policy}
                      onChange={(e) =>
                        setEntrants((a) =>
                          a.map((x, j) =>
                            j === i ? { ...x, policy: e.target.value } : x,
                          ),
                        )
                      }
                    >
                      {[
                        "icm",
                        "random",
                        "passive",
                        "tight-aggressive",
                        "loose-aggressive",
                        "calling-station",
                        "bluff-heavy",
                        "overfolding",
                        "adaptive",
                      ].map((n) => (
                        <option key={n}>{n}</option>
                      ))}
                    </select>
                  </div>
                ))}
              </div>
            </details>
            <details>
              <summary>Edit blind schedule (completed table hands)</summary>
              {levels.map((level, i) => (
                <div className="lab-level" key={i}>
                  {(["hands", "small_blind", "big_blind", "ante"] as const).map(
                    (key) => (
                      <label className="field" key={key}>
                        {key.replaceAll("_", " ")}
                        <input
                          type="number"
                          min={key === "ante" ? 0 : 1}
                          value={level[key]}
                          onChange={(e) =>
                            setLevels((a) =>
                              a.map((x, j) =>
                                i === j
                                  ? { ...x, [key]: Number(e.target.value) }
                                  : x,
                              ),
                            )
                          }
                        />
                      </label>
                    ),
                  )}
                </div>
              ))}
            </details>
            <div className="lab-actions">
              <button
                className="primary"
                disabled={!!busy}
                onClick={() =>
                  void task("Creating", async () => {
                    const prizes = payout
                      .split(",")
                      .map((x) => Number(x.trim()));
                    const created = await request<Tournament>("/tournaments", {
                      name: "Local tournament",
                      seed,
                      players: entrants,
                      levels,
                      payouts: prizes,
                    });
                    setCurrent(created);
                    setSaved(await request<Tournament[]>("/tournaments"));
                  })
                }
              >
                Create tournament
              </button>
              <button disabled={!!busy} onClick={() => file.current?.click()}>
                Import checkpoint
              </button>
              <input
                type="file"
                accept=".json"
                hidden
                ref={file}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f)
                    void task("Importing", async () => {
                      setCurrent(
                        await request<Tournament>(
                          "/tournaments/import",
                          JSON.parse(await f.text()),
                        ),
                      );
                      setSaved(await request<Tournament[]>("/tournaments"));
                    });
                }}
              />
            </div>
            {saved.length > 0 && (
              <label className="field">
                Saved tournaments
                <select
                  aria-label="Saved tournaments"
                  value={current?.id ?? ""}
                  disabled={!!busy}
                  onChange={(e) =>
                    void task("Loading", async () =>
                      setCurrent(
                        await request<Tournament>(
                          "/tournaments/" + e.target.value,
                        ),
                      ),
                    )
                  }
                >
                  <option value="" disabled>
                    Choose a saved tournament
                  </option>
                  {saved.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name} · {t.completed_hands} hands · {t.live_players}{" "}
                      players left
                    </option>
                  ))}
                </select>
              </label>
            )}
            {current && (
              <div className="lab-tournament" aria-live="polite">
                <h3>
                  {current.status === "complete"
                    ? "Tournament complete"
                    : "Tournament in progress"}
                </h3>
                <p>
                  {current.completed_hands} hands · {current.live_players}{" "}
                  remaining · {current.total_chips} chips conserved
                </p>
                <p>
                  {current.prizes_paid} / {current.prize_pool} prize units paid.
                  Blinds {current.level.small_blind}/{current.level.big_blind},
                  ante {current.level.ante}.
                </p>
                <div className="lab-actions">
                  <button
                    disabled={!!busy || current.status === "complete"}
                    onClick={() => void advance()}
                  >
                    Play next hand
                  </button>
                  <button
                    disabled={!!busy || current.status === "complete"}
                    onClick={() => void advance(true)}
                  >
                    Run to finish
                  </button>
                  {busy && (
                    <button
                      onClick={() => {
                        paused.current = true;
                      }}
                    >
                      Pause after current batch
                    </button>
                  )}
                  <button
                    disabled={!!busy}
                    onClick={() =>
                      void task("Exporting", async () =>
                        download(
                          await request(`/tournaments/${current.id}/export`),
                          "poker-tournament.json",
                        ),
                      )
                    }
                  >
                    Export checkpoint
                  </button>
                </div>
                <p role="status">{busy}</p>
                <div className="lab-tables">
                  {current.tables.map((t) => (
                    <section key={t.id}>
                      <h4>{t.id}</h4>
                      {t.players.map((id) => (
                        <p key={id}>
                          {name(id)}
                          {id === t.button ? " · dealer" : ""}
                          <strong>{current.stacks[id]} chips</strong>
                        </p>
                      ))}
                    </section>
                  ))}
                </div>
                {current.winner && (
                  <p>
                    Winner: <strong>{name(current.winner)}</strong>
                  </p>
                )}
                <h4>Prizes paid</h4>
                {Object.entries(current.awards).map(([id, prize]) => (
                  <p key={id}>
                    {name(id)}: {prize} prize units
                  </p>
                ))}
                <details>
                  <summary>Rules and approximation limits</summary>
                  {current.limitations.map((text, i) => (
                    <p key={i}>{text}</p>
                  ))}
                </details>
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
}
