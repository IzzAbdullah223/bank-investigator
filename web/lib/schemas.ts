import { z } from "zod";

// The shapes the Python API sends. Everything that arrives from outside is checked against these.

const recommendation = z.enum(["escalate", "close"]);
export const decisionValue = z.enum(["close", "ask_for_info", "escalate"]);

export const paymentSchema = z.object({
  payment_id: z.number(),
  time: z.string(),
  from: z.string(),
  to: z.string(),
  amount: z.string(),
  usd: z.number(),
  note_from_sender: z.string().optional(),
});

const findingSchema = z.object({ claim: z.string(), payment_ids: z.array(z.number()) });

export const reportSchema = z.object({
  recommendation,
  risk_score: z.number(),
  summary: z.string(),
  findings: z.array(findingSchema),
  suspicious_payment_ids: z.array(z.number()),
  innocent_explanation: z.string(),
});

export const reviewSchema = z.object({
  checks: z.array(
    z.object({ finding: z.number(), verdict: z.enum(["holds", "weak", "wrong"]), reason: z.string(), payment_ids: z.array(z.number()) }),
  ),
  missed: z.array(findingSchema),
  strongest_point: z.string(),
  recommendation,
});

const ruleSchema = z.object({
  rule_id: z.string(),
  quote: z.string(),
  why: z.string(),
  source: z.string(),
  place: z.string(),
  title: z.string(),
  page: z.number(),
  url: z.url({ protocol: /^https$/ }),
});
const rulesSchema = z.object({ warning_signs: z.array(ruleSchema), duties: z.array(ruleSchema) });

// Runs saved before the skeptic joined have no agent name: those were all the investigator.
const agent = z.enum(["investigator", "skeptic", "lead", "rules"]).default("investigator");

export const stepSchema = z.discriminatedUnion("type", [
  z.object({ type: z.literal("tool_call"), agent, id: z.string(), tool: z.string(), input: z.record(z.string(), z.unknown()) }),
  z.object({ type: z.literal("tool_result"), agent, id: z.string(), payments: z.array(paymentSchema) }),
  z.object({ type: z.literal("draft"), report: reportSchema }),
  z.object({ type: z.literal("review"), review: reviewSchema }),
  z.object({ type: z.literal("rules"), rules: rulesSchema }),
]);

const resultFields = {
  report: reportSchema,
  unproven: z.number(),
  cost_usd: z.number(),
  seconds: z.number(),
  model: z.string(),
};

export const liveEventSchema = z.discriminatedUnion("type", [
  ...stepSchema.options,
  z.object({ type: z.literal("report"), ...resultFields }),
  z.object({ type: z.literal("error"), message: z.string() }),
]);

export const alertRowSchema = z.object({
  id: z.number(),
  account_id: z.string(),
  reason: z.string(),
  customer: z.string(),
  bank_name: z.string(),
  recommendation: recommendation.nullable(),
  risk_score: z.number().nullable(),
  decision: decisionValue.nullable(),
});

const customerSchema = z.object({
  name_en: z.string(),
  name_ar: z.string(),
  birth_year: z.number(),
  nationality: z.string(),
  business: z.string(),
  since: z.number(),
});

const riskModelSchema = z.object({
  level: z.enum(["high", "medium", "low", "not scored"]),
  main_reasons: z.array(z.string()).default([]),
  ordinary_accounts_that_score_this_high: z.string().optional(),
  known_laundering_accounts_that_score_this_high: z.string().optional(),
});

const nameCheckSchema = z.object({
  entries_checked: z.number(),
  needs_a_person: z.boolean(),
  matches: z.array(
    z.object({
      id: z.string(),
      list: z.string(),
      listed_name: z.string(),
      score: z.number(),
      birth_years: z.array(z.number()),
      nationalities: z.array(z.string()),
      details: z.enum(["same birth year", "different birth year", "different nationality", "nothing rules it out"]),
    }),
  ),
});

export const alertSchema = z.object({
  id: z.number(),
  account_id: z.string(),
  reason: z.string(),
  bank_name: z.string(),
  customer: customerSchema,
  risk_model: riskModelSchema,
  name_check: nameCheckSchema,
  live_runs: z.boolean(), // off on the public site, because each run costs money
  investigation: z
    .object({ id: z.number(), live: z.boolean(), events: z.array(stepSchema), created_at: z.string(), ...resultFields })
    .nullable(),
  decisions: z.array(z.object({ id: z.number(), decision: decisionValue, note: z.string(), ticket_url: z.url({ protocol: /^https$/, hostname: /^github\.com$/ }).nullable(), created_at: z.string() })),
});

export type Payment = z.infer<typeof paymentSchema>;
export type Step = z.infer<typeof stepSchema>;
export type Rule = z.infer<typeof ruleSchema>;
export type Review = z.infer<typeof reviewSchema>;
export type Report = z.infer<typeof reportSchema>;
export type LiveEvent = z.infer<typeof liveEventSchema>;
export type AlertRow = z.infer<typeof alertRowSchema>;
export type Alert = z.infer<typeof alertSchema>;
export type NameMatch = Alert["name_check"]["matches"][number];
export type Decision = z.infer<typeof decisionValue>;
