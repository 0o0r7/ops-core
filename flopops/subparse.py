#!/usr/bin/env python3
"""subparse.py — parse a proxy subscription body into sing-box-ready node dicts.

Accepted formats (auto-detected):
  1. base64 (urlsafe or standard, padded or not) of a URI-per-line list
  2. plain URI list (vless:// vmess:// ss:// trojan:// hysteria2:// hy2://)
  3. Clash / Clash.Meta YAML with a top-level `proxies:` list

Output: list of dicts {proto, name, server, port, ...protocol fields}.
Failures per-line are skipped; a line is only skipped when truly unparseable.
"""
import base64, json, re, urllib.parse


def _b64d(s):
    s = s.strip().replace("-", "+").replace("_", "/")
    s += "=" * (-len(s) % 4)
    return base64.b64decode(s)


def _hostport(netloc):
    # handle IPv6 [::1]:443 as well
    m = re.match(r"^(?:\[(.+)\]|([^:]+)):(\d+)$", netloc)
    if m:
        return (m.group(1) or m.group(2)), int(m.group(3))
    return netloc, 443


def _bool(v):
    return str(v).lower() in ("1", "true", "yes")


def parse_vless(u):
    q = urllib.parse.urlparse(u)
    qq = {k: v[0] for k, v in urllib.parse.parse_qs(q.query).items()}
    host, port = _hostport(q.netloc.split("@")[-1])
    node = {"proto": "vless", "name": urllib.parse.unquote(q.fragment or ""),
            "server": host, "port": port, "uuid": urllib.parse.unquote(q.username or "")}
    if qq.get("flow"):
        node["flow"] = qq["flow"]
    sec = qq.get("security", "none")
    if sec in ("tls", "reality"):
        tls = {"enabled": True}
        tls["server_name"] = qq.get("sni") or qq.get("host") or host
        if _bool(qq.get("allowInsecure", "0")):
            tls["insecure"] = True
        if sec == "reality":
            tls["reality"] = {"enabled": True, "public_key": qq.get("pbk", ""),
                              "short_id": qq.get("sid", "")}
        fp = qq.get("fp")
        if fp:
            tls["utls"] = {"enabled": True, "fingerprint": fp}
        node["tls"] = tls
    node["transport"] = _transport(qq)
    return node


def _transport(qq):
    t = qq.get("type", "tcp")
    if t == "ws":
        tr = {"type": "ws", "path": urllib.parse.unquote(qq.get("path", "/"))}
        if qq.get("host"):
            tr["headers"] = {"Host": qq["host"]}
        return tr
    if t == "grpc":
        return {"type": "grpc", "service_name": qq.get("serviceName", "")}
    return None


def parse_vmess(u):
    raw = u.split("://", 1)[1].split("#", 1)[0]
    try:
        j = json.loads(_b64d(raw))
    except Exception:
        return None
    host, port = _hostport(f"{j.get('add')}:{j.get('port')}")
    node = {"proto": "vmess", "name": j.get("ps", ""), "server": host, "port": port,
            "uuid": j.get("id", ""), "alter_id": int(j.get("aid", 0) or 0),
            "security": j.get("scy") or "auto"}
    if str(j.get("tls")) in ("tls", "True", "true", "1"):
        sni = j.get("sni") or j.get("host") or host
        tls = {"enabled": True, "server_name": sni}
        if j.get("fp"):
            tls["utls"] = {"enabled": True, "fingerprint": j["fp"]}
        node["tls"] = tls
    node["transport"] = _transport({"type": j.get("net", "tcp"),
                                    "path": j.get("path", "/"), "host": j.get("host", ""),
                                    "serviceName": j.get("path", "")})
    return node


def parse_ss(u):
    body = u.split("://", 1)[1].split("#", 1)
    frag = urllib.parse.unquote(body[1]) if len(body) > 1 else ""
    main = body[0]
    if "@" in main:  # SIP002
        userinfo, hostport = main.rsplit("@", 1)
        try:
            dec = _b64d(userinfo).decode()
        except Exception:
            dec = urllib.parse.unquote(userinfo)
        method, password = dec.split(":", 1)
        host, port = _hostport(hostport)
    else:  # legacy: whole thing base64
        dec = _b64d(main).decode()
        userinfo, hostport = dec.rsplit("@", 1)
        method, password = userinfo.split(":", 1)
        host, port = _hostport(hostport)
    return {"proto": "shadowsocks", "name": frag, "server": host, "port": port,
            "method": method, "password": password}


def parse_trojan(u):
    q = urllib.parse.urlparse(u)
    qq = {k: v[0] for k, v in urllib.parse.parse_qs(q.query).items()}
    host, port = _hostport(q.netloc.split("@")[-1])
    node = {"proto": "trojan", "name": urllib.parse.unquote(q.fragment or ""),
            "server": host, "port": port, "password": urllib.parse.unquote(q.username or "")}
    tls = {"enabled": True, "server_name": qq.get("sni") or host}
    if _bool(qq.get("allowInsecure", qq.get("insecure", "0"))):
        tls["insecure"] = True
    if qq.get("fp"):
        tls["utls"] = {"enabled": True, "fingerprint": qq["fp"]}
    node["tls"] = tls
    node["transport"] = _transport(qq)
    return node


