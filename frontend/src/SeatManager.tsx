import { useEffect, useRef, useState } from "react";

type Seat = {
  seat: number;
  player_id?: string | null;
  name?: string | null;
  stack?: number;
  status: string;
  pending?: string | null;
  pending_changes?: { name?: string; stack?: number };
  fold_on_turn?: boolean;
};
type Table = {
  id: string;
  revision: number;
  current_hand_id: string;
  hero_id: string;
  seats: Seat[];
  hand_status: string;
  current_hand_revision: number;
};
async function api<T>(path: string, body?: unknown): Promise<T> {
  const r = await fetch("/api" + path, {
    method: body === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(45000),
  });
  const data = await r.json();
  if (!r.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Check the seat details and try again.",
    );
  return data as T;
}
export default function SeatManager({
  handId,
  initialPlayerId,
  onClose,
  onHand,
  onCards,
  onRange,
}: {
  handId: string;
  initialPlayerId?: string;
  onClose: () => void;
  onHand: (hand: unknown) => void;
  onCards: () => void;
  onRange: (playerId: string) => void;
}) {
  const [table, setTable] = useState<Table | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(""),
    [edit, setEdit] = useState<number | null>(null),
    [replacement, setReplacement] = useState(false),
    [stackTouched, setStackTouched] = useState(false),
    [name, setName] = useState(""),
    [stack, setStack] = useState(200);
  const dialog = useRef<HTMLElement>(null);
  useEffect(() => {
    let cancelled = false;
    const prior = document.activeElement as HTMLElement;
    dialog.current?.focus();
    void api<Table>(`/hands/${handId}/table`, {})
      .then((t) => {
        if (!cancelled) {
          setTable(t);
          const seat = t.seats.find((s) => s.player_id === initialPlayerId);
          if (seat) {
            setEdit(seat.seat);
            setName(seat.pending_changes?.name ?? seat.name ?? "");
            setStack(seat.pending_changes?.stack ?? seat.stack ?? 200);
          }
        }
      })
      .catch((e) => setError(String(e)));
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "Tab") {
        const items = Array.from(
          dialog.current?.querySelectorAll<HTMLElement>(
            'button:not(:disabled),input:not(:disabled),select:not(:disabled),[tabindex="0"]',
          ) ?? [],
        );
        const first = items[0],
          last = items.at(-1);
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
      cancelled = true;
      document.removeEventListener("keydown", key);
      prior?.focus();
    };
  }, [handId]);
  async function change(command: Record<string, unknown>) {
    if (!table) return;
    setBusy("Updating table");
    setError("");
    try {
      const next = await api<Table>(`/tables/${table.id}/changes`, {
        revision: table.revision,
        command,
      });
      setTable(next);
      onHand(await api(`/hands/${next.current_hand_id}`));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy("");
    }
  }
  async function nextHand() {
    if (!table) return;
    setBusy("Starting next hand");
    setError("");
    try {
      const hand = await api(`/tables/${table.id}/next-hand`, {
        revision: table.revision,
      });
      onHand(hand);
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy("");
    }
  }
  function begin(seat: Seat) {
    setReplacement(false);
    setStackTouched(false);
    setEdit(seat.seat);
    setName(seat.pending_changes?.name ?? seat.name ?? "New player");
    setStack(seat.pending_changes?.stack ?? seat.stack ?? 200);
  }
  return (
    <div className="modal-backdrop">
      <section
        className="modal seats-modal"
        ref={dialog}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-labelledby="seats-title"
      >
        <div className="section-heading">
          <h2 id="seats-title">Manage your table</h2>
          <button onClick={onClose} aria-label="Close table manager">
            Close
          </button>
        </div>
        <p>
          Players can leave, take a break or join without rebuilding the whole
          table.
        </p>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {!table ? (
          <p role="status">Loading seats…</p>
        ) : (
          <>
            {table.hand_status !== "complete" && (
              <p className="seat-notice">
                Lineup and stack changes apply to the next hand. “Left now” also
                folds the player when their turn arrives. All-in players keep
                their claim to the pot.
              </p>
            )}
            <div className="managed-seats">
              {table.seats.map((seat) => (
                <section
                  key={seat.seat}
                  className={edit === seat.seat ? "selected" : ""}
                >
                  <div className="section-heading">
                    <h3>
                      Seat {seat.seat + 1}
                      {seat.player_id === table.hero_id ? " · You" : ""}
                    </h3>
                    <span>
                      {seat.status === "empty"
                        ? "Available"
                        : seat.status.replaceAll("_", " ")}
                    </span>
                  </div>
                  <strong>{seat.name ?? "Empty seat"}</strong>
                  {seat.player_id && <p>{seat.stack ?? 0} chips</p>}
                  {seat.pending && (
                    <p className="hint">
                      Next hand:{" "}
                      {seat.pending === "replace"
                        ? "Replaced by " + seat.pending_changes?.name
                        : seat.pending === "join"
                          ? "Joining: " + seat.pending_changes?.name
                          : seat.pending.replaceAll("_", " ")}
                    </p>
                  )}
                  {seat.fold_on_turn && (
                    <p className="hint">
                      Will fold when action reaches this seat.
                    </p>
                  )}
                  <div className="seat-tools">
                    <button disabled={!!busy} onClick={() => begin(seat)}>
                      {seat.status === "empty" ? "Add player" : "Edit player"}
                    </button>
                    {seat.player_id && (
                      <>
                        <button
                          disabled={!!busy}
                          onClick={() => {
                            begin(seat);
                            setReplacement(true);
                            setName("New player");
                            setStack(200);
                          }}
                        >
                          Replace player
                        </button>
                        <button
                          disabled={!!busy}
                          onClick={() =>
                            void change({
                              type: "leave",
                              seat: seat.seat,
                              fold_on_turn: table.hand_status !== "complete",
                            })
                          }
                        >
                          {table.hand_status === "complete"
                            ? "Remove player"
                            : "Left now"}
                        </button>
                        <button
                          disabled={!!busy}
                          onClick={() =>
                            void change({
                              type:
                                seat.status === "sitting_out"
                                  ? "return"
                                  : "sit_out",
                              seat: seat.seat,
                              fold_on_turn: false,
                            })
                          }
                        >
                          {seat.status === "sitting_out"
                            ? "Return to table"
                            : "Sit out next hand"}
                        </button>
                        <button
                          disabled={!!busy || seat.player_id === table.hero_id}
                          onClick={() =>
                            void change({ type: "set_hero", seat: seat.seat })
                          }
                        >
                          This is my seat
                        </button>
                        <button
                          disabled={!!busy}
                          onClick={() => {
                            onClose();
                            if (seat.player_id === table.hero_id) onCards();
                            else onRange(seat.player_id!);
                          }}
                        >
                          {" "}
                          {seat.player_id === table.hero_id
                            ? "My cards"
                            : "Opponent range"}{" "}
                        </button>
                      </>
                    )}
                    {(seat.pending === "join" ||
                      seat.pending === "replace") && (
                      <button
                        disabled={!!busy}
                        onClick={() =>
                          void change({ type: "set_hero", seat: seat.seat })
                        }
                      >
                        This will be my seat
                      </button>
                    )}
                  </div>
                  {edit === seat.seat && (
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        void change({
                          type:
                            replacement || seat.status === "empty"
                              ? "join"
                              : "edit",
                          seat: seat.seat,
                          name,
                          ...(replacement ||
                          seat.status === "empty" ||
                          stackTouched
                            ? { stack }
                            : {}),
                        });
                      }}
                    >
                      <label className="field">
                        Player name
                        <input
                          aria-label={`Seat ${seat.seat + 1} name`}
                          maxLength={40}
                          value={name}
                          onChange={(e) => setName(e.target.value)}
                        />
                      </label>
                      <label className="field">
                        {table.hand_status === "complete"
                          ? "Stack for next hand"
                          : "Stack for next hand (chips already in this hand stay intact)"}
                        <input
                          aria-label={`Seat ${seat.seat + 1} stack`}
                          type="number"
                          min={0}
                          step={1}
                          value={stack}
                          onChange={(e) => {
                            setStack(Number(e.target.value));
                            setStackTouched(true);
                          }}
                        />
                      </label>
                      <button
                        className="primary"
                        disabled={!!busy || !name.trim()}
                      >
                        {replacement
                          ? "Replace with new player"
                          : seat.status === "empty"
                            ? "Seat new player"
                            : "Save changes"}
                      </button>
                    </form>
                  )}
                </section>
              ))}
            </div>
            <div className="modal-footer">
              <span>
                {busy ||
                  (table.hand_status === "complete"
                    ? "Stacks carry forward and the dealer moves automatically."
                    : "Finish the current hand before dealing the next one.")}
              </span>
              <button
                className="primary"
                disabled={!!busy || table.hand_status !== "complete"}
                onClick={() => void nextHand()}
              >
                Deal next hand
              </button>
            </div>
          </>
        )}
      </section>
    </div>
  );
}
