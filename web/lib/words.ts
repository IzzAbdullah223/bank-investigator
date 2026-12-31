import type { Decision, Step } from "./schemas";

export const DECISION_WORDS: Record<Decision, string> = {
  close: "Closed",
  ask_for_info: "Asked for more info",
  escalate: "Escalated",
};

export const AGENT_WORDS = { investigator: "Investigator", skeptic: "Skeptic", lead: "Lead", rules: "Rules researcher" };

export const VERDICT_WORDS = { holds: "Holds up", weak: "Weak", wrong: "Wrong" };

export const countPayments = (n: number) => `${n} ${n === 1 ? "payment" : "payments"}`;

export const RECOMMENDATION_WORDS = { close: "Close", escalate: "Escalate" };

/** Turns a tool request from the agent into a plain sentence. */
export function describeStep(step: Extract<Step, { type: "tool_call" }>): string {
  const account = String(step.input.account_id ?? "");
  switch (step.tool) {
    case "get_account_overview":
      return `looked up account ${account}`;
    case "get_payments":
      return step.input.direction === "received" ? `listed payments received by ${account}` : `listed payments sent by ${account}`;
    case "get_partners":
      return `checked who ${account} deals with`;
    case "compare_with_normal":
      return `compared ${account} with ordinary accounts`;
    case "find_pass_through":
      return `looked for money passing straight through ${account}`;
    case "follow_payment":
      return `followed payment #${step.input.payment_id} onwards`;
    case "find_loops":
      return `looked for money coming back to ${account}`;
    case "get_risk_score":
      return `asked the risk model about ${account}`;
    case "search_rules":
      return `searched the rules: “${step.input.question}”`;
    default:
      return step.tool;
  }
}

export const dollars = (usd: number) =>
  usd.toLocaleString("en-US", { style: "currency", currency: "USD", notation: usd >= 100_000 ? "compact" : "standard", maximumFractionDigits: usd >= 100_000 ? 1 : 0 });
