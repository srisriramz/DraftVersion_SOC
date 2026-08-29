#!/usr/bin/env python3
import asyncio, base64, json, os, sys
import urllib.request
import websockets

CDP = "http://127.0.0.1:9222"
URL = "http://127.0.0.1:3100"
HERE = os.path.dirname(os.path.abspath(__file__))

async def main():
    with urllib.request.urlopen(CDP + "/json/list") as r:
        targets = json.load(r)
    page = next(t for t in targets if t["type"] == "page")
    ws = await websockets.connect(page["webSocketDebuggerUrl"], max_size=None)
    _id = [0]

    async def cmd(method, **params):
        _id[0] += 1
        await ws.send(json.dumps({"id": _id[0], "method": method, "params": params}))
        while True:
            msg = json.loads(await ws.recv())
            if msg.get("id") == _id[0]:
                return msg

    async def js(expr):
        r = await cmd("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        return r.get("result", {}).get("result", {}).get("value")

    async def wait(sec=3):
        await asyncio.sleep(sec)

    await cmd("Page.enable")
    await cmd("Runtime.enable")
    await cmd("Page.navigate", url=URL + "/login")
    await wait(6)
    await js("Array.from(document.querySelectorAll('button')).find(b=>b.innerText.includes('Continue as Sandhya'))?.click()")
    await wait(5)
    await cmd("Page.navigate", url=URL + "/siem-dashboard")
    await wait(16)

    print("=== feed state ===")
    print("feedSources:", await js("window.__feedSources"))
    # Try to read the hook's internal seq via React devtools probe
    print("events len:", await js("""(() => {
      // find the log window and count rows
      const log = document.querySelector('[role="log"]');
      return log ? log.querySelectorAll('.group').length : 0;
    })()"""))

    print("=== console errors ===")
    errs = await js("window.__errs || []")
    print(errs)

    # Take a screenshot
    await js("window.scrollTo(0,380)")
    await wait(2)
    shot = await cmd("Page.captureScreenshot", format="png")
    data = base64.b64decode(shot["result"]["data"])
    out = os.path.join(HERE, "shot-debug.png")
    with open(out, "wb") as f:
        f.write(data)
    print("screenshot:", out, len(data), "bytes")

    # Also dump the React fiber to find the hook state
    print("=== react tree probe ===")
    tree = await js("""(() => {
      // Walk to find the dashboard root fiber
      const el = document.querySelector('[role="log"]');
      if (!el) return "no log";
      let node = el;
      while (node && !node._reactInternals) node = node.parentElement;
      if (!node) return "no fiber";
      const fiber = node._reactInternals;
      return typeof fiber ? "has fiber" : "no fiber";
    })()""")
    print(tree)

    await ws.close()

asyncio.run(main())
