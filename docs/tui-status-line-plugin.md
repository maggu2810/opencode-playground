# A Status Line from a Shell Command in OpenCode

OpenCode has no setting that shows a command's output, as Claude Code's `statusLine` does. A
small TUI plugin does the same: it runs a command every few seconds and shows the first line of
its output under the prompt. It needs no `package.json`, no build and no oclitellmac.

Verified against the OpenCode source at `v2.6.0`
([`9399e28e`](https://github.com/anomalyco/opencode/commit/9399e28ed575268f8fedd04d790b7c32c0352b54)),
not yet in a running OpenCode.

## Where to place it

Create a directory with a `tui.tsx` file in it:

| Scope | Path |
|---|---|
| All projects | `~/.config/opencode/plugins/status-line/tui.tsx` |
| One project | `<project>/.opencode/plugins/status-line/tui.tsx` |

- OpenCode loads every entry of a `plugin/` or `plugins/` directory in its config directories
  (`packages/core/src/plugin/source-directory.ts`). Nothing has to be added to `opencode.jsonc`.
- It must be a directory. A single file there is loaded as a server plugin only, and a server
  plugin cannot draw in the TUI. In a directory without `package.json`, OpenCode looks for the
  files `server` and `tui` at its root (`packages/plugin/src/host.ts`, `Host.resolve`); the
  directory name becomes the plugin's ID.
- The TUI compiles `.tsx` with OpenTUI's Solid transform at runtime and provides `solid-js` and
  `@opentui/solid` itself (`packages/tui/src/plugin/runtime-plugin-support.bun.ts`), so the file
  runs as written.
- Restart OpenCode after adding or changing it. `opencode --pure` starts without it.

## The plugin

```tsx
/** @jsxImportSource @opentui/solid */
import type { Plugin } from "@opencode/plugin/tui"
import { spawn } from "node:child_process"
import { createSignal } from "solid-js"

// The command to run; OPENCODE_STATUS_COMMAND overrides it.
const COMMAND = process.env.OPENCODE_STATUS_COMMAND ?? "~/.config/opencode/statusline.sh"
const INTERVAL_MS = 5_000
const TIMEOUT_MS = 3_000
// OpenTUI's <text> does not interpret terminal color codes, so they are removed.
const ANSI = /\x1b\[[0-9;?]*[ -/]*[@-~]/g

/** Run `command` in the platform shell with `input` as JSON on stdin; resolves to its stdout. */
function run(command: string, input: unknown): Promise<string> {
  const [shell, args] =
    process.platform === "win32" ? ["cmd.exe", ["/d", "/s", "/c", command]] : ["sh", ["-c", command]]
  return new Promise((resolve) => {
    const child = spawn(shell, args, { stdio: ["pipe", "pipe", "ignore"], windowsHide: true })
    let output = ""
    const timer = setTimeout(() => child.kill(), TIMEOUT_MS)
    child.stdout.on("data", (chunk) => (output += chunk))
    child.on("error", () => {
      clearTimeout(timer)
      resolve("")
    })
    child.on("close", () => {
      clearTimeout(timer)
      resolve(output)
    })
    child.stdin.on("error", () => {})
    child.stdin.end(JSON.stringify(input))
  })
}

const plugin: Plugin.Definition = {
  id: "status-line",
  async setup(ctx) {
    const [line, setLine] = createSignal("")
    let sessionID: string | undefined
    let running = false
    let stopped = false

    const refresh = async () => {
      if (running || stopped) return
      running = true
      try {
        const model = ctx.ui.model.current()
        const cwd = process.cwd()
        // A subset of Claude Code's status line input, so the same script can serve both.
        const output = await run(COMMAND, {
          session_id: sessionID,
          cwd,
          workspace: { current_dir: cwd, project_dir: cwd },
          model: model && {
            id: `${model.providerID}/${model.modelID}`,
            display_name: model.modelID,
            provider_id: model.providerID,
            variant: model.variant,
          },
        })
        if (!stopped) setLine(output.replace(ANSI, "").split(/\r?\n/)[0]?.trim() ?? "")
      } finally {
        running = false
      }
    }

    void refresh()
    const timer = setInterval(() => void refresh(), INTERVAL_MS)

    ctx.ui.slot({
      append: "prompt.footer.status",
      render: (props) => {
        sessionID = props.sessionID
        return <text fg={ctx.theme.text.muted}>{line()}</text>
      },
    })

    return () => {
      stopped = true
      clearInterval(timer)
    }
  },
}

export default plugin
```

## Behavior

- **Where it shows**: the status row under the prompt (`prompt.footer.status`), next to
  OpenCode's own status. For the sidebar instead, use `append: "sidebar.content"`; that slot has
  room for several lines.
- **Command**: `COMMAND`, or the environment variable `OPENCODE_STATUS_COMMAND` when OpenCode
  starts. It runs in `sh -c` (`cmd.exe /c` on Windows), so `~` and pipes work.
- **Input on stdin**: JSON with `session_id`, `cwd`, `workspace.current_dir`,
  `workspace.project_dir` and `model` (`id` as `<provider>/<model>`, `display_name`,
  `provider_id`, `variant`). Claude Code's `cost`, `transcript_path`, `context_window` and
  `output_style` fields are missing; a script that needs them must get them elsewhere.
- **Output**: the first line of stdout, without color codes. Empty output shows nothing.
- **Refresh**: at startup, then every `INTERVAL_MS`. A run that is still going is not started
  again, and a command that takes longer than `TIMEOUT_MS` is stopped. Model changes show at the
  next run.
- **Cost**: the command runs every five seconds for as long as OpenCode is open. Keep it fast,
  and cache inside the script when it calls a remote service, such as LiteLLM's `/key/info`.
