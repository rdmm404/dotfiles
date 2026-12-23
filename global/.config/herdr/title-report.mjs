// Presentation only: the built-in Herdr integrations still own agent state.
// The terminal Herdr gets pane metadata over its socket; the Herdr app gets a
// `session_title.<agent>` label on the core terminal, which flat-agents shows.
import net from "node:net"
import { execFile } from "node:child_process"

// Labels don't expire, so a terminal is only labelled again when a value changes.
const labelled = new Map()

export function inHerdr() {
  return process.env.HERDR_ENV === "1" || Boolean(process.env.HC_TERMINAL_ID)
}

export async function reportTitle(agent, title, isCurrent = () => true) {
  const text = String(title ?? "").replace(/[\x00-\x1f\x7f]/g, " ").trim().slice(0, 200)
  const results = await Promise.all([
    reportMetadata(agent, text, isCurrent),
    setTerminalLabel(`session_title.${agent}`, text, isCurrent),
  ])
  return results.every(Boolean)
}

export async function reportSessionId(agent, sessionId, isCurrent = () => true) {
  const text = String(sessionId ?? "").replace(/[\x00-\x1f\x7f]/g, "").trim().slice(0, 200)
  return setTerminalLabel(`session_id.${agent}`, text, isCurrent)
}

function setTerminalLabel(labelName, text, isCurrent) {
  const terminal = process.env.HC_TERMINAL_ID
  if (!terminal) return Promise.resolve(true)
  const key = `${terminal}\u0000${labelName}`
  if (labelled.get(key) === text) return Promise.resolve(true)
  if (!isCurrent()) return Promise.resolve(false)
  return new Promise((resolve) => {
    execFile("hc", ["label", terminal, `${labelName}=${text}`], { timeout: 2000 }, (error) => {
      if (!error) labelled.set(key, text)
      resolve(!error)
    })
  })
}

function reportMetadata(agent, text, isCurrent) {
  const { HERDR_ENV, HERDR_SOCKET_PATH, HERDR_PANE_ID } = process.env
  if (HERDR_ENV !== "1" || !HERDR_SOCKET_PATH || !HERDR_PANE_ID) return Promise.resolve(true)
  const display = agent === "pi" ? "Pi" : "OpenCode"
  return new Promise((resolve) => {
    let finished = false
    const socket = net.createConnection(HERDR_SOCKET_PATH)
    const finish = (ok) => {
      if (finished) return
      finished = true
      clearTimeout(timer)
      socket.destroy()
      resolve(ok)
    }
    const timer = setTimeout(() => finish(false), 500)
    socket.on("connect", () => {
      if (!isCurrent()) return finish(false)
      socket.write(JSON.stringify({
        id: `title:${agent}:${Date.now()}`,
        method: "pane.report_metadata",
        params: {
          pane_id: HERDR_PANE_ID,
          source: `user:herdr-title:${agent}`,
          agent,
          applies_to_source: `herdr:${agent}`,
          ...(text ? { title: text } : { clear_title: true }),
          tokens: { title: text || display, kind: agent === "pi" ? "π" : "oc" },
          ttl_ms: 60000,
        },
      }) + "\n")
    })
    let data = ""
    socket.on("data", (chunk) => {
      data += chunk
      if (!data.includes("\n")) return
      try { finish(!JSON.parse(data.split("\n")[0]).error) } catch { finish(false) }
    })
    socket.on("error", () => finish(false))
    socket.on("end", () => finish(false))
  })
}
