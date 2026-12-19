#!/usr/bin/env python3
"""Exercise output setup against a disposable server, never the live controller."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def canvas(number, host, port):
    feature = dict(hostName=host, friendlyName="Test", width=1, height=1, port=port)
    return dict(id=number, width=1, height=1, features=[feature],
                effectsManager=dict(fps=10, running=False))


def test(binary, directory, receiver):
    port = free_port()
    output = receiver.getsockname()[1]
    config = directory / "test.led"
    events = directory / "events"
    hook = directory / "fake hook"
    hook.write_text('#!/bin/sh\necho "$1" >> "$EVENTS"\n')
    hook.chmod(0o700)
    canvases = [canvas(1, "127.0.0.1", output), canvas(2, "127.0.0.2", output)]
    config.write_text(json.dumps(dict(port=port, canvases=canvases)))
    env = dict(os.environ, NDSCPP_OUTPUT_RESET_HOOK=str(hook), EVENTS=str(events))

    def request(method, path, body=None):
        url = f"http://127.0.0.1:{port}/api/{path}?nopersist=1"
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=4) as response:
            assert response.status == 200
            return response.read()

    with subprocess.Popen([binary, "-c", str(config)], cwd=directory, env=env) as server:
        try:
            for _ in range(100):
                assert server.poll() is None
                try:
                    request("GET", "controller")
                    break
                except urllib.error.URLError:
                    time.sleep(0.05)
            else:
                raise RuntimeError("Test server failed to start")
            assert events.read_text().splitlines() == ["all"]
            request("POST", "canvases/start", {"canvasIds": [2]})
            request("POST", "canvases/stop", {"canvasIds": [2]})
            assert events.read_text().splitlines() == ["all"]
            request("POST", "canvases/start", {"canvasIds": [1]})
            # A malformed status must neither wedge Stop() nor cause a setup
            # loop when the channel reconnects to the local output.
            with receiver.accept()[0] as client:
                client.settimeout(3)
                assert client.recv(256)
                client.sendall(b"\x00")
                with receiver.accept()[0] as retry:
                    retry.settimeout(3)
                    assert retry.recv(256)
            assert events.read_text().splitlines() == ["all", str(output)]
            request("POST", "controller/reset")
            assert json.loads(request("GET", "controller"))["controller"]["canvases"] == []
            assert events.read_text().splitlines() == ["all", str(output), "all"]
            request("PUT", "controller", {"canvases": canvases})
            assert events.read_text().splitlines() == ["all", str(output), "all", "all"]
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                raise


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as receiver:
        receiver.bind(("127.0.0.1", 0))
        receiver.listen()
        receiver.settimeout(3)
        test(Path(sys.argv[1] if len(sys.argv) > 1 else "./ndscpp").resolve(), Path(tmp), receiver)
    print("Output reset tests passed")
