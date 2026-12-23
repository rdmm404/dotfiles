import assert from "node:assert/strict"
import { test } from "node:test"
import net from "node:net"
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises"
import { reportTitle, reportSessionId } from "../global/.config/herdr/title-report.mjs"
import opencodePlugin from "../global/.config/opencode/plugins/herdr-title/tui.js"

test("metadata reports presentation without overwriting lifecycle", async () => {
  const dir = await mkdtemp("/tmp/herdr-title-test-")
  const socket = `${dir}/test.sock`
  let request
  const server = net.createServer((client) => client.once("data", (data) => {
    request = JSON.parse(String(data))
    client.end('{"result":{}}\n')
  }))
  await new Promise((resolve) => server.listen(socket, resolve))
  const saved = { ...process.env }
  delete process.env.HC_TERMINAL_ID
  Object.assign(process.env, { HERDR_ENV: "1", HERDR_SOCKET_PATH: socket, HERDR_PANE_ID: "w1:p2" })
  try {
    assert.equal(await reportTitle("pi", "Fix\nparser"), true)
    assert.equal(request.method, "pane.report_metadata")
    assert.deepEqual(request.params.tokens, { title: "Fix parser", kind: "π" })
    assert.equal(request.params.title, "Fix parser")
    assert.equal(request.params.applies_to_source, "herdr:pi")
    assert.equal(request.params.state, undefined)
    assert.equal(await reportTitle("pi", ""), true)
    assert.equal(request.params.clear_title, true)
    assert.equal(request.params.tokens.title, "Pi")
    assert.equal(await reportTitle("pi", "stale", () => false), false)
    assert.equal(await reportTitle("opencode", "OpenCode session"), true)
    assert.equal(request.params.tokens.kind, "oc")
  } finally {
    process.env = saved
    await new Promise((resolve) => server.close(resolve))
    await rm(dir, { recursive: true })
  }
})

test("in the Herdr app, the title becomes a label on the core terminal, sent only on change", async () => {
  const dir = await mkdtemp("/tmp/herdr-title-test-")
  const log = `${dir}/hc-calls`
  await writeFile(`${dir}/hc`, `#!/bin/sh\nprintf '%s\\n' "$*" >> "${log}"\n`, { mode: 0o755 })
  const saved = { ...process.env }
  delete process.env.HERDR_ENV
  Object.assign(process.env, { HC_TERMINAL_ID: "t9", PATH: `${dir}:${process.env.PATH}` })
  const calls = async () => (await readFile(log, "utf8").catch(() => "")).split("\n").filter(Boolean)
  try {
    assert.equal(await reportTitle("opencode", "Fix\nparser"), true)
    assert.equal(await reportTitle("opencode", "Fix parser"), true)
    assert.deepEqual(await calls(), ["label t9 session_title.opencode=Fix parser"])
    assert.equal(await reportTitle("opencode", "stale", () => false), false)
    assert.equal(await reportTitle("opencode", ""), true)
    assert.deepEqual((await calls()).at(-1), "label t9 session_title.opencode=")
    assert.equal(await reportSessionId("opencode", "ses_abc123"), true)
    assert.equal(await reportSessionId("opencode", "ses_abc123"), true)
    assert.deepEqual((await calls()).at(-1), "label t9 session_id.opencode=ses_abc123")
    assert.equal((await calls()).filter((c) => c.includes("session_id.opencode=ses_abc123")).length, 1)
    assert.equal(await reportSessionId("opencode", "ses_stale", () => false), false)
  } finally {
    process.env = saved
    await rm(dir, { recursive: true })
  }
})

const settle = () => new Promise((resolve) => setTimeout(resolve, 50))

test("OpenCode reports only the TUI's selected root session and follows renames", async () => {
  const dir = await mkdtemp("/tmp/herdr-title-test-")
  const socket = `${dir}/test.sock`
  const requests = []
  const server = net.createServer((client) => client.once("data", (data) => {
    requests.push(JSON.parse(String(data)))
    client.end('{"result":{}}\n')
  }))
  await new Promise((resolve) => server.listen(socket, resolve))
  const saved = { ...process.env }
  delete process.env.HC_TERMINAL_ID
  Object.assign(process.env, { HERDR_ENV: "1", HERDR_SOCKET_PATH: socket, HERDR_PANE_ID: "w1:p2" })
  let route = { type: "session", sessionID: "child" }
  const sessions = {
    root: { id: "root", title: "Root title" },
    child: { id: "child", title: "Subagent title" },
    other: { id: "other", title: "Other client's title" },
  }
  const cleanup = opencodePlugin.setup({
    ui: { router: { current: () => route } },
    data: { session: { root: (id) => id === "child" ? "root" : id, get: (id) => sessions[id] } },
  })
  try {
    await settle()
    assert.equal(requests[0].params.title, "Root title")
    sessions.root = { id: "root", title: "Renamed root" }
    await new Promise((resolve) => setTimeout(resolve, 550))
    assert.equal(requests.at(-1).params.title, "Renamed root")
    route = { type: "session", sessionID: "other" }
    await new Promise((resolve) => setTimeout(resolve, 550))
    assert.equal(requests.at(-1).params.title, "Other client's title")
    assert.equal(requests.some((request) => request.params.title === "Subagent title"), false)
  } finally {
    cleanup()
    process.env = saved
    await new Promise((resolve) => server.close(resolve))
    await rm(dir, { recursive: true })
  }
})
