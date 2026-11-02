import SeatManager from "./SeatManager";
import ResearchLab from "./ResearchLab";
import { useEffect, useRef, useState } from "react";
import {
  ArrowDownToLine,
  ArrowUpFromLine,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  Copy,
  GitFork,
  Layers3,
  Plus,
  RotateCcw,
  Settings2,
  Sparkles,
  X,
} from "lucide-react";
type Event = {
  type: string;
  action?: string;
  amount?: number;
  cards?: string[];
  player?: number;
};
type Player = {
  id: string;
  name: string;
  stack: number;
  bet: number;
  active: boolean;
  position: string;
};
type Hand = {
  id: string;
  name: string;
  revision: number;
  players: Player[];
  hero: number;
  button: number;
  board: string[];
  hero_cards: string[];
  pot: number;
  street: string;
  actor: number | null;
  legal: {
    fold: boolean;
    check_call: boolean;
    call_amount: number;
    min_raise: number | null;
    max_raise: number | null;
  };
  events: Event[];
  needs_board: number;
  status: string;
  needs_showdown?: number[];
  known_cards?: Record<string, string[]>;
  side_pots?: unknown[];
  rake_paid?: number;
  payouts?: number[];
  config: { small_blind?: number; big_blind?: number };
};
type Saved = { id: string; name: string; revision: number };
type OpponentStats = {
  hands: number;
  stats: Record<
    string,
    { mean: number; credible_interval: [number, number]; opportunities: number }
  >;
};
type Analysis = {
  diagnostics?: {
    stack_to_pot_ratio?: number;
    public_ranges?: {
      range_advantage: number;
      nut_advantage: number;
      scope: string;
    };
    draws?: {
      current_category: string;
      category_improvement_probability: number;
      scope: string;
    };
    payoff_sensitivity?: {
      scenario_ev: number;
      future_win_needed_to_break_even: number | null;
      scope: string;
    };
  };
  model: string;
  solver?: { iterations: number; exploitability: number };
  action: string;
  amount?: number;
  equity: {
    equity: number;
    standard_error: number;
    confidence_half_width?: number;
    samples: number;
    method: string;
  };
  actions: {
    action: string;
    amount?: number;
    probability: number;
    ev: number | null;
  }[];
  pot_odds: number;
  explanation: string[];
  assumptions: string[];
  elapsed_ms: number;
  approximate: boolean;
};
const ranks = "AKQJT98765432".split(""),
  suits = ["s", "h", "d", "c"],
  symbols: Record<string, string> = { s: "♠", h: "♥", d: "♦", c: "♣" };
const deck = ranks.flatMap((r) => suits.map((s) => r + s));
const pct = (v: number) => `${(v * 100).toFixed(1)}%`;
const label = (s: string) =>
  s === "check_call" ? "Check / call" : s.charAt(0).toUpperCase() + s.slice(1);
