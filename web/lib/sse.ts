import { liveEventSchema, type LiveEvent } from "./schemas";

/** Reads the live stream from the server and yields one checked event at a time. */
export async function* readEvents(body: ReadableStream<Uint8Array<ArrayBuffer>>): AsyncGenerator<LiveEvent> {
  const reader = body.pipeThrough(new TextDecoderStream()).getReader();
  let waiting = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) return;
    waiting += value.replaceAll("\r", "");
    const messages = waiting.split("\n\n"); // an empty line ends a message
    waiting = messages.pop() ?? ""; // the last one may still be incomplete
    for (const message of messages) {
      const data = message.split("\n").filter((l) => l.startsWith("data:")).map((l) => l.slice(5)).join("\n");
      if (data) yield liveEventSchema.parse(JSON.parse(data)); // lines without data are "still here" pings
    }
  }
}
