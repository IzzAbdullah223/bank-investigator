import "server-only";
import { z } from "zod";
import { alertRowSchema, alertSchema, type Alert, type AlertRow, type Decision } from "./schemas";
import { getVisitor } from "./visitor";

/** Calls the Python API. The secret key is added here, on the server, so the browser never sees it. */
export function callApi(path: string, init: RequestInit = {}, visitor: string | null = null): Promise<Response> {
  const { INVESTIGATOR_API_URL, INTERNAL_API_KEY } = process.env;
  if (!INVESTIGATOR_API_URL || !INTERNAL_API_KEY) throw new Error("INVESTIGATOR_API_URL and INTERNAL_API_KEY must be set");
  return fetch(`${INVESTIGATOR_API_URL}${path}`, {
    ...init,
    headers: { "content-type": "application/json", "x-api-key": INTERNAL_API_KEY, ...(visitor && { "x-visitor-id": visitor }) },
  });
}

export async function getAlerts(): Promise<AlertRow[]> {
  const response = await callApi("/alerts", { signal: AbortSignal.timeout(15_000) }, await getVisitor()); // the cookie keeps it fresh: never saved at build time
  if (!response.ok) throw new Error(`The API answered ${response.status}`);
  return z.array(alertRowSchema).parse(await response.json());
}

export async function getAlert(id: number): Promise<Alert | null> {
  const response = await callApi(`/alerts/${id}`, { signal: AbortSignal.timeout(15_000) }, await getVisitor());
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`The API answered ${response.status}`);
  return alertSchema.parse(await response.json());
}

export function postDecision(id: number, visitor: string, decision: Decision, note: string): Promise<Response> {
  return callApi(`/alerts/${id}/decisions`, {
    method: "POST",
    body: JSON.stringify({ decision, note }),
    signal: AbortSignal.timeout(30_000),
  }, visitor);
}