async function api<T>(path: string, body?: unknown): Promise<T> {
  const r = await fetch(
    "/api" + path,
    body === undefined
      ? { signal: AbortSignal.timeout(45000) }
      : {
          method: "POST",
          signal: AbortSignal.timeout(45000),
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  if (!r.ok) {
    let msg;
    try {
      const e = await r.json();
      msg = typeof e.detail === "string" ? e.detail : JSON.stringify(e.detail);
    } catch {
      msg = r.statusText;
    }
    throw new Error(msg || "Request failed");
  }
  return r.json();
}
function Card({
  card,
  onClick,
  disabled = false,
  small = false,
}: {
  card?: string;
  onClick?: () => void;
  disabled?: boolean;
  small?: boolean;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className={`card ${small ? "small" : ""} ${card && "hd".includes(card[1]) ? "red" : ""} ${!card ? "empty" : ""}`}
      aria-label={card ? `${card[0]} ${symbols[card[1]]}` : "Choose card"}
    >
      {card ? (
        <>
          <span>{card[0]}</span>
          <span>{symbols[card[1]]}</span>
        </>
      ) : (
        <Plus size={18} />
      )}
    </button>
  );
}
export default function App() {
  const [hand, setHand] = useState<Hand | null>(null),
    [saved, setSaved] = useState<Saved[]>([]),
    [advanced, setAdvanced] = useState(false),
    [busy, setBusy] = useState(""),
    [error, setError] = useState(""),
    [online, setOnline] = useState(false),
    [analysis, setAnalysis] = useState<Analysis | null>(null),
    [showSetup, setShowSetup] = useState(false),
    [picker, setPicker] = useState<
      "hero" | "board" | "dead" | "showdown" | null
    >(null),
    [picked, setPicked] = useState<string[]>([]),
    [dead, setDead] = useState<string[]>([]),
    [replay, setReplay] = useState<number | null>(null),
    [latest, setLatest] = useState<Hand | null>(null),
    [raise, setRaise] = useState(4),
    [profile, setProfile] = useState("unknown"),
    [samples, setSamples] = useState(1000),
    [allRanges, setAllRanges] = useState<
      Record<number, Record<string, number>>
    >({}),
    [rangePlayer, setRangePlayer] = useState(1),
    [rangeWeight, setRangeWeight] = useState(100),
    [showRange, setShowRange] = useState(false),
    [help, setHelp] = useState(false),
    [lab, setLab] = useState(false),
    [solver, setSolver] = useState("heuristic"),
    [futureWin, setFutureWin] = useState(0),
    [futureLoss, setFutureLoss] = useState(0),
    [realisation, setRealisation] = useState(100),
    [manageSeats, setManageSeats] = useState(false),
    [managedSeat, setManagedSeat] = useState<number | undefined>(undefined);
  const [count, setCount] = useState(6),
    [names, setNames] = useState([
      "You",
      "Alex",
      "Jordan",
      "Sam",
      "Casey",
      "Morgan",
    ]),
    [stacks, setStacks] = useState([200, 200, 200, 200, 200, 200]),
    [hero, setHero] = useState(0),
    [button, setButton] = useState(5),
    [smallBlind, setSmallBlind] = useState(1),
    [bigBlind, setBigBlind] = useState(2),
    [name, setName] = useState("Evening study");
  const [showdownPlayer, setShowdownPlayer] = useState(0);
  const [opponentStats, setOpponentStats] = useState<OpponentStats | null>(
      null,
    ),
    [statsLoading, setStatsLoading] = useState(false),
    [profileRecorded, setProfileRecorded] = useState(false);
  useEffect(() => {
    if (!showRange || !hand) return;
    let cancelled = false;
    setStatsLoading(true);
    setOpponentStats(null);
    api<OpponentStats>(
      `/opponents/${encodeURIComponent(hand.players[rangePlayer]?.id ?? "")}`,
    )
      .then((v) => {
        if (!cancelled) setOpponentStats(v);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setStatsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [showRange, rangePlayer, hand?.id]);
  const [ante, setAnte] = useState(0),
    [rakePercent, setRakePercent] = useState(0),
    [rakeCap, setRakeCap] = useState(10),
    [playerIds, setPlayerIds] = useState(["", "", "", "", "", ""]);
  const importer = useRef<HTMLInputElement>(null);
  const range = allRanges[rangePlayer] ?? {};
  function setRange(
    value:
      | Record<string, number>
      | ((v: Record<string, number>) => Record<string, number>),
  ) {
    setAllRanges((v) => ({
      ...v,
      [rangePlayer]:
        typeof value === "function" ? value(v[rangePlayer] ?? {}) : value,
    }));
  }
  const modalOpen = showSetup || !!picker || showRange || help;
  useEffect(() => {
    if (!modalOpen) return;
    const prior = document.activeElement as HTMLElement;
    const dialog = document.querySelector<HTMLElement>("[role=dialog]");
    const focusable = () =>
      Array.from(
        dialog?.querySelectorAll<HTMLElement>(
          'button:not(:disabled),input:not(:disabled),select:not(:disabled),[tabindex="0"]',
        ) ?? [],
      );
    focusable()[0]?.focus();
    function key(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setShowSetup(false);
        setPicker(null);
        setShowRange(false);
        setHelp(false);
      }
      if (e.key === "Tab") {
        const nodes = focusable();
        if (e.shiftKey && document.activeElement === nodes[0]) {
          e.preventDefault();
          nodes.at(-1)?.focus();
        } else if (!e.shiftKey && document.activeElement === nodes.at(-1)) {
          e.preventDefault();
          nodes[0]?.focus();
        }
      }
    }
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("keydown", key);
      prior?.focus();
    };
  }, [modalOpen]);
  async function refresh() {
    setSaved(await api<Saved[]>("/hands"));
  }
  async function run(task: string, fn: () => Promise<void>) {
    setBusy(task);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(
        e instanceof DOMException && e.name === "TimeoutError"
          ? "This request took too long. Try again with fewer samples."
          : e instanceof Error
            ? e.message
            : "Something went wrong. Try again.",
      );
    } finally {
      setBusy("");
    }
  }
  function receive(h: Hand) {
    if (hand?.id !== h.id) {
      setDead([]);
      setAllRanges({});
      setRangePlayer(h.hero === 0 ? 1 : 0);
    }
    setHand(h);
    setLatest(h);
    setReplay(null);
    setAnalysis(null);
    setProfileRecorded(false);
    setRaise(h.legal.min_raise ?? 0);
    void refresh().catch(() => {});
  }
  useEffect(() => {
    void run("Connecting", async () => {
      await api("/health");
      setOnline(true);
      await refresh();
    });
  }, []);
  async function create() {
    await run("Creating hand", async () => {
      const h = await api<Hand>("/hands", {
        name,
        players: names.slice(0, count).map((n, i) => ({
          id: playerIds[i].trim() || crypto.randomUUID(),
          name: n || `Player ${i + 1}`,
          stack: stacks[i],
        })),
        button: Math.min(button, count - 1),
        hero: Math.min(hero, count - 1),
        small_blind: smallBlind,
        big_blind: bigBlind,
        ante,
        rake: rakePercent / 100,
        rake_cap: rakeCap,
        hero_cards: [],
      });
      receive(h);
      setDead([]);
      setAllRanges({});
      setRangePlayer(h.hero === 0 ? 1 : 0);
      setShowSetup(false);
    });
  }
  async function nextHand() {
    if (!hand) return;
    await run("Dealing next hand", async () => {
      const table = await api<{ id: string; revision: number }>(
        `/hands/${hand.id}/table`,
        {},
      );
      try {
        receive(
          await api<Hand>(`/tables/${table.id}/next-hand`, {
            revision: table.revision,
          }),
        );
      } catch (e) {
        setManagedSeat(undefined);
        setManageSeats(true);
        throw e;
      }
    });
  }
  function openPicker(kind: "hero" | "board" | "dead") {
    setPicked(
      kind === "hero" ? (hand?.hero_cards ?? []) : kind === "dead" ? dead : [],
    );
    setPicker(kind);
  }
  async function saveCards() {
    if (!picker || !hand) return;
    if (picker === "dead") {
      setDead(picked);
      setAnalysis(null);
      setPicker(null);
      return;
    }
    await run("Saving cards", async () => {
      receive(
        await api<Hand>(`/hands/${hand.id}/events`, {
          revision: hand.revision,
          event:
            picker === "hero" || picker === "showdown"
              ? {
                  type: "cards",
                  player: picker === "hero" ? hand.hero : showdownPlayer,
                  cards: picked,
                }
              : { type: "board", cards: picked },
        }),
      );
      setPicker(null);
    });
  }
  async function act(action: string) {
    if (!hand) return;
    await run("Recording action", async () =>
      receive(
        await api<Hand>(`/hands/${hand.id}/events`, {
          revision: hand.revision,
          event: {
            type: "action",
            action,
            ...(action === "raise" ? { amount: raise } : {}),
          },
        }),
      ),
    );
  }
  async function seek(index: number) {
    if (!latest) return;
    if (index === latest.events.length) {
      setHand(latest);
      setReplay(null);
      return;
    }
    await run("Replaying", async () => {
      setHand(await api<Hand>(`/hands/${latest.id}/replay`, { index }));
      setReplay(index);
      setAnalysis(null);
    });
  }
  function expandedRange(values: Record<string, number>) {
    const out: Record<string, number> = {};
    Object.entries(values).forEach(([key, weight]) => {
      if (!weight) return;
      for (const a of suits)
        for (const b of suits) {
          if (key[0] === key[1] && suits.indexOf(a) >= suits.indexOf(b))
            continue;
          if (key.endsWith("s") && a !== b) continue;
          if (key.endsWith("o") && a === b) continue;
          out[key[0] + a + key[1] + b] = weight / 100;
        }
    });
    return out;
  }
  const editable = !!hand && replay === null && !busy,
    canAnalyze =
      editable &&
      hand?.actor === hand?.hero &&
      !hand?.needs_board &&
      hand?.status !== "complete" &&
      hand?.hero_cards.length === 2;
  const used = [
    ...Object.entries(hand?.known_cards ?? {})
      .filter(
        ([i]) =>
          !(picker === "hero" && Number(i) === hand?.hero) &&
          !(picker === "showdown" && Number(i) === showdownPlayer),
      )
      .flatMap(([, cards]) => cards),
    ...(picker === "hero" ? [] : (hand?.hero_cards ?? [])),
    ...(picker === "board" ? [] : (hand?.board ?? [])),
    ...(picker === "dead" ? [] : dead),
  ];
  const pickLimit =
    picker === "hero" || picker === "showdown"
      ? 2
      : picker === "board"
        ? (hand?.needs_board ?? 0)
        : 20;
  return (
    <div className="app">
      <header className="topbar">
        <a className="brand" href="/" aria-label="Poker Intelligence home">
          <span className="brand-icon">♠</span>
          <span>
            Poker Intelligence<small>Your local study desk</small>
          </span>
        </a>
        <div className="top-right">
          <span className="connection">
            <i className={online ? "connected" : ""} />
            {online ? "Local session" : "Offline"}
          </span>
          <button
            className="icon-button"
            onClick={() => setHelp(true)}
            aria-label="Help"
          >
            <CircleHelp size={19} />
          </button>
          <button className="lab-button" onClick={() => setLab(true)}>
            Lab
          </button>
          <div className="mode" aria-label="Workspace mode">
            <button aria-pressed={!advanced} onClick={() => setAdvanced(false)}>
              Quick
            </button>
            <button aria-pressed={advanced} onClick={() => setAdvanced(true)}>
              Advanced
            </button>
          </div>
        </div>
      </header>
      <main>
        <aside className="library">
          <div className="section-heading">
            <h2>Hand library</h2>
            <button
              className="icon-button"
              onClick={() => setShowSetup(true)}
              aria-label="New hand"
            >
              <Plus size={19} />
            </button>
          </div>
          <button className="new-hand" onClick={() => setShowSetup(true)}>
            <Plus size={17} /> Set up a hand
          </button>
          <div className="library-list">
            {saved.length ? (
              saved.map((s) => (
                <button
                  key={s.id}
                  data-hand-id={s.id}
                  className={`saved-hand ${hand?.id === s.id ? "selected" : ""}`}
                  onClick={() =>
                    void run("Opening hand", async () =>
                      receive(await api<Hand>(`/hands/${s.id}`)),
                    )
                  }
                >
                  <span className="hand-symbol">♠</span>
                  <span>
                    {s.name}
                    <small>Revision {s.revision}</small>
                  </span>
                </button>
              ))
            ) : (
              <p className="muted empty-library">
                Your saved hands live here.
                <br />
                Start with a spot worth studying.
              </p>
            )}
          </div>
          <div className="library-footer">
            <button onClick={() => importer.current?.click()}>
              <ArrowUpFromLine size={15} /> Import hand
            </button>
            <input
              ref={importer}
              type="file"
              accept=".json,application/json"
              hidden
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f)
                  void run("Importing hand", async () => {
                    receive(
                      await api<Hand>(
                        "/hands/import",
                        JSON.parse(await f.text()),
                      ),
                    );
                    setDead([]);
                  });
                e.target.value = "";
              }}
            />
            <span>
              <i /> Stored on this computer
            </span>
          </div>
        </aside>
        <div className="workspace">
          <div className="desk-heading">
            <div>
              <h1>{hand?.name ?? "A clearer view of every decision."}</h1>
              <p>
                {hand
                  ? `${hand.players.length}-handed No-limit Hold’em · Blinds ${hand.config.small_blind ?? smallBlind} / ${hand.config.big_blind ?? bigBlind}`
                  : "Build a hand, explore a line, understand the trade-offs."}
              </p>
            </div>
            {hand && (
              <button
                className="quiet"
                onClick={() =>
                  void run("Exporting", async () => {
                    const data = await api(`/hands/${hand.id}/export`);
                    const url = URL.createObjectURL(
                      new Blob([JSON.stringify(data, null, 2)], {
                        type: "application/json",
                      }),
                    );
                    const a = document.createElement("a");
                    a.href = url;
                    a.download = `${hand.name}.json`;
                    a.click();
                    URL.revokeObjectURL(url);
                  })
                }
              >
                <ArrowDownToLine size={16} />
                <span>Export</span>
              </button>
            )}
          </div>
          {error && (
            <div role="alert" className="error">
              {error}
              <button onClick={() => setError("")} aria-label="Dismiss error">
                <X size={16} />
              </button>
            </div>
          )}
          <section className="table-area" aria-label="Poker table">
            <div className="table-meta">
              <span>
                <i />
                {replay !== null
                  ? "Replay"
                  : hand?.status === "complete"
                    ? "Hand complete"
                    : hand
                      ? "Live hand"
                      : "Ready when you are"}
              </span>
              <span>{hand ? label(hand.street) : "No-limit Hold’em"}</span>
            </div>
            <div className="poker-table">
              <div className="felt-line" />
              <div className="table-center">
                <div className="pot-label">
                  {hand ? "Total pot" : "Local simulation"}
                </div>
                <div className="pot">
                  {hand ? hand.pot : "♠"}
                  {hand && <small> chips</small>}
                </div>
                <div className="board">
                  {Array.from({ length: 5 }, (_, i) => (
                    <Card
                      key={i}
                      card={hand?.board[i]}
                      disabled={!editable || !hand?.needs_board}
                      onClick={() => openPicker("board")}
                    />
                  ))}
                </div>
                {hand?.needs_board ? (
                  <button
                    className="deal-button"
                    disabled={!editable}
                    onClick={() => openPicker("board")}
                  >
                    Deal{" "}
                    {hand.needs_board === 3
                      ? "flop"
                      : hand.needs_board === 1
                        ? hand.street === "flop"
                          ? "turn"
                          : "river"
                        : `${hand.needs_board} cards`}{" "}
                    <Plus size={13} />
                  </button>
                ) : (
                  <span className="table-watermark">Poker Intelligence</span>
                )}
              </div>
              {hand ? (
                hand.players.map((p, i) => (
                  <button
                    key={p.id}
                    className={`seat seat-${i} players-${hand.players.length} ${i === hand.hero ? "hero-seat" : ""} ${i === hand.actor ? "acting" : ""} ${!p.active ? "folded" : ""}`}
                    onClick={() => {
                      setManagedSeat(i);
                      setManageSeats(true);
                    }}
                    aria-label={`${p.name}, ${p.stack} chips${i === hand.actor ? ", to act" : ""}`}
                  >
                    <div className="seat-avatar">
                      {i === hand.hero ? "♠" : p.name.slice(0, 1)}
                      {hand.button === i && <b className="dealer">D</b>}
                    </div>
                    <strong>
                      {p.name}
                      {i === hand.hero ? " (you)" : ""}
                    </strong>
                    <span>
                      {p.stack} <small>chips</small>
                    </span>
                    <em>
                      {p.position}
                      {!p.active
                        ? " · Folded"
                        : i === hand.actor
                          ? " · To act"
                          : ""}
                    </em>
                    {i === hand.hero && (
                      <div className="hero-cards">
                        {hand.hero_cards.length ? (
                          hand.hero_cards.map((c) => (
                            <span
                              key={c}
                              className={"hd".includes(c[1]) ? "red" : ""}
                            >
                              {c[0]}
                              {symbols[c[1]]}
                            </span>
                          ))
                        ) : (
                          <span>+ Add cards</span>
                        )}
                      </div>
                    )}
                    {p.bet > 0 && <span className="bet-chip">◉ {p.bet}</span>}
                  </button>
                ))
              ) : (
                <>
                  <div className="welcome-seat">
                    <span>♠</span>
                    <strong>The next decision starts here.</strong>
                    <p>
                      Choose your seats, stacks and cards.
                      <br />
                      The desk keeps the whole hand in view.
                    </p>
                    <button
                      className="primary"
                      onClick={() => setShowSetup(true)}
                    >
                      <Plus size={16} /> Set up a hand
                    </button>
                  </div>
                </>
              )}
            </div>
          </section>
          {hand && (
            <div className="table-management">
              <button
                disabled={!!busy || replay !== null}
                onClick={() => {
                  setManagedSeat(undefined);
                  setManageSeats(true);
                }}
              >
                Manage seats & players
              </button>
              <span>
                {hand.status === "complete"
                  ? "Ready for the next hand?"
                  : "Someone left or a new player joined?"}
              </span>
              {hand.status === "complete" && (
                <button
                  className="primary"
                  disabled={!!busy}
                  onClick={() => void nextHand()}
                >
                  Next hand
                </button>
              )}
            </div>
          )}
          {hand?.needs_showdown && hand.needs_showdown.length > 0 && (
            <section className="showdown-panel">
              <strong>Showdown: reveal the remaining hands</strong>
              <p>
                Enter the real cards for every remaining player to settle the
                pot.
              </p>
              <div>
                {hand.needs_showdown.map((i) => (
                  <button
                    key={i}
                    disabled={!editable}
                    onClick={() => {
                      setShowdownPlayer(i);
                      setPicked([]);
                      setPicker("showdown");
                    }}
                  >
                    Add {hand.players[i].name}’s cards
                  </button>
                ))}
              </div>
            </section>
          )}
          {hand?.status === "complete" && (
            <div className="settlement">
              <strong>Hand settled</strong>
              <span>
                {hand.players
                  .map((p, i) =>
                    (hand.payouts?.[i] ?? 0) > 0
                      ? `${p.name} +${hand.payouts?.[i]} chips net`
                      : null,
                  )
                  .filter(Boolean)
                  .join(" · ") || "Review the final stacks above."}
              </span>
              {!!hand.rake_paid && <span>Rake: {hand.rake_paid} chips</span>}
              <button
                disabled={!editable || profileRecorded}
                onClick={() =>
                  void run("Recording opponent profiles", async () => {
                    await api(`/hands/${hand.id}/record-opponents`, {
                      revision: hand.revision,
                    });
                    setProfileRecorded(true);
                  })
                }
              >
                {profileRecorded
                  ? "Profiles recorded"
                  : "Record opponent profiles"}
              </button>
              <small>
                Records observations for these player identities. Reuse an
                identity only for the same player.
              </small>
            </div>
          )}
          {hand && (
            <section className="action-bar" aria-label="Action controls">
              <div className="action-context">
                <span className="muted">
                  {replay !== null
                    ? "Reviewing history"
                    : hand.status === "complete"
                      ? "Finished"
                      : hand.needs_board
                        ? "Board cards needed"
                        : "Action on"}
                </span>
                <strong>
                  {replay !== null
                    ? `Event ${replay} of ${latest?.events.length}`
                    : hand.needs_board
                      ? "Deal the next street"
                      : hand.actor !== null
                        ? hand.players[hand.actor].name
                        : "Hand complete"}
                </strong>
              </div>
              <div className="action-buttons">
                <button
                  disabled={!editable || !hand.legal.fold || !!hand.needs_board}
                  onClick={() => void act("fold")}
                >
                  Fold
                </button>
                <button
                  disabled={
                    !editable || !hand.legal.check_call || !!hand.needs_board
                  }
                  onClick={() => void act("check_call")}
                >
                  {hand.legal.call_amount
                    ? `Call ${hand.legal.call_amount}`
                    : "Check"}
                </button>
                <button
                  className="primary"
                  disabled={
                    !editable ||
                    hand.legal.min_raise === null ||
                    !!hand.needs_board ||
                    raise < (hand.legal.min_raise ?? 0) ||
                    raise > (hand.legal.max_raise ?? 0) ||
                    !Number.isInteger(raise)
                  }
                  onClick={() => void act("raise")}
                >
                  {hand.legal.min_raise === null
                    ? "Raise"
                    : `Raise to ${raise}`}
                </button>
              </div>
              {hand.legal.min_raise !== null && (
                <div className="bet-controls">
                  <label htmlFor="raise">Raise to</label>
                  <input
                    id="raise"
                    aria-label="Raise total"
                    type="number"
                    min={hand.legal.min_raise}
                    max={hand.legal.max_raise ?? undefined}
                    value={raise}
                    disabled={!editable}
                    onChange={(e) => setRaise(Number(e.target.value))}
                  />
                  <div className="bet-presets">
                    {[0.5, 1, 2].map((n) => (
                      <button
                        key={n}
                        disabled={!editable}
                        onClick={() =>
                          setRaise(
                            Math.min(
                              hand.legal.max_raise ?? Infinity,
                              Math.max(
                                hand.legal.min_raise ?? 0,
                                Math.round(
                                  hand.pot * n + hand.legal.call_amount,
                                ),
                              ),
                            ),
                          )
                        }
                      >
                        {n === 0.5 ? "½ pot" : n === 1 ? "Pot" : "2× pot"}
                      </button>
                    ))}
                    <button
                      disabled={!editable}
                      onClick={() => setRaise(hand.legal.max_raise ?? raise)}
                    >
                      All-in
                    </button>
                  </div>
                </div>
              )}
            </section>
          )}
          <section className="timeline">
            <div className="section-heading">
              <h2>
                <Layers3 size={17} /> Hand timeline
              </h2>
              <div>
                <button
                  className="icon-button"
                  title="Undo last event"
                  aria-label="Undo last event"
                  disabled={!editable || !hand?.events.length}
                  onClick={() =>
                    hand &&
                    void run("Undoing", async () =>
                      receive(
                        await api<Hand>(`/hands/${hand.id}/undo`, {
                          revision: hand.revision,
                        }),
                      ),
                    )
                  }
                >
                  <RotateCcw size={16} />
                </button>
                <button
                  className="quiet"
                  disabled={!hand}
                  onClick={() =>
                    hand &&
                    void run("Forking hand", async () =>
                      receive(
                        await api<Hand>(`/hands/${hand.id}/fork`, {
                          index: replay ?? hand.events.length,
                          name: hand.name + " · variation",
                        }),
                      ),
                    )
                  }
                >
                  <GitFork size={15} /> Fork
                </button>
              </div>
            </div>
            {hand ? (
              <>
                <div className="timeline-events">
                  <button
                    className={replay === 0 ? "current" : ""}
                    onClick={() => void seek(0)}
                    disabled={!!busy}
                  >
                    <span>Start</span>
                    <small>Blinds posted</small>
                  </button>
                  {(latest ?? hand).events.map((e, i) => (
                    <button
                      key={i}
                      className={
                        replay === i + 1 ||
                        (replay === null && i === hand.events.length - 1)
                          ? "current"
                          : ""
                      }
                      disabled={!!busy}
                      onClick={() => void seek(i + 1)}
                    >
                      <span>
                        {i + 1}.{" "}
                        {e.type === "action"
                          ? label(e.action ?? "")
                          : e.type === "board"
                            ? "Board dealt"
                            : "Cards set"}
                      </span>
                      <small>
                        {e.amount
                          ? `${e.amount} chips`
                          : e.cards?.join(" ") || "Recorded"}
                      </small>
                    </button>
                  ))}
                </div>
                <div className="replay-controls">
                  <button
                    aria-label="Previous event"
                    disabled={!!busy || (replay ?? hand.events.length) <= 0}
                    onClick={() =>
                      void seek((replay ?? hand.events.length) - 1)
                    }
                  >
                    <ChevronLeft size={16} />
                  </button>
                  <input
                    aria-label="Replay position"
                    type="range"
                    min={0}
                    max={latest?.events.length ?? 0}
                    value={replay ?? hand.events.length}
                    disabled={!!busy}
                    onChange={(e) => void seek(Number(e.target.value))}
                  />
                  <button
                    aria-label="Next event"
                    disabled={!!busy || replay === null}
                    onClick={() => void seek((replay ?? 0) + 1)}
                  >
                    <ChevronRight size={16} />
                  </button>
                  <button
                    disabled={replay === null}
                    onClick={() => latest && void seek(latest.events.length)}
                  >
                    Live
                  </button>
                </div>
              </>
            ) : (
              <p className="timeline-empty">
                Every action becomes part of the story. Replay it, undo it, or
                explore a different line.
              </p>
            )}
          </section>
        </div>
        <aside className="analysis-rail">
          <div className="section-heading">
            <h2>
              <Sparkles size={18} /> Decision study
            </h2>
            <span className="experimental">Experimental</span>
          </div>
          <p className="rail-intro">
            Explore equity and estimated value with the information at your
            seat.
          </p>
          <div className="hero-input">
            <div className="section-heading">
              <h3>Your hand</h3>
              <span>{hand?.players[hand.hero]?.position ?? "Hero"}</span>
            </div>
            <div className="your-cards">
              <Card
                card={hand?.hero_cards[0]}
                disabled={!editable}
                onClick={() => openPicker("hero")}
              />
              <Card
                card={hand?.hero_cards[1]}
                disabled={!editable}
                onClick={() => openPicker("hero")}
              />
              <p>
                {hand?.hero_cards.length === 2
                  ? "Only your cards are known."
                  : "Add your two hole cards to study this spot."}
              </p>
            </div>
          </div>
          <label className="field">
            Opponent profile
            <select
              aria-label="Opponent profile"
              value={profile}
              onChange={(e) => {
                setProfile(e.target.value);
                setAnalysis(null);
              }}
            >
              {["unknown", "tight", "loose", "passive", "aggressive"].map(
                (p) => (
                  <option key={p} value={p}>
                    {label(p)}
                  </option>
                ),
              )}
            </select>
          </label>
          {advanced && (
            <div className="advanced-controls">
              <label className="field">
                Strategy engine
                <select
                  aria-label="Strategy engine"
                  value={solver}
                  onChange={(e) => {
                    setSolver(e.target.value);
                    setAnalysis(null);
                  }}
                >
                  <option value="heuristic">Showdown EV baseline</option>
                  <option value="holdem_cfr">
                    Experimental all-street checkpoint
                  </option>
                  <option value="river_cfr">
                    River CFR+ (heads-up, zero rake)
                  </option>
                </select>
              </label>
              {solver === "holdem_cfr" && (
                <p className="hint">
                  Requires an exactly matching trained heads-up stack/blind
                  configuration. Unseen states have an explicit uniform
                  fallback. No full GTO certification.
                </p>
              )}
              {solver === "river_cfr" && (
                <p className="hint">
                  Public ranges, selected bet sizes, fold/call responses.
                  Exploitability certifies this river abstraction only. Earlier
                  streets and re-raised histories are unsupported.
                </p>
              )}
              <label className="field">
                Simulation samples
                <select
                  aria-label="Simulation samples"
                  value={samples}
                  onChange={(e) => setSamples(Number(e.target.value))}
                >
                  {[500, 1000, 5000, 10000].map((n) => (
                    <option key={n} value={n}>
                      {n.toLocaleString()}
                    </option>
                  ))}
                </select>
              </label>
              <details>
                <summary>Future-payoff sensitivity</summary>
                <p className="hint">
                  Optional what-if assumptions, not learned forecasts. These
                  change the scenario diagnostic; they do not change the
                  strategy model’s action values.
                </p>
                <label className="field">
                  Extra net chips when winning
                  <input
                    aria-label="Future winning payoff"
                    type="number"
                    min="0"
                    max="1000000000"
                    value={futureWin}
                    onChange={(e) => setFutureWin(Number(e.target.value))}
                  />
                </label>
                <label className="field">
                  Extra net chips when losing
                  <input
                    aria-label="Future losing cost"
                    type="number"
                    min="0"
                    max="1000000000"
                    value={futureLoss}
                    onChange={(e) => setFutureLoss(Number(e.target.value))}
                  />
                </label>
                <label className="field">
                  Showdown share realised (%)
                  <input
                    aria-label="Equity realisation percent"
                    type="number"
                    min="0"
                    max="100"
                    value={realisation}
                    onChange={(e) => setRealisation(Number(e.target.value))}
                  />
                </label>
              </details>
              <button
                className="setting-row"
                disabled={!hand}
                onClick={() => setShowRange(true)}
              >
                <Settings2 size={16} /> Opponent ranges{" "}
                <span>
                  {Object.values(range).some(Boolean) ? "Custom" : "Any hand"}
                </span>
              </button>
              <button
                className="setting-row"
                disabled={!editable}
                onClick={() => openPicker("dead")}
              >
                <Copy size={16} /> Dead cards{" "}
                <span>{dead.length || "None"}</span>
              </button>
              {dead.length > 0 && (
                <div className="dead-cards">
                  {dead.map((c) => (
                    <Card
                      key={c}
                      card={c}
                      small
                      onClick={() => openPicker("dead")}
                    />
                  ))}
                </div>
              )}
            </div>
          )}
          <button
            className="analyze primary"
            disabled={!canAnalyze}
            onClick={() =>
              hand &&
              void run("Analyzing", async () => {
                const ranges = Object.keys(allRanges).length
                  ? hand.players
                      .map((_, i) => i)
                      .filter((i) => i !== hand.hero && hand.players[i].active)
                      .map((i) =>
                        Object.keys(allRanges[i] ?? {}).length
                          ? expandedRange(allRanges[i])
                          : null,
                      )
                  : undefined;
                setAnalysis(
                  await api<Analysis>(`/hands/${hand.id}/analyze`, {
                    revision: hand.revision,
                    seed: 42,
                    samples,
                    diagnostics: advanced,
                    future_win: advanced ? futureWin : 0,
                    future_loss: advanced ? futureLoss : 0,
                    equity_realisation: advanced ? realisation / 100 : 1,
                    dead_cards: dead,
                    ranges,
                    profile,
                    solver: advanced ? solver : "heuristic",
                  }),
                );
              })
            }
          >
            <Sparkles size={17} />
            {busy === "Analyzing" ? "Studying this spot…" : "Analyze decision"}
          </button>
          {!canAnalyze && (
            <p className="hint">
              {!hand
                ? "Set up a hand to begin."
                : replay !== null
                  ? "Return to live play to analyze."
                  : hand.status === "complete"
                    ? "Start or fork a hand to explore another spot."
                    : hand.needs_board
                      ? "Deal the board cards to continue."
                      : hand.hero_cards.length !== 2
                        ? "Choose your two hole cards."
                        : `Record actions until it’s ${hand.players[hand.hero].name}’s turn.`}
            </p>
          )}
          {analysis ? (
            <div className="analysis-result" aria-live="polite">
              <div className="result-top">
                <span>Estimated equity</span>
                <strong>{pct(analysis.equity.equity)}</strong>
                <small>
                  ±{" "}
                  {pct(
                    analysis.equity.confidence_half_width ??
                      analysis.equity.standard_error * 1.96,
                  )}{" "}
                  · 95% sampling interval
                </small>
              </div>
              {analysis.solver && (
                <p className="hint">
                  River CFR+ · {analysis.solver.iterations} iterations ·
                  exploitability {analysis.solver.exploitability.toFixed(4)}{" "}
                  chips/hand in this abstraction.
                </p>
              )}
              <div className="recommendation">
                <span>Suggested action</span>
                <strong>
                  {label(analysis.action)} {analysis.amount ?? ""}
                </strong>
              </div>
              <div className="action-estimates">
                {analysis.actions.map((a, i) => (
                  <div key={i}>
                    <div>
                      <strong>
                        {label(a.action)} {a.amount ?? ""}
                      </strong>
                      <span>{pct(a.probability)}</span>
                    </div>
                    <div className="probability">
                      <i style={{ width: pct(a.probability) }} />
                    </div>
                    <small>
                      {a.ev === null
                        ? "EV not estimated by this model"
                        : `Estimated EV ${a.ev >= 0 ? "+" : ""}${a.ev.toFixed(2)} chips`}
                    </small>
                  </div>
                ))}
              </div>
              <p>
                Pot odds <strong>{pct(analysis.pot_odds)}</strong>
              </p>
              {advanced && analysis.diagnostics && (
                <details>
                  <summary>Range, draws & payoff maths</summary>
                  {analysis.diagnostics.stack_to_pot_ratio != null && (
                    <p>
                      Stack / pot:{" "}
                      {analysis.diagnostics.stack_to_pot_ratio.toFixed(2)}
                    </p>
                  )}
                  {analysis.diagnostics.public_ranges && (
                    <>
                      <p>
                        Current made-hand range advantage:{" "}
                        {pct(
                          analysis.diagnostics.public_ranges.range_advantage,
                        )}
                      </p>
                      <p>
                        Absolute nut-mass advantage:{" "}
                        {pct(analysis.diagnostics.public_ranges.nut_advantage)}
                      </p>
                      <p>{analysis.diagnostics.public_ranges.scope}</p>
                    </>
                  )}
                  {analysis.diagnostics.draws && (
                    <>
                      <p>
                        {analysis.diagnostics.draws.current_category} · category
                        improves by river:{" "}
                        {pct(
                          analysis.diagnostics.draws
                            .category_improvement_probability,
                        )}
                      </p>
                      <p>{analysis.diagnostics.draws.scope}</p>
                    </>
                  )}
                  {analysis.diagnostics.payoff_sensitivity && (
                    <>
                      <p>
                        Scenario call EV:{" "}
                        {analysis.diagnostics.payoff_sensitivity.scenario_ev.toFixed(
                          2,
                        )}{" "}
                        chips. Additional winning payoff needed to make calling
                        break even:{" "}
                        {analysis.diagnostics.payoff_sensitivity.future_win_needed_to_break_even?.toFixed(
                          2,
                        ) ?? "No finite amount"}{" "}
                        chips
                      </p>
                      <p>{analysis.diagnostics.payoff_sensitivity.scope}</p>
                    </>
                  )}
                </details>
              )}
              {analysis.explanation.map((x, i) => (
                <p key={i}>{x}</p>
              ))}
              <details>
                <summary>Assumptions & uncertainty</summary>
                {analysis.assumptions.map((x, i) => (
                  <p key={i}>{x}</p>
                ))}
                <p>
                  {analysis.equity.samples.toLocaleString()} samples ·{" "}
                  {analysis.equity.method} · {analysis.elapsed_ms.toFixed(0)} ms
                </p>
                <p>{analysis.model}</p>
              </details>
            </div>
          ) : (
            <div className="analysis-placeholder">
              <span className="study-mark">♧</span>
              <h3>Make the decision visible.</h3>
              <p>
                Your equity, candidate actions and assumptions will appear here.
              </p>
            </div>
          )}
          <div className="study-note">
            <span>Study, with perspective.</span>
            <p>
              Estimates depend on ranges and assumptions. Approximate policies
              are not GTO or a promise of profit.
            </p>
            <span className="local-only">
              <i /> Local simulation only
            </span>
          </div>
        </aside>
      </main>
      {busy && (
        <div className="busy" role="status">
          <span />
          {busy}…
        </div>
      )}
      {showSetup && (
        <div className="modal-backdrop">
          <section
            className="modal setup-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="setup-title"
          >
            <div className="section-heading">
              <div>
                <h2 id="setup-title">Set the table</h2>
                <p>A fresh hand. Your starting conditions.</p>
              </div>
              <button
                className="icon-button"
                aria-label="Close setup"
                onClick={() => setShowSetup(false)}
              >
                <X size={20} />
              </button>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void create();
              }}
            >
              <div className="form-row">
                <label className="field">
                  Hand name
                  <input
                    value={name}
                    required
                    maxLength={80}
                    onChange={(e) => setName(e.target.value)}
                  />
                </label>
                <label className="field">
                  Players
                  <select
                    aria-label="Players"
                    value={count}
                    onChange={(e) => setCount(Number(e.target.value))}
                  >
                    {[2, 3, 4, 5, 6].map((n) => (
                      <option key={n}>{n}</option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="form-row">
                <label className="field">
                  Small blind
                  <input
                    type="number"
                    min={1}
                    required
                    value={smallBlind}
                    onChange={(e) => setSmallBlind(Number(e.target.value))}
                  />
                </label>
                <label className="field">
                  Big blind
                  <input
                    type="number"
                    min={smallBlind}
                    required
                    value={bigBlind}
                    onChange={(e) => setBigBlind(Number(e.target.value))}
                  />
                </label>
              </div>
              {advanced && (
                <div className="form-row">
                  <label className="field">
                    Ante
                    <input
                      type="number"
                      min={0}
                      step={1}
                      value={ante}
                      onChange={(e) => setAnte(Number(e.target.value))}
                    />
                  </label>
                  <label className="field">
                    Rake (%)
                    <input
                      type="number"
                      min={0}
                      max={10}
                      step={0.1}
                      value={rakePercent}
                      onChange={(e) => setRakePercent(Number(e.target.value))}
                    />
                  </label>
                  <label className="field">
                    Rake cap
                    <input
                      type="number"
                      min={0}
                      step={1}
                      value={rakeCap}
                      onChange={(e) => setRakeCap(Number(e.target.value))}
                    />
                  </label>
                </div>
              )}
              <div className="players-editor">
                <div className="player-editor-label">
                  <span>Seat / name</span>
                  <span>Stack</span>
                  <span>You</span>
                  <span>Dealer</span>
                </div>
                {names.slice(0, count).map((n, i) => (
                  <div key={i} className="player-editor">
                    <label className="seat-name">
                      <span>{i + 1}</span>
                      <input
                        aria-label={`Seat ${i + 1} name`}
                        value={n}
                        required
                        onChange={(e) =>
                          setNames((v) =>
                            v.map((x, j) => (i === j ? e.target.value : x)),
                          )
                        }
                      />
                    </label>
                    <input
                      type="number"
                      aria-label={`Seat ${i + 1} stack`}
                      value={stacks[i]}
                      min={bigBlind}
                      step={1}
                      required
                      onChange={(e) =>
                        setStacks((v) =>
                          v.map((x, j) =>
                            i === j ? Number(e.target.value) : x,
                          ),
                        )
                      }
                    />
                    <input
                      type="radio"
                      name="hero"
                      aria-label={`Seat ${i + 1} hero`}
                      checked={Math.min(hero, count - 1) === i}
                      onChange={() => setHero(i)}
                    />
                    <input
                      type="radio"
                      name="dealer"
                      aria-label={`Seat ${i + 1} dealer`}
                      checked={Math.min(button, count - 1) === i}
                      onChange={() => setButton(i)}
                    />
                  </div>
                ))}
              </div>
              {advanced && (
                <details className="identity-fields">
                  <summary>Stable player identities (optional)</summary>
                  <p>
                    Use the same unique ID across hands only for the same real
                    player. Leave blank for an independent identity.
                  </p>
                  {names.slice(0, count).map((n, i) => (
                    <label key={i} className="field">
                      {n}’s identity
                      <input
                        aria-label={`Seat ${i + 1} identity`}
                        value={playerIds[i]}
                        placeholder="New independent identity"
                        onChange={(e) =>
                          setPlayerIds((v) =>
                            v.map((x, j) => (i === j ? e.target.value : x)),
                          )
                        }
                      />
                    </label>
                  ))}
                </details>
              )}
              <div className="modal-footer">
                <span>
                  Integer chips ·{" "}
                  {rakePercent ? `${rakePercent}% rake` : "no rake"}
                </span>
                <button type="submit" className="primary" disabled={!!busy}>
                  Create hand
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
      {picker && (
        <div className="modal-backdrop">
          <section
            className="modal card-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="card-title"
          >
            <div className="section-heading">
              <div>
                <h2 id="card-title">
                  {picker === "hero"
                    ? "Choose your hand"
                    : picker === "showdown"
                      ? `${hand?.players[showdownPlayer].name}’s showdown cards`
                      : picker === "board"
                        ? "Deal the board"
                        : "Known dead cards"}
                </h2>
                <p>
                  {picked.length} / {pickLimit} selected. Cards already in play
                  are unavailable.
                </p>
              </div>
              <button
                className="icon-button"
                aria-label="Close card picker"
                onClick={() => setPicker(null)}
              >
                <X size={20} />
              </button>
            </div>
            <div className="deck-grid">
              {deck.map((c) => (
                <button
                  key={c}
                  disabled={
                    used.includes(c) ||
                    (!picked.includes(c) && picked.length >= pickLimit)
                  }
                  aria-label={`Select ${c}`}
                  aria-pressed={picked.includes(c)}
                  className={`deck-card ${"hd".includes(c[1]) ? "red" : ""}`}
                  onClick={() =>
                    setPicked(
                      picked.includes(c)
                        ? picked.filter((x) => x !== c)
                        : [...picked, c],
                    )
                  }
                >
                  {c[0]}
                  <span>{symbols[c[1]]}</span>
                </button>
              ))}
            </div>
            <div className="modal-footer">
              <button onClick={() => setPicked([])}>Clear selection</button>
              <button
                className="primary"
                disabled={
                  !!busy || (picker !== "dead" && picked.length !== pickLimit)
                }
                onClick={() => void saveCards()}
              >
                Use {picked.length} cards
              </button>
            </div>
          </section>
        </div>
      )}
      {showRange && (
        <div className="modal-backdrop">
          <section
            className="modal range-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="range-title"
          >
            <div className="section-heading">
              <div>
                <h2 id="range-title">Opponent range</h2>
                <p>Pairs on the diagonal. Suited above, offsuit below.</p>
              </div>
              <button
                className="icon-button"
                aria-label="Close range editor"
                onClick={() => setShowRange(false)}
              >
                <X size={20} />
              </button>
            </div>
            <div className="form-row">
              <label className="field">
                Opponent
                <select
                  aria-label="Opponent"
                  value={rangePlayer}
                  onChange={(e) => setRangePlayer(Number(e.target.value))}
                >
                  {hand?.players.map(
                    (p, i) =>
                      i !== hand.hero && (
                        <option key={i} value={i}>
                          {p.name}
                        </option>
                      ),
                  )}
                </select>
              </label>
              <label className="field">
                Paint weight
                <select
                  aria-label="Paint weight"
                  value={rangeWeight}
                  onChange={(e) => setRangeWeight(Number(e.target.value))}
                >
                  {[100, 75, 50, 25, 0].map((n) => (
                    <option key={n} value={n}>
                      {n}%
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <div className="opponent-stats" aria-live="polite">
              <h3>Observed tendencies</h3>
              {statsLoading ? (
                <p>Loading observations…</p>
              ) : opponentStats ? (
                <>
                  <p>
                    {opponentStats.hands} recorded hands. Intervals show
                    uncertainty, not fixed traits.
                  </p>
                  <table>
                    <thead>
                      <tr>
                        <th>Measure</th>
                        <th>Estimate</th>
                        <th>Interval</th>
                        <th>Chances</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(opponentStats.stats).map(([k, v]) => (
                        <tr key={k}>
                          <th>
                            {(
                              {
                                vpip: "VPIP",
                                pfr: "Preflop raise",
                                raise: "Raise",
                                fold_to_bet: "Fold to bet",
                              } as Record<string, string>
                            )[k] ?? k}
                          </th>
                          <td>{pct(v.mean)}</td>
                          <td>
                            {pct(v.credible_interval[0])}–
                            {pct(v.credible_interval[1])}
                          </td>
                          <td>{v.opportunities}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </>
              ) : (
                <p>No observations recorded for this identity yet.</p>
              )}
            </div>
            <div className="range-grid">
              {ranks.flatMap((a, i) =>
                ranks.map((b, j) => {
                  const key =
                    i === j ? a + b : i < j ? a + b + "s" : b + a + "o";
                  return (
                    <button
                      key={key}
                      aria-label={`${key} weight ${range[key] ?? 0}%`}
                      style={{
                        background: `rgba(103,168,132,${(range[key] ?? 0) / 135})`,
                      }}
                      onClick={() => {
                        setRange((v) => ({
                          ...v,
                          [key]: v[key] === rangeWeight ? 0 : rangeWeight,
                        }));
                        setAnalysis(null);
                      }}
                    >
                      {key}
                      <small>{range[key] ? `${range[key]}%` : ""}</small>
                    </button>
                  );
                }),
              )}
            </div>
            <div className="modal-footer">
              <button onClick={() => setRange({})}>Reset to any hand</button>
              <button className="primary" onClick={() => setShowRange(false)}>
                Use range
              </button>
            </div>
          </section>
        </div>
      )}
      {manageSeats && hand && (
        <SeatManager
          handId={hand.id}
          initialPlayerId={
            managedSeat === undefined
              ? undefined
              : hand.players[managedSeat]?.id
          }
          onClose={() => setManageSeats(false)}
          onHand={(h) => {
            receive(h as Hand);
            void refresh();
          }}
          onCards={() => openPicker("hero")}
          onRange={(id) => {
            const i = hand.players.findIndex((p) => p.id === id);
            if (i >= 0) {
              setRangePlayer(i);
              setShowRange(true);
            }
          }}
        />
      )}
      {lab && <ResearchLab onClose={() => setLab(false)} />}
      {help && (
        <div className="modal-backdrop">
          <section
            className="modal help-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="help-title"
          >
            <div className="section-heading">
              <h2 id="help-title">A desk for deliberate practice</h2>
              <button
                className="icon-button"
                aria-label="Close help"
                onClick={() => setHelp(false)}
              >
                <X size={20} />
              </button>
            </div>
            <p>
              Create a hand, choose your hole cards and record each player’s
              action. Deal board cards when prompted. Analyze when the action
              reaches you.
            </p>
            <p>
              Use the timeline to revisit any point. Fork a hand to explore
              another line without losing your original. Export a JSON file to
              keep or share the record.
            </p>
            <p>
              Advanced mode adds weighted opponent ranges, dead cards and sample
              controls. Results use seeded local simulations and remain
              approximate. No external play adapters are enabled.
            </p>
          </section>
        </div>
      )}
    </div>
  );
}
