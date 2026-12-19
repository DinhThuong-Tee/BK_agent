// The turns streaming in this document. Opening another page unmounts the chat page but not its stream, so coming
// back asks with the same request_id and joins the running stream (with what it has shown so far) instead of sending
// the request again, which the server would refuse while the first one holds the conversation.
import { mergeStep, streamChat, type ChatAnswer, type ChatBody, type StreamHandlers, type TurnStep } from "../api/chat";

type Run = { answer: Promise<ChatAnswer>; controller: AbortController; listeners: Set<StreamHandlers>;
             status: string; text: string; steps: TurnStep[] };
const runs = new Map<string, Run>();

function start(body: ChatBody): Run {
  const run: Run = { answer: null!, controller: new AbortController(), listeners: new Set(), status: "", text: "", steps: [] };
  runs.set(body.request_id, run);
  return run;
}

/** streamChat, or the stream already running for this request_id. Aborting any caller's signal stops the wait for all. */
export async function runChat(body: ChatBody, handlers: StreamHandlers, signal: AbortSignal): Promise<ChatAnswer> {
  let run = runs.get(body.request_id);
  const joined = Boolean(run);
  run ??= start(body);
  const { listeners, controller } = run;
  const abort = () => controller.abort();
  if (signal.aborted) abort();
  signal.addEventListener("abort", abort);
  listeners.add(handlers);
  if (joined) {
    if (run.status) handlers.onStatus(run.status);
    run.steps.forEach(step => handlers.onStep?.(step));
    if (run.text) handlers.onText?.(run.text);
  } else {
    const current = run;
    current.answer = streamChat(body, {
      onStatus: text => { current.status = text; listeners.forEach(item => item.onStatus(text)); },
      onText: text => { current.text = text; listeners.forEach(item => item.onText?.(text)); },
      onStep: step => { current.steps = mergeStep(current.steps, step); listeners.forEach(item => item.onStep?.(step)); },
    }, controller.signal);
  }
  try {
    return await run.answer;
  } finally {
    signal.removeEventListener("abort", abort);
    listeners.delete(handlers);
    if (runs.get(body.request_id) === run) runs.delete(body.request_id);
  }
}
