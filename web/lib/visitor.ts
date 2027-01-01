import "server-only";
import { cookies, headers } from "next/headers";
import { z } from "zod";

const COOKIE = "visitor";

/** The random id of this browser, so everybody sees only their own decisions. It says nothing about the person. */
export async function getVisitor(): Promise<string | null> {
  return z.uuid().safeParse((await cookies()).get(COOKIE)?.value).data ?? null;
}

/** Gives a new visitor an id. Only called when they decide, so just looking around sets no cookie. */
export async function getOrCreateVisitor(): Promise<string> {
  const known = await getVisitor();
  if (known) return known;
  const id = crypto.randomUUID();
  const secure = (await headers()).get("x-forwarded-proto") === "https";
  (await cookies()).set(COOKIE, id, { httpOnly: true, sameSite: "lax", secure, maxAge: 60 * 60 * 24 * 30 });
  return id;
}
