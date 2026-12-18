# Herdr flat layout

Reference for agents changing how the Herdr app looks or follows the Omarchy theme. It covers
the `flat` layout, its `flat-*` mods, the design tokens, and the theme sync. Herdr's own API
docs are `~/.config/herdr-app/AGENTS.md` and `herdr.d.ts` (installed by Herdr, not tracked).
Written against Herdr app 0.1.15.

## What it is

- **Theme sync:** Herdr takes its colours from the active Omarchy theme.
- **Design:** the `flat` layout follows the `ui-taste` skill's design language, but not its
  colours: 1px corners, 1px lines, no shadows, JetBrains Mono, 13px text, 5px spacing unit.

Everything lives in this repo. `~/.config/herdr-app` holds only per-file symlinks into
`global/.config/herdr-app/`.

## Map

| Piece | Where |
|---|---|
| Theme template | `platforms/omarchy/.config/omarchy/themed/herdr.json.tpl` |
| Theme hook | `platforms/omarchy/.config/omarchy/hooks/theme-set.d/herdr-theme-sync` |
| Layout | `global/.config/herdr-app/layouts/flat.json` |
| Mods | `global/.config/herdr-app/mods/flat-*` (20) |
| Keys | `global/.config/herdr-app/keys.json`, section `layout:flat` |
| Prefix bar | `global/.config/herdr-app/mods/prefix/main.js` (the user's own mod) |
| Tokens | `lib/herdr_flat/flat.js`, copied in by `lib/herdr_flat/sync` |
| Reload | `lib/herdr_flat/reload` |
| Upstream diff | `lib/herdr_flat/upstream-diff` |
| Update check | `init()` in `mods/flat-workspace-status/main.js` |
| Launcher | `mods/flat-launch/` (prefix+a); agents in its `agents.json` |
| Tests | `tests/herdr_flat_test.sh`, `tests/herdr_flat_checks.py` (run by `tests/run`) |

Each script's header comment explains how it works; this doc doesn't repeat it.

## Theme sync

When the Omarchy theme changes, Omarchy renders `herdr.json.tpl` into the theme directory.
The hook then writes the result into `global/.config/herdr-app/themes/omarchy.json` (through
the deployed link), commits that file alone, and, if the app is running, runs
`herdr-app do app.theme '{"name":"omarchy"}'`. It commits only on `main` with no merge or
rebase going on; otherwise the file is left changed for you. The file is in `global/` so
every machine gets the theme, frozen at the last Omarchy one. The layout's theme choice is
`{light: omarchy, dark: omarchy}`, set from the theme picker rather than in `flat.json`, so
the file stays portable. On a new machine, pick "omarchy" once in the picker.

## On macOS

Setting up a new Mac: [herdr-app-macos-setup.md](herdr-app-macos-setup.md).

- **Keys:** `keys.json` is the whole keymap, and Herdr writes its Mac defaults only when there
  is none. The Mac uses `platforms/macos/.config/herdr-app/keys.json` instead of the global
  one: Herdr's Mac defaults (`defaults/keys.macos.json` upstream), the same additions as on
  Linux, and the flat layout's dialogs on Cmd. Option+←/→ stays a word jump in terminals, so
  tabs are Alt+Shift+←/→, as in the terminal Herdr's Mac override. A key change made in one
  file usually belongs in the other too.
- **Prefix:** macOS may take Ctrl+Space for switching input source. Turn that off in System
  Settings → Keyboard → Shortcuts.
- **First deploy:** a fresh install writes its own `keys.json` and `settings.json`, so
  `dot deploy` reports conflicts. Quit the app first: while it runs it rewrites them as soon
  as `--replace` moves them, and stow fails again.
- **Theme:** `app.theme` sets the theme for the layout showing now. Switch to flat
  (`herdr-app do layout.switch '{"name":"flat"}'`) before setting it.
- **Font:** the UI font is JetBrains Mono (`brew install --cask font-jetbrains-mono`). The
  Nerd Font cask alone doesn't do: its family is named differently.
- **Launcher:** needs `fd` and `zoxide` (Homebrew). Finder launches load the login shell's
  PATH. The folder scan skips `Library` and `.Trash`.

Herdr still derives `popover`, `surface`, `hover`, `selected`, `input` and `solid` itself.
Pinning them in the template is an open option. The user said "good for now".

The same commit also tracks the Spotify and Discord templates and their hooks. These files
are deliberately left untracked:

- `10-owe-sync`: it belongs to the `owe` package.
- `post-update.d/setup-*.hook`: these are Omarchy's.

## The mods

- **Cloned mods:** 17 were made with `mod.clone`, so each `mod.json` records
  `cloned_from: {name, version: "0.1.15"}`.
- **Hand-copied mods:** `flat-settings` and `flat-palette` were copied by hand from
  `frame/settings` and `frame/palette`, which Herdr can't clone. Their `mod.json` records the
  frame as the source.
- **Own mod:** `flat-launch` has no upstream (see Launcher).

**Overlay frames:** overlays open with `frame: "none"` and draw their own box:
`.bg(t.popover).border(LINE).border_color(t.border).rounded(R)`.

**Routing:** while the flat layout is active, entry points go to the flat copies.

- **Keys:** `keys.json` `layout:flat` binds settings, the palette, help, the picker, and the
  rename and close keys. A mod command's key value is `"<mod>.<command>"`. A colon instead of
  the dot makes Herdr reject the whole file.
- **Rename and close:** `flat-tabs` owns them (see its header). Closing never asks, even
  for a space's last tab: spaces are short-lived, and the launcher brings one back. Other mods call
  `setShared("flat-dialog", {action, kind, id})` and then `run("flat-tabs.dialog")`.
- **Palette:** `go()` in `flat-palette` maps Herdr's screens to the flat copies.
- **Prefix bar:** `mods/prefix` checks `shared("layout") === "flat"`.
- **Layout fields:** `flat.json` sets `terminal_menu: "flat-menu"` and `toast: "flat-toast"`.

**Known limit:** anything Herdr opens itself, outside these routes, still uses the shipped
mods. Feedback, Welcome and What's new were skipped on purpose, since the user rarely sees
them.

**Sizes that live outside the mod:**

- The terminal right-click menu's width is `PANE_MENU` in `flat-menu/main.js` (372px). Herdr
  opens that menu in its own rounded frame and ignores `"frame": "none"`, so `flat-menu`
  closes it and reopens itself unframed, as `flat-toast` does.
  Herdr's default is 220px, and JetBrains Mono at 13px needs more room than that.
- Openers pass dialog sizes to `openOverlay`. For example, the new-worktree dialog is 460×225
  in `flat-menu` and `flat-new-menu`, and the remove dialog is 260px tall.
- Row heights were left as Herdr ships them, by agreement with the user.

**Toast:** Herdr wraps toasts in its own rounded, shadowed frame even with `"frame": "none"`.
So `flat-toast` closes Herdr's toast and opens the same props as an unframed
`kind: "window"` overlay, which closes itself after the timeout. A window's `at` is its
top-left corner and isn't clamped to the screen. The position therefore comes from
`window.viewport_size()` (the gpui-kit global, not herdr's `window()`): bottom right, above
the 28px status bar. If the status bar height in `flat.json` changes, change `STATUS` in the
toast too. Windows don't take the keyboard, which was checked on screen.

## Tokens

`lib/herdr_flat/flat.js` is the single source of truth. Put one `export const` on each line,
because `sync` copies those lines into the `// <flat-tokens>` block of every flat mod.

The test fails on:

- token blocks that have drifted from the source;
- bare numbers in corners, border widths, gaps, padding and text sizes;
- `border_2()` and similar shortcuts.

Arithmetic on a token is fine. `// flat: keep` exempts a line. Margins are exempt because the
shipped code uses them for optical alignment.

**A new flat mod:** write `mod.json` first, then `main.js` with an empty marker pair after the
imports. Then run `lib/herdr_flat/sync` and `lib/herdr_flat/reload`.

## Change loop

After each change:

1. Edit the file under `global/.config/herdr-app/`.
2. Run `herdr-app check ~/.config/herdr-app/mods/<mod>`.
3. Run `lib/herdr_flat/reload <path relative to ~/.config/herdr-app>`.
4. Run `herdr-app status`; `errors` should be empty.
5. Run `herdr-app shot <file>.png` twice, because the first frame can be stale. Look at the
   second one.
6. Run `bash tests/herdr_flat_test.sh`.

Pointer and key automation on the user's display is off limits. You can open overlays with
`herdr-app do`, show and hide panels, and change the Omarchy theme for a check (restore
Neon Cyberpunk City afterwards). Popups that only open from a real click, such as right-click
menus, the + menu and the worktree dialogs, need the user to open them and send a screenshot.
Leave the user's app and core running.

## Gotchas

- **Herdr watches the symlinks, not their targets.** An edit in the repo (an editor, a pull,
  the settings dialog writing through the link) shows only on Herdr's fallback, up to ~10s
  later. While the flat layout shows, `flat-spaces` watches `global/` and `platforms/*/` `.config/herdr-app/` and
  runs `reload` on what changed, so it shows in under a second. Elsewhere, or for a new
  file `dot deploy` hasn't linked yet, run `reload` yourself. `touch -h` doesn't trigger a
  reload. A mod's own `./module.js` import fails, since it resolves through the link.
- **Edit files under `global/.config/herdr-app/`.** `sed -i`, `perl -i` or `mv` through
  `~/.config/herdr-app/...` replace the symlink with a plain file, and the repo silently goes
  stale.
- **A mod can't import through a symlink or from another folder.** That is why the tokens are
  copied into each mod instead of shared from one module.
- **Overlay mod without `mod.json`:** if Herdr sees an overlay mod's folder before its
  `mod.json` exists, `mod.open` adds it to the layout as a 320px block. It also writes that
  block into the tracked `flat.json`.
- **`layout.set` clears the layout's click state, including the theme choice.** Run
  `herdr-app do app.theme '{"name":"omarchy"}'` afterwards.
- **Herdr's own settings frame has an API that mods don't.** Since 0.1.21 `frame/settings` imports
  `unavailableLayoutOptions`, which is missing from `herdr.d.ts` and from every other mod.
  `flat-settings` leaves it out, so it doesn't grey out layout options whose mod is missing.
- **`cp`, `rm` and `mv` are interactive aliases in the user's shell.** Use `command cp -f` and
  so on.
- **zsh doesn't split words in `$VAR`.** Use arrays.

## Launcher

`flat-launch` replaces the terminal `herdr-launch` popup ([herdr-launch.md](herdr-launch.md))
in the app. It is the flat layout's own mod, not a clone, so it has no `cloned_from` and
`upstream-diff` skips it. Prefix+a opens it as a centred dialog. The prototype that chose
this design (three layouts; Spotlight won) is on the `prototype/herdr-app-launcher`
branch, for reference only.

**What it shows:**

- **Left list:** one row per folder. The rows come from:
  - open spaces, at their first terminal's live folder rather than `space.folder`;
  - spaces closed lately (`view.json` `recent`);
  - zoxide;
  - a depth-3 `fd` scan of `~`;
  - folders that past sessions ran in;
  - while searching, GitHub repos you haven't cloned (`↓` rows, see Remote repos).
- **Ranking:** with an empty search, open spaces come first, then the rest by use. Typing
  ranks by fuzzy match, with the last folder name counting most, plus a smaller bonus for use.
  Repo rows always come after folder rows: short repo names score high and there are many.
- **Right panel:** the selected folder's git state, the agents running there, its 5 latest
  sessions, and its branches.

**Keys:**

| Key | Does |
|---|---|
| Enter | Starts the chip's agent: a new tab if the folder has an open space, else a new space |
| Shift+Enter | The same with a shell |
| Ctrl+Enter | Goes to the folder's open space |
| Tab / Shift+Tab | Cycles the agent, remembered per folder |
| → / ← | Enters or leaves the panel; there, Enter resumes a session, focuses a running agent, or opens a branch's checkout |
| Ctrl+R | Refetches the GitHub repo list |

**Remote repos:** the owners are `HERDR_LAUNCH_OWNERS` (no owners, no repo rows) and clones
go to `HERDR_LAUNCH_CLONE_DIR`, the same settings as `herdr-launch`; the app's `exec` sees
the `.zshrc` exports. The list is each owner's `gh repo list` minus archived repos and repos
whose `origin` is already cloned anywhere under `~` (depth 4). It's cached in
`~/.cache/flat-launch/repos.json`, refetched in the background once it's 12 hours old, and
Ctrl+R refetches it. A failed fetch keeps the old list. Enter (or Shift+Enter) keeps the
dialog open while `git clone --filter=blob:none` runs, then launches in the clone like any
folder. A failed clone leaves git's last error line in the footer. Escape during a clone
leaves it running but nothing opens. Branches of an uncloned repo aren't listed: making
worktrees is still pending (below).

**Agents:** `agents.json` lists them in Tab order, and the first is the default. It's read
each time the launcher opens. An entry is one of:

- a Herdr program key (`"claude"`), skipped when that agent isn't installed;
- `{ "name", "run": [...], "like"?, "icon"? }` for your own command, where `like` borrows a
  program's icon and name.

**Sessions:** Herdr doesn't keep agent sessions, so `sessions.py` reads the agents' own
stores.

| Agent | Store | Title | Resume |
|---|---|---|---|
| Claude | `~/.claude/projects/*/*.jsonl` | last `custom-title`, else `ai-title` | `claude --resume <id>` |
| pi | `~/.pi/agent/sessions` | `session_info` `name` | `pi --session <file>` |
| OpenCode | `~/.local/share/opencode/opencode.db` (`session_v2`) | `title` | `opencode --session <id>` |

Without a title, a session shows its first prompt. Sessions whose folder no longer exists on
disk are skipped. For each agent running in a folder, its open session (matched by title, else
its newest session there) is hidden.

The JSONL stores are hundreds of MB, and a title line can be anywhere in a file, so `sessions.py`
caches them in `~/.cache/flat-launch/`. Session files only grow, so `sessions.json` keeps each
file's offset (at a line end) and what was found so far, and a run reads only the lines added
since. A file smaller than its offset is read again in full. OpenCode's SQLite DB is queried
read-only on each run. `sessions-list.json` is the last
list printed: the launcher shows it on open, and the script's result replaces it. Deleting
the folder costs one full read.

**Gotchas found while building it:**

- **Tab moves the keyboard out of a mod, and the search input keeps ←/→ for its cursor.**
  The mod claims all four keys with `cx.bind_keys`, scoped to its own
  `key_context("FlatLaunch")` and again as `"FlatLaunch > Input"`. The second binding
  outranks the input's own, and the scoping leaves every other input its keys.
- **Herdr takes Esc for dialogs and popups** before the mod sees it, so Esc only closes; ←
  steps back.
- **A popup with no `at` opens at the pointer.** A `dialog` is always centred.
- **A scrolling list needs a bounded height.** A popup sizes itself to its content. So the
  frame has a fixed `h(HEIGHT)`, and each list sits in a `flex_1`, `overflow_hidden` box
  with a `size_full` scroll child. `h_flex` centres its children, so columns need
  `h_full()`.
- **Key testing:** `hyprctl sendshortcut` doesn't reach Herdr's UI toolkit. `wtype` does,
  but only types into the focused window. An agent testing keys needs the user's OK, checks
  that Herdr is focused before every burst, and keeps launches harmless (open spaces can be
  closed again).

**Pending after v1:**

- **Remote machines:** pick a saved machine and search its folders. The old launcher asked
  for the machine first and ran everything over SSH.
- **Making worktrees:** picking a branch with no checkout only says so. The old launcher
  handled a local branch, an `origin`-only branch, or a new name, into `~/worktrees`.
- **New directory** under a picked folder (the old ctrl-n).
- **More session stores:** Codex.
- **Untitled sessions:** pi sessions without a name show their first prompt. That reads
  poorly, and it would make searching sessions noisy.
- **Typed path:** Enter on a path that exists but isn't in the list.

## Porting a Herdr update

Herdr updates itself and never touches clones, so after an update the flat mods lag upstream
until they're ported. Herdr has no hooks, so the status bar mod checks on every start. When
`updates().app.version` differs from its own `cloned_from.version`, it posts a toast once per
version and shows "port flat mods <old> → <new>" in the status bar. Clicking either runs
`herdr-worktree create herdr-port-<new> --base main --cwd <repo> --focus` to create (or reuse) a
worktree and open its own space, then opens an agent tab there with the porting task
(`HERDR_PORT_HARNESS` defaults to `claude`; `HERDR_PORT_MODEL` sets the model slug, using
`opencode mini --standalone --model` when the harness is `opencode`). The status bar item stays
until the port bumps the versions.

Steps for the porting agent:

1. **Worktree:** confirm you're in the `herdr-port-<new>` worktree branched from `main` (created by
   `herdr-worktree` before the tab opened).
2. **Diff:** run `lib/herdr_flat/upstream-diff > <scratch>/upstream.diff` and read all of it.
   It has one section per flat mod, plus `layouts/main.json`, mods added or removed upstream,
   and Herdr's API docs. Upstream is `herdrdev/herdr-app`, tags `v<version>`.
3. **Port:** compare each hunk with the flat copy first, since an earlier port or a flat
   change may already contain it. Apply the rest to the `flat-*` copy, keeping the flat styling (token
   names, `frame: "none"` with the mod's own box) and the routing to flat copies (`flat-tabs`
   dialogs, `flat-*` mod names in `openOverlay` and `run`). Apply `main.json` changes to
   `flat.json` where they fit the flat layout. If the API docs changed something a flat mod
   relies on, fix the mod. Report new upstream mods to the user rather than cloning them.
4. **Bump:** set `cloned_from.version` to the new version in every flat mod's `mod.json`,
   including mods with no upstream changes (`flat-launch` has none to bump). This clears the
   status bar item.
5. **Check:** run `lib/herdr_flat/sync --check`, `tests/herdr_flat_test.sh`, and
   `herdr-app check global/.config/herdr-app/mods/<mod>` (against the worktree's mod folder, since
   `~/.config/herdr-app/mods/<mod>` symlinks to the main checkout; `herdr-app check` writes
   `gpui-kit.d.ts` and `jsconfig.json` into the folder if absent). Note that `lib/herdr_flat/reload`
   reloads the main checkout's symlinks until the port is merged or redeployed with `./dot deploy --replace`.
   Ask the user to open the click-only screens whose code changed and send screenshots. A port that
   only bumps versions needs no screenshots.
6. **Hand back:** commit on the branch and summarise each mod's port for the user. The user
   merges.

## Open items

- **Derived colours:** optionally, pin `popover`, `hover`, `selected` and the other derived
  colours in the template. The user looked and said it can stay as it is.
- **Update toast click:** not yet clicked for real. It runs the documented `tab.new` with
  `argv` and `task`; the first real Herdr update is its first run.
