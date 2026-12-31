import "server-only";
import answers from "./answers.json";

/** What the data says about a demo case. It stays on the website's server: neither the agents nor the browser get it before a person has decided. */
export function truthAbout(alertId: number): { guilty: boolean; shape: string | null } | null {
  return answers.find((a) => a.alert_id === alertId) ?? null;
}
