// Prefix bar: after the prefix key (keys.json: "ctrl-space": "mod.open:prefix")
// this bar lists the keys in BINDINGS below and runs the one pressed.
// Any other key, or Esc, closes it. Saving this file updates the bar at once.

import { View, div } from "gpui-kit";
import { h_flex } from "gpui-base";
import { commands, props, run, openOverlay, closeOverlay, theme, settings, shared, setShared, layout, window, panes, terminals, focused, spaces, hc, notify } from "herdr";

const PREFIX = "ctrl-space";
let bound = false;

// Keys available after the prefix: key -> app command, spelled as in
// keys.json ("name" or "name:value"). Kept here rather than in a separate
// module: the app refuses to import a symlinked file, and this one is
// symlinked from the dotfiles repo.
const BINDINGS = {
  "c": "tab.new",
  "r": "tab.rename",
  "k": "k9s",
  "n": "tab.next",
  "p": "tab.prev",
  "1": "tab.select:1",
  "2": "tab.select:2",
  "3": "tab.select:3",
  "4": "tab.select:4",
  "5": "tab.select:5",
  "6": "tab.select:6",
  "7": "tab.select:7",
  "8": "tab.select:8",
  "9": "tab.select:9",
  "h": "pane.split:down",
  "v": "pane.split:right",
  "x": "pane.close",
  "z": "pane.zoom",
  "shift-c": "space.new",
  "shift-r": "space.rename",
  "shift-k": "space.close",
  "shift-n": "space.next",
  "shift-p": "space.prev",
  "shift-s": "app.settings",
  "?": "app.help",
  "d": "window.close",
  "b": "layout.toggle:sidebar",
  "shift-h": "mod.open:flat-handoff",
  "space": "mod.open:flat-launch",
};
const MODIFIER_KEYS = new Set(["shift", "control", "ctrl", "alt", "super", "cmd", "meta", "fn", "win", "platform", "function"]);

// Rows to show: runs of digit keys with the same command fold into one ("1-9").
function rows() {
  const out = [];
  for (const [key, action] of Object.entries(BINDINGS)) {
    const [name, arg] = action.split(":");
    const text = name.replace(/[._]/g, " ");
    const last = out[out.length - 1];
    const digit = /^\d$/.test(key) && arg === key;
    if (digit && last && last.digits && last.name === name) last.key = `${last.first}-${key}`;
    else if (digit) out.push({ key, first: key, digits: true, name, text });
    else out.push({ key, text: arg ? `${text} ${arg}` : text });
  }
  return out;
}

// The flat layout has its own copies of Herdr's screens and dialogs
// (mods/flat-*); there these bindings open those instead.
const FLAT = {
  "app.settings": ["mod.open", { name: "flat-settings" }],
  "app.help": ["mod.open", { name: "flat-help" }],
  "tab.rename": ["flat-tabs.rename-tab"],
  "space.rename": ["flat-tabs.rename-space"],
  "space.close": ["flat-tabs.close-space"],
};

function findNode(node, id) {
  if (node?.id === id) return node;
  for (const child of node?.children ?? []) {
    const found = findNode(child, id);
    if (found) return found;
  }
  return null;
}

function toggleFlatSidebar() {
  const sidebar = findNode(layout(), "sidebar");
  if (sidebar?.hidden) run("layout.toggle", { id: "sidebar" });
  const width = sidebar?.size?.px;
  const narrow = (width ?? Infinity) < 160;
  if (!narrow) setShared("sidebar.width", width);
  setShared("sidebar.collapsed", !narrow);
  return run("layout.resize", {
    id: "sidebar",
    px: narrow ? (shared("sidebar.width") ?? 268) : 44,
  });
}

function terminalMachine(addr) {
  const slash = addr?.indexOf("/") ?? -1;
  return slash >= 0 ? addr.slice(0, slash) : null;
}

function isK9sTerm(t) {
  if (!t || t.state !== "live") return false;
  if (t.name === "k9s") return true;
  if (t.program?.key === "k9s" || t.program?.name?.toLowerCase() === "k9s") return true;
  const bin = t.argv?.[0]?.split("/").pop();
  return bin === "k9s";
}

function isK9sPane(p, termByAddr) {
  if (p.name === "k9s") return true;
  if (p.program?.key === "k9s" || p.program?.name?.toLowerCase() === "k9s") return true;
  return p.terminal ? isK9sTerm(termByAddr.get(p.terminal)) : false;
}

function openK9sPeek(addr) {
  const id = openOverlay({
    kind: "dialog",
    width: 0.88,
    height: 0.88,
    layout: {
      id: "k9s-peek",
      type: "column",
      children: [
        { id: "k9s-peek-bar", type: "block", size: { px: 32 }, content: { mod: "peek", props: { terminal: addr } } },
        { id: "k9s-peek-term", type: "block", content: { terminal: addr } },
      ],
    },
  });
  setShared("k9s.peek", id);
  return id;
}

