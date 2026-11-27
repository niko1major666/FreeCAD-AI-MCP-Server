"""Run the FreeCAD MCP bridge in headless mode (freecadcmd).

Usage:
    set FREECAD_MCP_OPEN=D:\\models\\sample.FCStd
    D:\\freecad\\bin\\freecadcmd.exe bridge\\headless_bridge.py
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(line_buffering=True)
except Exception:
    pass

BRIDGE_DIR = Path(__file__).resolve().parent / "FreeCADMCPBridge"
sys.path.insert(0, str(BRIDGE_DIR.parent))


def main() -> None:
    parser = argparse.ArgumentParser(description="FreeCAD MCP headless bridge")
    parser.add_argument("--host", default=os.environ.get("FREECAD_MCP_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("FREECAD_MCP_PORT", "0")))
    parser.add_argument("--open", dest="open_path", default=os.environ.get("FREECAD_MCP_OPEN"))
    parser.add_argument("--state-dir", default=os.environ.get("FREECAD_MCP_STATE_DIR"))
    args, _unknown = parser.parse_known_args()

    if args.state_dir:
        os.environ["FREECAD_MCP_STATE_DIR"] = args.state_dir

    import FreeCAD  # type: ignore

    from FreeCADMCPBridge.bridge_server import BridgeServer
    from FreeCADMCPBridge.headless_dispatcher import HeadlessDispatcher

    if args.open_path:
        path = str(Path(args.open_path).resolve())
        FreeCAD.openDocument(path)
        print(f"OPENED {path}", flush=True)

    dispatcher = HeadlessDispatcher()
    server = BridgeServer(dispatcher, host=args.host, port=args.port)
    server.start()
    print(f"HEADLESS_BRIDGE {server.host}:{server.port}", flush=True)
    print(f"STATE_FILE {server.info()['state_file']}", flush=True)

    try:
        dispatcher.drain_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()


try:
    main()
except BaseException:
    import traceback

    error_log = Path(__file__).with_name("headless_error.log")
    error_log.write_text(traceback.format_exc(), encoding="utf-8")
    print(f"BRIDGE_ERROR_LOG {error_log}", flush=True)
    raise
