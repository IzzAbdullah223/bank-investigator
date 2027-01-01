"use server";

import { refresh } from "next/cache";
import { z } from "zod";
import { postDecision } from "@/lib/api";
import { decisionValue } from "@/lib/schemas";
import { getOrCreateVisitor } from "@/lib/visitor";

const inputSchema = z.object({
  alertId: z.coerce.number().int().positive(),
  decision: decisionValue,
  note: z.string().trim().max(500),
});

export type DecisionState = { error?: string };

export async function saveDecision(_previous: DecisionState, form: FormData): Promise<DecisionState> {
  const input = inputSchema.safeParse(Object.fromEntries(form));
  if (!input.success) return { error: "Choose a decision, and keep the note under 500 characters." };

  try {
    const response = await postDecision(input.data.alertId, await getOrCreateVisitor(), input.data.decision, input.data.note);
    if (response.status === 422 || response.status === 429) {
      const reason = z.object({ detail: z.string() }).safeParse(await response.json());
      if (reason.success) return { error: reason.data.detail };
    }
    if (!response.ok) return { error: "The decision was not saved. Please try again." };
  } catch {
    return { error: "The investigation service is not running, so the decision was not saved." };
  }
  refresh();
  return {};
}
