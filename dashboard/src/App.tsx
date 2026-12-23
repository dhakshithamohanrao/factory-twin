import { useEffect, useMemo, useState } from "react";
import { Gantt } from "./Gantt";
import { Passport } from "./Passport";
import { type Bar, type Machine, type Proposal, type View, PLANNERS, clock } from "./types";

async function send(path: string, body: object = {}): Promise<string | null> {
  try {
    const response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (response.ok) return null;
    const detail = (await response.json()).detail;
    return typeof detail === "string" ? detail : "The request was refused.";
  } catch {
    return "The twin does not answer.";
  }
}

export function App() {
  const [view, setView] = useState<View | null>(null);
  const [connected, setConnected] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [passport, setPassport] = useState<string | null>(null);
  const [preview, setPreview] = useState<string | null>(null);

  useEffect(() => {
    const source = new EventSource("/api/stream");
    source.onopen = () => setConnected(true);
    source.onerror = () => setConnected(false);
    source.onmessage = (e) => setView(JSON.parse(e.data));
    return () => source.close();
  }, []);

  const act = async (path: string, body?: object) => setMessage(await send(path, body));
  const proposal = view?.proposal ?? null;
  const open = proposal?.status === "open";
  const option = open ? proposal.options.find((o) => o.planner === preview) : undefined;

  const { bars, late } = useMemo(() => {
    if (!view) return { bars: [] as Bar[], late: new Set<string>() };
    if (!option) {
      return { bars: view.bars, late: new Set(view.orders.filter((o) => o.late > 0).map((o) => o.id)) };
    }
    const started = new Set(view.bars.filter((b) => b.status !== "pending").map((b) => `${b.order}/${b.step}`));
    const planned: Bar[] = option.plan.assignments
      .filter((a) => !started.has(`${a.order_id}/${a.step}`))
      .map((a) => ({ order: a.order_id, step: a.step, machine: a.machine, start: a.start, end: a.end, status: "pending" }));
    const risky = Object.entries(option.forecast.late_share).filter(([, share]) => share >= 0.5);
    return {
      bars: [...view.bars.filter((b) => b.status !== "pending"), ...planned],
      late: new Set(risky.map(([order]) => order)),
    };
  }, [view, option]);

  if (!view || view.machines.length === 0) {
    return <main className="empty">{connected ? "Waiting for the factory to start." : "Connecting to the twin."}</main>;
  }
  const lateNow = view.orders.filter((o) => o.late > 0);
  const done = view.orders.filter((o) => o.done).length;

  return (
    <main>
      <header>
        <h1>Factory twin</h1>
        <span className="time">{clock(view.now)}</span>
        <span>{done} of {view.orders.length} orders finished</span>
        <span className={lateNow.length ? "bad" : ""}>
          {lateNow.length ? `${lateNow.length} late, worst ${Math.round(Math.max(...lateNow.map((o) => o.late)))} min` : "No order late"}
        </span>
        <span className="spacer" />
        {!connected && <span className="bad">Connection lost</span>}
        {connected && !view.in_sync && <span>Catching up with the factory</span>}
        <button onClick={() => act("/api/shift")}>New shift</button>
      </header>
      {message && (
        <p className="message" role="alert">
          {message} <button onClick={() => setMessage(null)}>Close</button>
        </p>
      )}
      <section className="machines">
        {view.machines.map((m) => (
          <MachineCard key={m.id} machine={m} onPassport={() => setPassport(m.id)} onBreak={() => act(`/api/machines/${m.id}/break`, { estimate: 240 })} />
        ))}
      </section>
      {passport && <Passport key={passport} machine={passport} onClose={() => setPassport(null)} />}
      <section>
        <h2>{option ? `Preview: ${PLANNERS[option.planner] ?? option.planner}` : "Schedule"}</h2>
        <Gantt bars={bars} machines={view.machines} late={late} now={view.now} customers={Object.fromEntries(view.orders.map((o) => [o.id, o.customer]))} stepNames={["cutting", "milling", "drilling", "assembly"]} />
      </section>
      <section>
        <h2>Recommendation</h2>
        {view.assistant && <Ask busy={view.planning} onAsk={(text) => act("/api/ask", { text })} />}
        <Plans
          proposal={proposal}
          planning={view.planning}
          preview={preview}
          onPreview={setPreview}
          onApprove={(planner) => proposal && act(`/api/proposals/${proposal.id}/approve`, { planner })}
          onReject={() => proposal && act(`/api/proposals/${proposal.id}/reject`)}
        />
      </section>
    </main>
  );
}

