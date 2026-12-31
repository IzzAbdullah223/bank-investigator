import "server-only";
import { connection } from "next/server";
import { z } from "zod";
import { alertRowSchema, alertSchema, type Alert, type AlertRow, type Decision } from "./schemas";

/** Calls the Python API. The secret key is added here, on the server, so the browser never sees it. */
export function callApi(path: string, init: RequestInit = {}): Promise<Response> {
  const { INVESTIGATOR_API_URL, INTERNAL_API_KEY } = process.env;
  if (!INVESTIGATOR_API_URL || !INTERNAL_API_KEY) throw new Error("INVESTIGATOR_API_URL and INTERNAL_API_KEY must be set");
  return fetch(`${INVESTIGATOR_API_URL}${path}`, {
    ...init,
    headers: { "content-type": "application/json", "x-api-key": INTERNAL_API_KEY },
  });
}

export async function getAlerts(): Promise<AlertRow[]> {
  await connection(); // always fresh, never saved at build time
  const response = await callApi("/alerts", { signal: AbortSignal.timeout(15_000) });
  if (!response.ok) throw new Error(`The API answered ${response.status}`);
  return z.array(alertRowSchema).parse(await response.json());
}

export async function getAlert(id: number): Promise<Alert | null> {
  const response = await callApi(`/alerts/${id}`, { signal: AbortSignal.timeout(15_000) });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`The API answered ${response.status}`);
  return alertSchema.parse(await response.json());
}

export function postDecision(id: number, decision: Decision, note: string): Promise<Response> {
  return callApi(`/alerts/${id}/decisions`, {
    method: "POST",
    body: JSON.stringify({ decision, note }),
    signal: AbortSignal.timeout(30_000),
  });
}
