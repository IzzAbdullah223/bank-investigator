import { z } from "zod";
import { callApi } from "@/lib/api";

const idSchema = z.coerce.number().int().positive();

/** Passes the agent's live stream from the Python API to the browser. */
export async function POST(request: Request, { params }: RouteContext<"/api/alerts/[id]/investigate">) {
  const id = idSchema.safeParse((await params).id);
  if (!id.success) return Response.json({ message: "No such alert" }, { status: 404 });

  try {
    const upstream = await callApi(`/alerts/${id.data}/investigate`, { method: "POST", signal: request.signal });
    if (upstream.ok) {
      return new Response(upstream.body, { headers: { "content-type": "text/event-stream", "cache-control": "no-cache, no-transform" } });
    }
    const message =
      upstream.status === 429
        ? "Today's live investigations are used up. You can still replay the saved one."
        : "The investigation could not start. Please try again.";
    return Response.json({ message }, { status: upstream.status === 429 ? 429 : 502 });
  } catch {
    return Response.json({ message: "The investigation service is not running." }, { status: 503 });
  }
}
