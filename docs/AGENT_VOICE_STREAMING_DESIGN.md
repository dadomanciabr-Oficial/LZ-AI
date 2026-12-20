# Agent voice response streaming design

Status: design decision for the next implementation stage. This document does not claim that live agent streaming is implemented.

## Goal

In `--agent --voice`, the assistant should begin speaking complete, user-facing sentences while its final response is still being generated. The user must be able to interrupt speech, stop the active generation cooperatively, and continue in the same conversation history.

The implementation must preserve the current serial task queue, foreground approvals, local audio ownership, and fail-closed command execution.

## Non-negotiable safety rule: never speak the tool-planning stream

The current agent calls the model with tool definitions. A streaming response to that request is not safe to forward directly to TTS: the provider can emit content and later finish with `tool_calls`. That content may be planning text or commentary rather than a final answer.

Use two distinct phases whenever live final-answer speech is enabled:

1. **Tool-planning phase:** call the model with the existing tool definitions using the current non-streaming `complete(..., tools=TOOLS)` path. Consume only structured tool calls and tool results. Do not send this phase's assistant content to the terminal's speech queue.
2. **Final-answer phase:** when the planning response contains no tool calls, start a separate `stream_reply` request using the completed conversation and **without any tool definitions**. Only this response may be forwarded to the sentence buffer and TTS.

This intentionally trades an additional model request for a strong boundary between tool planning and user-facing speech. It can increase local compute time and, with a remote provider, may incur additional API usage. Do not silently enable the extra request for remote providers; require an explicit user setting there. Local loopback models can use it as the default in agent voice mode because no hosted API billing is involved.

If streaming is disabled or unavailable, retain the existing single-request behavior and speak the completed answer after the task succeeds.

## Sentence buffering

- Accept arbitrary SSE fragment boundaries; fragments are not guaranteed to align with words or sentences.
- Accumulate text in a per-task buffer.
- Use `take_ready_speech_chunks` (or an equivalent tested helper) to release complete sentences and bounded long clauses.
- Keep the final incomplete remainder until the stream ends successfully.
- On cancellation or stream failure, discard the incomplete remainder. Never turn a partial tool-planning message into speech.
- Preserve the complete final answer separately for history and terminal display; speech chunking must not alter the stored answer.

## Cancellation and barge-in

Pass the serial queue's existing `threading.Event` into the agent. The agent checks it:
- before each planning request;
- between tool calls and before starting a new tool;
- between streamed SSE fragments;
- before delivering each response chunk;
- before committing the final answer.

Closing the SSE iterator must close the underlying response context. Cancellation is cooperative: a currently blocked network read or an already-running approved operation may take time to return. Never describe it as instantaneous or as rollback.

When the audio worker detects an interruption:
1. stop the current TTS playback;
2. discard queued speech chunks belonging to the interrupted response;
3. emit the recognized transcript to the coordinator;
4. coordinator signals `AgentSession.cancel_active()`;
5. enqueue the interruption transcript in the same serial session;
6. do not append a partial assistant answer to history.

The next user message must not begin a second agent concurrently. The existing FIFO worker remains the sole agent executor.

## Session and history semantics

- `AgentSession` owns the active task cancellation event.
- The task-specific response callback is passed from `submit_message` to the agent; callbacks must not be stored as mutable global agent state.
- Append the assistant message only after the final stream completes successfully and cancellation has not been requested.
- On cancellation or failure, remove the matching pending user message without removing a later message. Prefer a task/message identity or guarded index over comparing only the final text, because identical consecutive prompts are valid.
- Keep existing `AgentRunner` implementations usable where practical; update fake agents and protocol tests deliberately rather than masking TypeErrors.

## Audio worker contract

- The audio worker remains the only owner of microphone and speaker devices.
- Queue speech commands with a task/response generation identifier.
- A stop/interrupt command invalidates pending speech from that generation; stale chunks must never play after a barge-in.
- Keep capture and playback serialized as they are today.
- The coordinator remains responsive while the audio worker captures, transcribes, or plays speech.

## Error behavior

- A stream error after partial speech reports a task failure; partial text is not committed as an assistant turn.
- Do not automatically retry a partially spoken final response: retrying could repeat or contradict speech already heard.
- If final streaming is unsupported by a provider, fall back only when no part of that final response has been spoken; otherwise surface a clear error and preserve history consistency.
- Progress announcements remain fixed safe phrases. Never speak file contents, paths, diffs, tool arguments, approval details, or raw model planning output.

## Required tests before enabling

1. Tool planner emits content followed by tool calls: no planner content reaches TTS.
2. Planner uses multiple tool rounds: only the separate final stream reaches TTS.
3. Final stream has fragmented words and punctuation: only complete/bounded chunks are released.
4. Final stream ends with an incomplete sentence: remainder is spoken only after successful completion.
5. Cancellation during streaming: iterator closes, no further chunks are queued, and no assistant history item is committed.
6. Interruption while a chunk is playing: playback stops, queued stale chunks are discarded, active generation is cancelled, and the transcript is processed next.
7. Tool approval remains foreground and explicit; denial does not mutate files.
8. Stream failure after one spoken sentence: no automatic replay and no partial assistant history item.
9. Agent work remains serial; no overlapping model/tool execution.
10. Existing non-voice agent and plain chat streaming behavior remain unchanged.

## Release impact

Live streaming is a Beta enhancement, not a blocker for the first usable Beta if it is not ready. The first Beta must clearly label the current agent voice behavior if it still speaks only after a task finishes. Do not advertise live agent barge-in until the Windows 11 microphone, STT, TTS, cancellation, and queue-flush path has been exercised on real hardware.
