## Using herdr-agent

Coordinate work through visible child coding agents (OpenCode or Claude Code) in Herdr tabs using `scripts/herdr-agent` (relative to this skill's directory) and `herdr-worktree`. Keep code edits in child agents rather than editing repos directly from the orchestrator.

## Worktrees

Create a branch worktree and its Herdr space without stealing focus:

```sh
herdr-worktree create <branch> [--base <ref>] [--cwd <repo>]
```

Returns JSON `{"path": "...", "space": "<id|null>"}`. Clean up merged worktrees and close their space with `herdr-worktree remove <path> [--force]`.

## Spawn child agents

```sh
scripts/herdr-agent spawn \
  --dir <dir> \
  --name <name> \
  [--harness opencode|claude] \
  [--space <space_id>] \
  [--model <model>] \
  [--permission-mode <mode>] \
  [--agent <agent>] \
  --prompt-file <file>
```

- `--harness` picks the child:
  - `opencode` (default): `--agent` defaults to `default_agent` from `opencode.jsonc` (`general`, for most tasks; pass `--agent Brains` for heavier reasoning/investigation). Omit `--model` (`provider/id#variant`) so OpenCode uses the agent's configured model from `opencode.jsonc`.
  - `claude` (Claude Code): `--model` is a Claude Code alias or ID (default `sonnet`); `--permission-mode` defaults to `auto` (with `Bash(hc send *)` pre-approved so reporting back doesn't stall on a prompt); `--agent` maps to `claude --agent`.
- Omit `--space` to open a new tab in your current space; pass `space` from `herdr-worktree create` to open in the worktree's space.
- Pass the first task in `--prompt` or `--prompt-file` (for OpenCode, `spawn` submits it via the server API after `hc run`; for both harnesses it appends the `hc send $HC_TERMINAL_ID` report-back instruction automatically).
- Children inherit your `$HC_TERMINAL_ID` as parent and exit when the orchestrator exits.
- Returns JSON `{"terminal", "name", "harness", "session", "space"}`. Use `terminal` (e.g. `t7`) or `name` as `<t>` in subsequent calls.
- To reopen a killed child, pass `--session <id>` (from the original `spawn` output, with the same `--harness`) to resume that session in a new terminal; `--prompt` is optional then. Claude Code sessions are UUIDs; OpenCode sessions start with `ses`.

## Spawn and yield

Yield to the user right after `spawn` so they can keep chatting—do not call `wait`. `spawn` wires `hc send $HC_TERMINAL_ID` into the prompt, so children wake you automatically via `<hc from="...">` when finished or stuck.

- Use `scripts/herdr-agent wait` (`--children any|all` or `<t>`) only as an explicit fallback, and always run it in the background (never foreground).
- Ignore `exited (exit 143)` notifications (that's the user closing the tab)—do not call `read` on exited tabs.

## Reading child output

```sh
scripts/herdr-agent last <t|ses_id> [N]   # last N user/assistant text messages via OpenCode API (default 1)
scripts/herdr-agent status [t]            # hc get <t> or hc ls
scripts/herdr-agent read <t> [--lines 80] # live terminal screen (dialogs or blocked children only)
```

- Use `last` to read child output: it returns clean markdown with no TUI chrome and works even after a tab exits.
- Keep `read` strictly for live terminal screen inspection (e.g., resolving a dialog or checking a `blocked` child).
- For deep investigations or reports, have the child write to a file and send the path + verdict via `hc send`.

## Steer and unblock

```sh
scripts/herdr-agent send <t> "<message>"           # or --prompt-file <file>; supports --wait, --if idle|working
scripts/herdr-agent interrupt <t>                  # stop current turn without killing
scripts/herdr-agent keys <t> down enter            # resolve a startup/trust dialog
```

When a child reports `blocked`, inspect its screen with `read` and ask the user before passing `--force` to `send`.

## Cleanup

Leave `herdr-agent` tabs open after they finish so the user can inspect or take over. Only run `scripts/herdr-agent kill <t>` when the user asks to clean up or during wrap-up.