type CardProps = { machine: Machine; onBreak: () => void; onPassport: () => void };

function MachineCard({ machine, onBreak, onPassport }: CardProps) {
  const down = machine.status === "down";
  const text = {
    idle: "Idle",
    setup: `Setup for ${machine.step?.split("/")[0]}`,
    busy: `Working on ${machine.step?.split("/")[0]}`,
    down: `Down, back about ${clock(machine.expected_up ?? 0)}`,
  }[machine.status];
  return (
    <div className={`machine ${machine.status}`}>
      <strong>{machine.id}</strong>
      <small>{Object.keys(machine.capabilities).join(", ")}</small>
      <span>{text}</span>
      <div className="card-actions">
        <button disabled={down} onClick={onBreak} aria-label={`Break machine ${machine.id}`}>
          Break
        </button>
        <button onClick={onPassport} aria-label={`Passport of ${machine.id}`}>
          Passport
        </button>
      </div>
    </div>
  );
}

function Ask({ busy, onAsk }: { busy: boolean; onAsk: (text: string) => void }) {
  const [text, setText] = useState("");
  return (
    <form
      className="ask"
      onSubmit={(e) => {
        e.preventDefault();
        if (text.trim()) onAsk(text.trim());
      }}
    >
      <label htmlFor="ask">What matters today? Write in English or German.</label>
      <div>
        <input id="ask" value={text} maxLength={1000} onChange={(e) => setText(e.target.value)} placeholder="Müller must ship today, and don't use M2." />
        <button className="primary" disabled={busy || !text.trim()}>Plan again</button>
      </div>
    </form>
  );
}

type PlansProps = {
  proposal: Proposal | null;
  planning: boolean;
  preview: string | null;
  onPreview: (planner: string | null) => void;
  onApprove: (planner: string) => void;
  onReject: () => void;
};

function Plans({ proposal, planning, preview, onPreview, onApprove, onReject }: PlansProps) {
  if (planning) return <p>Comparing plans. This takes about 20 seconds.</p>;
  if (!proposal) return <p>No plan is needed. Break a machine to see the planners at work.</p>;
  const name = (planner: string | null) => PLANNERS[planner ?? ""] ?? planner;
  const summary = {
    open: `${proposal.reason.charAt(0).toUpperCase()}${proposal.reason.slice(1)} at ${clock(proposal.created_at)}. Recommended: ${name(proposal.recommended)}.`,
    approved: `Approved and sent to the factory: ${name(proposal.chosen)}.`,
    rejected: "Rejected. The factory keeps its old plan.",
    outdated: "Outdated.",
  }[proposal.status];
  const round = Math.round;
  return (
    <>
      <p>{summary}</p>
      {proposal.request && (
        <div className="answer">
          <p className="note">You asked: {proposal.request}</p>
          {proposal.fallback && <p className="bad">The language model did not answer, so your request is not part of these plans.</p>}
          {proposal.understood && <p className="note">Understood as: {proposal.understood}</p>}
          <p>{proposal.explanation}</p>
          {proposal.notes.length > 0 && (
            <>
              <p>Not taken into account:</p>
              <ul>{proposal.notes.map((n) => <li key={n}>{n}</li>)}</ul>
            </>
          )}
        </div>
      )}
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Plan</th>
              <th>Usual delay</th>
              <th>Delay in bad cases</th>
              <th>Worst order</th>
              <th>Late orders</th>
              <th>Moved steps</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {proposal.options.map((o) => (
              <tr key={o.planner} className={o.planner === proposal.recommended ? "best" : ""}>
                <td>
                  {name(o.planner)}
                  {o.planner === proposal.recommended && <em> recommended</em>}
                </td>
                <td>{round(o.forecast.average_delay)} min</td>
                <td>{round(o.forecast.average_delay_bad)} min</td>
                <td>{round(o.forecast.worst_order)} min</td>
                <td>{round(o.forecast.late_orders)}</td>
                <td>{o.moved_steps}</td>
                <td className="actions">
                  {proposal.status === "open" && (
                    <>
                      <button aria-pressed={preview === o.planner} onClick={() => onPreview(preview === o.planner ? null : o.planner)}>
                        Preview
                      </button>
                      <button className="primary" onClick={() => onApprove(o.planner)}>
                        Approve
                      </button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note">
        Delays are averages per order. Each plan was simulated {proposal.options[0]?.forecast.runs} times with different repair times. Bad cases
        are the worst 10%.
      </p>
      {proposal.status === "open" && <button onClick={onReject}>Reject all and keep the old plan</button>}
    </>
  );
}
