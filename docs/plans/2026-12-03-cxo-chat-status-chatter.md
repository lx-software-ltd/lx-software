# Plan: Drop the Go / Final / OK / Writing loop from CXO chat

**Status**: Implemented
**Zone**: yellow

## Goal

A chat with a board member sometimes comes back as nothing but this cycle, over and over:

```
Go.

Final.

OK.

Writing.
```

Those words are the short ack some models put in `content` next to a tool call. The tool loop replays that content into the next request. The final call, which is not allowed to call tools, copies the cycle until the token cap. The same text stored on the thread is sent back on the next turn, so one bad reply keeps going.

Stop replaying a status-only sentence beside a tool call. Do not show a reply that is only that cycle, including one the token cap cut off mid-word. Do not send the cycle, or the "send that again" line stored in its place, back to the model.

## Non-goals

- No change to which tools a member can call, or to the round and time caps.
- No change to meeting JSON, staff deliverables, or a normal sentence that happens to contain one of those words ("We should go. Final numbers look fine.").
- No model change and no extra paid retry.

## Files

- `backend/lambda/admin/openrouter_message.py`
- `backend/lambda/admin/openrouter_client.py`
- `backend/lambda/admin/board_tools.py`
- `backend/lambda/admin/board_chat.py`
- `backend/lambda/admin/test_board.py`
- `backend/lambda/admin/test_board_tools.py`

## Invariants this change preserves

- An assistant turn with tool calls still replays the tool calls. A real sentence beside the call is still replayed, with its original line breaks.
- A reply that is not the status cycle is stored and shown unchanged, including a single "OK." or "Done." and a sentence that merely contains one of the words ("We should go. Final numbers look fine.").
- An empty model reply is still stored as "(empty reply)".
- `SUGGEST_MEETING` is still stripped off the chair's reply and returned as a button.
- `board_tools.py` stays at its current line count. `openrouter_client.py` does not grow. The prose tool-call turn is built by `assistant_message`, so `run_tool_loop` does not grow a longer line to do it.

## Done when

- A reply that is only the cycle is stored and shown as a one-line ask to send again. The same applies to `Go. Final. OK.`, `Okay, writing.`, `Done. Proceed. OK. Writing.`, and a cycle whose last word was cut off (`Wri`).
- That ask, and a stored cycle, are omitted from the next prompt. The thread read shows the ask, not the cycle.
- Removing a cycle deletes only those sentences. A table, a list, a code fence, and the blank lines between real paragraphs stay as written.
- A tool turn whose content is "Go." is replayed with `content` null. "I'll check the open issues." is replayed. A plan list followed by "OK." is replayed without the "OK." and without extra blank lines.
- `python3 -m unittest test_board.TestChat test_board.TestStatusChatter test_board_tools.TestChatToolLoop test_board_tools.TestToolCallParsing` in `backend/lambda/admin` passes.
- `ruff check` on the touched modules passes.

## Rollback

Revert the commit. Tool-turn acks are replayed again, and a status cycle is shown as the reply.

## Open questions

None.