function toggleK9s(cx, overlay, openedFrom) {
  const cur = openedFrom ?? focused();
  const curMachine = spaces().find((s) => s.active)?.machine ?? null;
  const liveTerms = terminals().filter((t) => t.state === "live");
  const termByAddr = new Map(liveTerms.map((t) => [t.address, t]));
  const allPanes = panes();
  const k9sPanes = allPanes.filter(
    (p) => p.terminal && terminalMachine(p.terminal) === curMachine && isK9sPane(p, termByAddr),
  );

  // 1. Already a real pane in the current tab: park it if focused, else focus it.
  const inTab = k9sPanes.find((p) => p.tab === cur?.tab);
  if (inTab) {
    closeOverlay(overlay);
    return inTab.focused || cur?.pane === inTab.pane
      ? run("terminal.park", { terminal: inTab.terminal })
      : run("pane.focus", { pane: inTab.pane });
  }

  // 2. Open as a real pane in another tab/space on this machine: jump to it.
  if (k9sPanes[0]) {
    closeOverlay(overlay);
    return run("pane.focus", { pane: k9sPanes[0].pane });
  }

  // 3. Running parked in the background: toggle its floating peek.
  const paneTerms = new Set(allPanes.map((p) => p.terminal).filter(Boolean));
  const parked = liveTerms.find(
    (t) => !paneTerms.has(t.address) && terminalMachine(t.address) === curMachine && isK9sTerm(t),
  );
  if (parked) {
    closeOverlay(overlay);
    const peekId = shared("k9s.peek");
    if (cur?.terminal === parked.address && !cur?.pane) {
      setShared("k9s.peek", null);
      return peekId ? closeOverlay(String(peekId)) : run("overlay.close", {});
    }
    return openK9sPeek(parked.address);
  }

  // 4. Not running yet: start parked via login shell (so XDG_CONFIG_HOME / PATH /
  // KUBECONFIG load), then open floating peek.
  const args = ["run", "--bg", "--json", "--no-parent", "--rm", "--name", "k9s"];
  if (curMachine) args.push("--on", curMachine);
  args.push("--", "sh", "-c", 'exec "${SHELL:-/bin/sh}" -lic "exec k9s"');
  hc(args).then(
    (res) => {
      if (res.code !== 0) {
        closeOverlay(overlay);
        notify({ title: "k9s failed to start", body: (res.stderr || res.stdout || "").trim(), level: "error" });
        return;
      }
      let addr = null;
      try { addr = JSON.parse(res.stdout)?.address ?? null; } catch {}
      if (!addr) {
        closeOverlay(overlay);
        return;
      }
      const openPeek = (tries) => {
        if (terminals().some((t) => t.address === addr) || tries >= 25) {
          closeOverlay(overlay);
          openK9sPeek(addr);
          return;
        }
        cx.timer.after(40, () => openPeek(tries + 1));
      };
      openPeek(0);
    },
    (err) => {
      closeOverlay(overlay);
      notify({ title: "k9s failed to start", body: String(err?.message ?? err), level: "error" });
    },
  );
}

function invoke(action, cx, overlay, openedFrom) {
  if (action === "k9s") return toggleK9s(cx, overlay, openedFrom);
  if (action === "mod.open:flat-handoff" && openedFrom) setShared("flat-handoff.from", openedFrom);
  closeOverlay(overlay);
  if (shared("layout") === "flat" && action === "layout.toggle:sidebar") return toggleFlatSidebar();
  if (shared("layout") === "flat" && FLAT[action]) return run(...FLAT[action]);
  const at = action.indexOf(":");
  if (at < 0) return run(action, {});
  const name = action.slice(0, at);
  const value = action.slice(at + 1);
  const first = commands().find((c) => c.name === name)?.args[0]?.name;
  if (!first) return run(name, {});
  return run(name, { [first]: first === "index" ? Number(value) : value });
}

export default class Prefix extends View {
  init(_props, cx) {
    this.openedFrom = focused();
    if (!bound) {
      bound = true;
      cx.bind_keys([{ keystroke: PREFIX, action: "prefix_launch", context: "Prefix" }]);
    }
    this.handle = cx.focus_handle();
    this.handle.focus();
    cx.timer.after(40, () => this.handle.focus());
    cx.timer.after(200, () => this.handle.focus());
  }

  press(e, cx) {
    if (this.busy || MODIFIER_KEYS.has(e.key)) return;
    cx.stop_propagation();
    const tried = [e.keystroke, e.key_char, e.key, e.modifiers?.shift ? `shift-${e.key}` : null];
    const key = tried.find((k) => k && Object.hasOwn(BINDINGS, k));
    const overlay = props().overlay;
    if (!key) {
      closeOverlay(overlay);
      return;
    }
    this.busy = true;
    invoke(BINDINGS[key], cx, overlay, this.openedFrom);
  }

  render(cx) {
    const t = theme();
    // mod.json opens this as a full-width popup at a y far past the window:
    // the app clamps it to the bottom edge, over the status bar. Its height
    // follows the wrapped rows, so it fits any window width.
    return h_flex()
      .id("prefix")
      .key_context("Prefix")
      .track_focus(this.handle)
      .on_action("prefix_launch", (_e, cx) => {
        invoke(BINDINGS["space"], cx, props().overlay, this.openedFrom);
      })
      .on_key_down((e, cx) => this.press(e, cx))
      .w_full()
      .items_start()
      .gap(15)
      .px(15)
      .py(8)
      .bg(t.chrome)
      .border_t(1)
      .border_color(t.accent)
      .font_family(settings().font_family ?? "JetBrains Mono")
      .text_size(13)
      .child(div().flex_none().px(5).rounded(2).bg(t.accent).text_color(t.accent_foreground).font_semibold().child(PREFIX))
      .child(
        h_flex()
          .flex_1()
          .min_w(0)
          .flex_wrap()
          .gap_x(20)
          .gap_y(4)
          .children(
            rows().map((r) =>
              h_flex()
                .flex_none()
                .gap(8)
                .child(div().text_color(t.accent).child(r.key))
                .child(div().text_color(t.foreground).child(r.text)),
            ),
          ),
      );
  }
}
