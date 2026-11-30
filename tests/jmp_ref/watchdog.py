"""Launch a JSL script in JMP, auto-dismiss modal alerts, exit on a done-file.

Single-threaded (UIA needs the message-pump thread). While JMP runs it polls the
desktop every 0.5s: dumps+dismisses any 'JMP Alert' dialog, and exits early once
the done-file appears (so a script that finished but left JMP idle doesn't hang).

Run:  python watchdog.py <script.jsl> [timeout=90] [done_file]
"""
import sys, os, time, subprocess

import uiautomation as ua
ua.SetGlobalSearchTimeout(1)

HERE = os.path.dirname(os.path.abspath(__file__))
JMP = r"C:/Program Files/SAS/JMPPRO/16/jmp.exe"
LOG = os.path.join(HERE, "alerts.log")
seen = set()


def log(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(msg + "\n")
    print(msg, flush=True)


def collect_text(win):
    texts = []

    def walk(c, depth=0):
        if depth > 14:
            return
        try:
            if c.Name and c.ControlTypeName in ("TextControl", "EditControl"):
                texts.append(c.Name)
        except Exception:
            return
        for ch in c.GetChildren():
            walk(ch, depth + 1)

    walk(win)
    return texts


def click_button(win):
    box = []

    def walk(c, depth=0):
        if depth > 14 or box:
            return
        try:
            if c.ControlTypeName == "ButtonControl":
                box.append(c)
                return
        except Exception:
            pass
        for ch in c.GetChildren():
            walk(ch, depth + 1)

    walk(win)
    if box:
        b = box[0]
        try:
            b.Click(simulateMove=False)
            log(f"  dismissed via button {(b.Name or '').strip()!r}")
            return True
        except Exception as e:
            log(f"  button click failed: {e}")
    try:
        win.SetFocus(); win.SendKeys("{ENTER}", waitTime=0.05)
        log("  dismissed via ENTER")
        return True
    except Exception as e:
        log(f"  dismiss failed: {e}")
        return False


def sweep():
    try:
        wins = ua.GetRootControl().GetChildren()
    except Exception as e:
        log(f"[poll error] {e}")
        return
    for w in wins:
        try:
            n = w.Name or ""
        except Exception:
            continue
        if "JMP Alert" in n or n.strip() in ("Alert", "Warning", "JMP Error"):
            rid = w.RuntimeId
            if rid in seen:
                continue
            seen.add(rid)
            log("[ALERT] " + " | ".join(t for t in collect_text(w) if t)[:1500])
            click_button(w)


def main():
    if len(sys.argv) < 2:
        print("usage: watchdog.py <script.jsl> [timeout] [done_file]")
        sys.exit(2)
    script = os.path.abspath(sys.argv[1])
    timeout = float(sys.argv[2]) if len(sys.argv) > 2 else 90.0
    done = os.path.abspath(sys.argv[3]) if len(sys.argv) > 3 else None
    if os.path.exists(LOG):
        os.remove(LOG)
    if done and os.path.exists(done):
        os.remove(done)
    subprocess.run(["taskkill", "/F", "/IM", "jmp.exe"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    log(f"[start] {os.path.basename(script)}")
    p = subprocess.Popen([JMP, script])
    t0 = time.time()
    while time.time() - t0 < timeout:
        sweep()
        if done and os.path.exists(done):
            log(f"[done-file] found after {time.time() - t0:.1f}s -> killing jmp")
            break
        if p.poll() is not None:
            break
        time.sleep(0.5)
    else:
        log("[timeout]")
    subprocess.run(["taskkill", "/F", "/IM", "jmp.exe"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
