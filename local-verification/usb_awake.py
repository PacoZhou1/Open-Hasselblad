"""Mac login agent: renew a short, camera-clock lease on one selected X2D II."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
LABEL = "local.x2v.usb-awake"
PLIST = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
HEALTH = Path.home() / "Library/Logs" / (LABEL + ".json")
OWNED = HEALTH.with_suffix(".lease")
DOMAIN = f"gui/{os.getuid()}"
BASE = "/blackbox/x2v-native-20261011"
WATCHDOG_SHA = "975fa65e391a7ed738f3b899478aa1d4ddb35cb7a664df78da79a459a34f4b0d"


def renew(product):
    from factory_session import connect
    with (HERE / "gyro-ibis-20261117/camera-serial.lock").open("a") as lock:
        # Join the same queue as a short diagnostic operation. Skipping two
        # consecutive renewals can expire a healthy session during testing.
        fcntl.flock(lock, fcntl.LOCK_EX)
        with connect() as camera:
            if camera.device.product != product:
                raise ValueError("different body")
            def run(cmd):
                return camera.factory_shell(cmd, capture_ms=3500).strip()
            info = run("for p in system_state temperature_status screen_idle_timeout; do timeout 2 odindb-send -s system -p $p; done")
            if ("E_SystemState_Active(1)" not in info or
                    not any(k in info for k in ("E_TemperatureStatus_Low(1)", "E_TemperatureStatus_Moderate(2)"))):
                return "paused"
            timeout = int(info.rsplit("=", 1)[1].strip())
            if timeout not in (300, 0):
                return "user timeout"
            if run(f"sha256sum {BASE}/keepawake.sh").split()[0] != WATCHDOG_SHA:
                raise ValueError("unknown watchdog")
            def alive():
                return "sh " + BASE + "/keepawake.sh" in run("ps -A -o ARGS | grep '[k]eepawake.sh'; echo END").splitlines()
            running = alive()
            # The camera persists the idle setting across a restart, but
            # the watchdog is a process. Follow the selected body, not a PID.
            ours = OWNED.exists() and OWNED.read_text() == product
            if not running and timeout == 0 and not ours:
                return "user timeout disabled"
            if run(f"cd {BASE} && echo $(( $(date +%s) + 120 )) >keepawake.next && mv keepawake.next keepawake.lease && echo OK") != "OK":
                raise RuntimeError("lease not written")
            if not running:
                if run("getprop sys.usb.config").endswith(",adb"):
                    # Use the existing session launcher, independent of the
                    # short-lived camera-test process when the graph changes.
                    from keepawake import launch_watchdog
                    launch_watchdog(camera)
                else:
                    run(f"toybox nohup setsid sh {BASE}/keepawake.sh </dev/null >{BASE}/keepawake.log 2>&1 & echo $!")
                time.sleep(.2)
                if not alive():
                    raise RuntimeError("no watchdog")
            if timeout:
                OWNED.write_text(product)
                run("timeout 2 odindb-send -s system -p screen_idle_timeout -- 0; echo END")
            return run("timeout 2 odindb-send -s system -p screen_idle_timeout")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("install", "renew", "uninstall", "status"))
    parser.add_argument("product", nargs="?")
    args = parser.parse_args()
    if args.action == "status":
        print(HEALTH.read_text() if HEALTH.exists() else "not started")
    elif args.action == "uninstall":
        subprocess.run(["launchctl", "bootout", DOMAIN + "/" + LABEL], check=PLIST.exists())
        PLIST.unlink(missing_ok=True)
        OWNED.unlink(missing_ok=True)
    elif args.action == "install":
        if not args.product or not args.product.startswith("X2D II 100C-"):
            parser.error("pass the full USB product name of the selected body")
        PLIST.parent.mkdir(parents=True, exist_ok=True)
        HEALTH.parent.mkdir(parents=True, exist_ok=True)
        if PLIST.exists():
            subprocess.run(["launchctl", "bootout", DOMAIN + "/" + LABEL])
        PLIST.write_bytes(plistlib.dumps(dict(Label=LABEL, StartInterval=30, RunAtLoad=True,
            ProgramArguments=[sys.executable, str(Path(__file__).resolve()), "renew", args.product],
            StandardErrorPath=str(HEALTH.with_suffix(".err")))))
        subprocess.run(["launchctl", "bootstrap", DOMAIN, str(PLIST)], check=True)
    else:
        try:
            status = renew(args.product)
        except Exception as e:
            status = type(e).__name__ + ": " + str(e)[:160]
        HEALTH.write_text(json.dumps(dict(time=time.time(), status=status)))
        print(status)


if __name__ == "__main__":
    main()
