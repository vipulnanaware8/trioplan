// Talks to the TrioPlan API and parses the Server-Sent Events stream.

export class ApiError extends Error {
  constructor(status, message, fieldErrors = []) {
    super(message);
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

async function toApiError(response) {
  let body = {};
  try { body = await response.json(); } catch { /* non-JSON error body */ }
  if (response.status === 429) {
    return new ApiError(429, body.detail || "Too many requests. Please wait a minute.");
  }
  return new ApiError(response.status, body.detail || "The server could not create a plan.", body.errors || []);
}

function parseBlock(block) {
  const dataLine = block.split("\n").find((line) => line.startsWith("data: "));
  return dataLine ? JSON.parse(dataLine.slice(6)) : null;
}

/** POST the request and call onEvent for each streamed agent event. */
export async function streamPlan(payload, onEvent, signal) {
  const response = await fetch("/api/plan/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(payload),
    signal,
  });
  if (!response.ok) throw await toApiError(response);
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let end;
    while ((end = buffer.indexOf("\n\n")) >= 0) {
      const event = parseBlock(buffer.slice(0, end));
      buffer = buffer.slice(end + 2);
      if (event) onEvent(event);
    }
  }
}
