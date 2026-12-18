#!/usr/bin/env python3
"""singbox.py — build a sing-box client config from a parsed node dict, and
run a pinned sing-box binary supplied by the calling workflow.

The local inbound is on 127.0.0.1. No HTTP request is routed through it
unless the caller explicitly selects this proxy.
"""
import json, os, subprocess

SB_IN_PORT = 18080


def node_outbound(node):
    """Map a subparse node dict to a sing-box outbound object."""
    proto = node["proto"]
    ob = {"tag": "proxy", "server": node["server"], "server_port": node["port"]}
    if proto == "vless":
        ob["type"] = "vless"
        ob["uuid"] = node["uuid"]
        if node.get("flow"):
            ob["flow"] = node["flow"]
        if node.get("tls"):
            ob["tls"] = node["tls"]
        if node.get("transport"):
            ob["transport"] = node["transport"]
    elif proto == "vmess":
        ob["type"] = "vmess"
        ob["uuid"] = node["uuid"]
        ob["security"] = node.get("security", "auto")
        ob["alter_id"] = node.get("alter_id", 0)
        if node.get("tls"):
            ob["tls"] = node["tls"]
        if node.get("transport"):
            ob["transport"] = node["transport"]
    elif proto == "shadowsocks":
        ob["type"] = "shadowsocks"
        ob["method"] = node["method"]
        ob["password"] = node["password"]
    elif proto == "trojan":
        ob["type"] = "trojan"
        ob["password"] = node["password"]
        ob["tls"] = node.get("tls", {"enabled": True, "server_name": node["server"]})
        if node.get("transport"):
            ob["transport"] = node["transport"]
    elif proto == "hysteria2":
        ob["type"] = "hysteria2"
        ob["password"] = node.get("password", "")
        ob["tls"] = node.get("tls", {"enabled": True, "server_name": node["server"]})
        if node.get("obfs"):
            ob["obfs"] = node["obfs"]
    else:
        raise ValueError(f"unsupported proto {proto}")
    return ob


def build_config(node, in_port=SB_IN_PORT):
    return {
        "log": {"level": "warn"},
        "inbounds": [{"type": "mixed", "tag": "in", "listen": "127.0.0.1",
                      "listen_port": in_port}],
        "outbounds": [node_outbound(node), {"type": "direct", "tag": "direct"}],
        "route": {"final": "proxy"},
    }


def write_config(node, path, in_port=SB_IN_PORT):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(build_config(node, in_port), f, indent=2)
    return path


class SingBox:
    """Run one node in a child sing-box process; stop() guarantees cleanup."""

    def __init__(self, binary, node, in_port=SB_IN_PORT, workdir="/tmp/sb"):
        self.binary, self.node, self.in_port = binary, node, in_port
        self.workdir = workdir
        os.makedirs(workdir, exist_ok=True)
        self.proc = None
        self.cfg = os.path.join(workdir, f"cfg-{in_port}.json")

    def start(self, timeout=8):
        write_config(self.node, self.cfg, self.in_port)
        r = subprocess.run([self.binary, "check", "-c", self.cfg],
                           capture_output=True, timeout=timeout)
        if r.returncode != 0:
            raise RuntimeError("config_check_failed")
        self.proc = subprocess.Popen(
            [self.binary, "run", "-c", self.cfg],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        import time
        time.sleep(1.5)
        if self.proc.poll() is not None:
            raise RuntimeError("sing-box exited immediately")
        return self

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None
        try:
            os.unlink(self.cfg)
        except FileNotFoundError:
            pass


def proxy_url(in_port=SB_IN_PORT):
    return f"http://127.0.0.1:{in_port}"