def parse_hy2(u):
    q = urllib.parse.urlparse(u)
    qq = {k: v[0] for k, v in urllib.parse.parse_qs(q.query).items()}
    host, port = _hostport(q.netloc.split("@")[-1])
    node = {"proto": "hysteria2", "name": urllib.parse.unquote(q.fragment or ""),
            "server": host, "port": port, "password": urllib.parse.unquote(q.username or "")}
    tls = {"enabled": True, "server_name": qq.get("sni") or host}
    if _bool(qq.get("insecure", qq.get("allowInsecure", "0"))):
        tls["insecure"] = True
    node["tls"] = tls
    if qq.get("obfs") and qq["obfs"] != "none":
        node["obfs"] = {"type": "salamander", "password": qq.get("obfs-password", "")}
    return node


PARSERS = {"vless": parse_vless, "vmess": parse_vmess, "ss": parse_ss,
           "trojan": parse_trojan, "hysteria2": parse_hy2, "hy2": parse_hy2}


def parse_uri_line(line):
    scheme = line.split("://", 1)[0].lower()
    fn = PARSERS.get(scheme)
    if not fn:
        return None
    try:
        return fn(line)
    except Exception:
        return None


def parse_clash_yaml(text):
    import yaml
    data = yaml.safe_load(text)
    out = []
    for p in (data or {}).get("proxies", []) or []:
        try:
            t = p.get("type")
            if t == "vmess":
                node = {"proto": "vmess", "name": p.get("name", ""), "server": p["server"],
                        "port": int(p["port"]), "uuid": p["uuid"],
                        "alter_id": int(p.get("alterId", 0) or 0), "security": p.get("cipher", "auto")}
                if p.get("tls"):
                    node["tls"] = {"enabled": True, "server_name": p.get("servername") or p["server"]}
                if p.get("network") == "ws":
                    ws = p.get("ws-opts", {}) or {}
                    tr = {"type": "ws", "path": ws.get("path", "/")}
                    hdr = ws.get("headers", {}) or {}
                    if hdr.get("Host"):
                        tr["headers"] = {"Host": hdr["Host"]}
                    node["transport"] = tr
                out.append(node)
            elif t in ("vless",):
                node = {"proto": "vless", "name": p.get("name", ""), "server": p["server"],
                        "port": int(p["port"]), "uuid": p["uuid"]}
                if p.get("flow"):
                    node["flow"] = p["flow"]
                if p.get("tls"):
                    tls = {"enabled": True, "server_name": p.get("servername") or p["server"]}
                    ro = p.get("reality-opts", {}) or {}
                    if ro.get("public-key"):
                        tls["reality"] = {"enabled": True, "public_key": ro["public-key"],
                                          "short_id": ro.get("short-id", "")}
                    if p.get("client-fingerprint"):
                        tls["utls"] = {"enabled": True, "fingerprint": p["client-fingerprint"]}
                    node["tls"] = tls
                if p.get("network") == "ws":
                    node["transport"] = _transport(
                        {"type": "ws", "path": (p.get("ws-opts", {}) or {}).get("path", "/"),
                         "host": ((p.get("ws-opts", {}) or {}).get("headers", {}) or {}).get("Host", "")})
                out.append(node)
            elif t == "ss":
                out.append({"proto": "shadowsocks", "name": p.get("name", ""), "server": p["server"],
                            "port": int(p["port"]), "method": p["cipher"], "password": p["password"]})
            elif t == "trojan":
                node = {"proto": "trojan", "name": p.get("name", ""), "server": p["server"],
                        "port": int(p["port"]), "password": p["password"],
                        "tls": {"enabled": True, "server_name": p.get("sni") or p["server"]}}
                if p.get("skip-cert-verify"):
                    node["tls"]["insecure"] = True
                out.append(node)
            elif t == "hysteria2":
                node = {"proto": "hysteria2", "name": p.get("name", ""), "server": p["server"],
                        "port": int(p["port"]), "password": p.get("password", ""),
                        "tls": {"enabled": True, "server_name": p.get("sni") or p["server"]}}
                if p.get("skip-cert-verify"):
                    node["tls"]["insecure"] = True
                if p.get("obfs") and p["obfs"] != "none":
                    node["obfs"] = {"type": "salamander", "password": p.get("obfs-password", "")}
                out.append(node)
        except Exception:
            continue
    return out


def parse_subscription(text):
    """Return list of node dicts from raw subscription body."""
    text = text.strip()
    if not text:
        return []
    # Clash YAML?
    if text.lstrip().startswith(("proxies:", "port:", "mixed-port:", "allow-lan:")):
        try:
            nodes = parse_clash_yaml(text)
            if nodes:
                return nodes
        except Exception:
            pass
    # base64?
    candidate = text
    if not candidate.startswith(("vless://", "vmess://", "ss://", "trojan://",
                                 "hysteria2://", "hy2://")):
        try:
            candidate = _b64d(text).decode("utf-8", "replace")
        except Exception:
            candidate = text
    nodes = []
    for line in candidate.splitlines():
        line = line.strip()
        if line:
            n = parse_uri_line(line)
            if n:
                nodes.append(n)
    if not nodes:  # last resort: clash yaml hidden inside
        try:
            nodes = parse_clash_yaml(text)
        except Exception:
            nodes = []
    # dedupe by server:port:proto, keep first
    seen, uniq = set(), []
    for n in nodes:
        key = (n["proto"], n["server"], n["port"])
        if key not in seen:
            seen.add(key)
            uniq.append(n)
    return uniq
