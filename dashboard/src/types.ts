export type Bar = {
  order: string;
  step: number;
  machine: string;
  start: number;
  end: number;
  status: "pending" | "running" | "done";
};

export type Machine = {
  id: string;
  status: "idle" | "setup" | "busy" | "down";
  step: string | null;
  capabilities: Record<string, number>;
  down_since: number | null;
  expected_up: number | null;
};

export type Order = { id: string; due: number; priority: number; customer: string | null; late: number; done: boolean };

export type Option = {
  planner: string;
  moved_steps: number;
  plan: { assignments: { order_id: string; step: number; machine: string; start: number; end: number }[] };
  forecast: {
    runs: number;
    average_delay: number;
    average_delay_bad: number;
    worst_order: number;
    late_orders: number;
    late_share: Record<string, number>;
  };
};

export type Proposal = {
  id: string;
  created_at: number;
  reason: string;
  options: Option[];
  recommended: string;
  seconds: number;
  status: "open" | "approved" | "rejected" | "outdated";
  chosen: string | null;
  request: string;
  understood: string;
  explanation: string;
  notes: string[];
  fallback: boolean;
};

export type View = {
  version: number;
  run: string;
  now: number;
  in_sync: boolean;
  planning: boolean;
  assistant: boolean;
  machines: Machine[];
  orders: Order[];
  bars: Bar[];
  proposal: Proposal | null;
};

const SHIFT_START = 8 * 60;

export function clock(minutes: number): string {
  const total = SHIFT_START + Math.floor(minutes);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(Math.floor(total / 60) % 24)}:${pad(total % 60)}`;
}

export const PLANNERS: Record<string, string> = {
  wait: "Wait for the repair",
  edd: "Earliest due date",
  cpsat: "Optimizer, least total delay",
  "cpsat-worst": "Optimizer, protect the worst order",
  robust: "Optimizer, safe for long repairs",
};
