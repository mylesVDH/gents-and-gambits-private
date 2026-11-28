"""Playing over the internet: open the game's port on the host's router with UPnP, and find the public address.

Joining is a direct TCP connection to the host. From another house that connection has to get through the host's
router, which drops it unless the port is forwarded to the host's PC (the join then times out). While a co-op lobby
is hosted, PortOpener asks the router (UPnP IGD, the same thing consoles do) to forward TCP <port> to this PC and
reads the router's internet address, which the lobby shows for friends. The mapping is removed when hosting stops.

Everything here talks only to the router on the local network. If the router has UPnP off, or the internet
connection has no public IPv4 of its own (CGNAT / DS-Lite), the lobby says so and suggests forwarding the port by
hand or a VPN (Radmin VPN, Tailscale, ZeroTier).
"""
import atexit
import re
import socket
import threading
import urllib.error
import urllib.request
from urllib.parse import urljoin

SSDP = ("239.255.255.250", 1900)
SERVICES = ("urn:schemas-upnp-org:service:WANIPConnection:2", "urn:schemas-upnp-org:service:WANIPConnection:1",
            "urn:schemas-upnp-org:service:WANPPPConnection:1")
PRIVATE = re.compile(r"^(10\.|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.|172\.(1[6-9]|2\d|3[01])\.|192\.168\.|169\.254\.)")


def _lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.254.254.254", 1))  # no packet is sent; picks the interface of the default route
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return None


def discover(timeout=2.5):
    """(control URL, service type) of the router's port-mapping service, or None."""
    lan = _lan_ip()
    locs = []
    for st in ("urn:schemas-upnp-org:device:InternetGatewayDevice:1", "ssdp:all"):
        msg = (f"M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 2\r\n"
               f"ST: {st}\r\n\r\n").encode()
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        try:
            if lan:
                s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(lan))
            s.settimeout(timeout)
            s.sendto(msg, SSDP)
            while True:
                data, _addr = s.recvfrom(4096)
                m = re.search(rb"(?im)^location:\s*(\S+)", data)
                if m and (st != "ssdp:all" or b"InternetGatewayDevice" in data):
                    loc = m.group(1).decode()
                    if loc not in locs:
                        locs.append(loc)
        except (socket.timeout, OSError):
            pass
        finally:
            s.close()
        if locs:
            break
    for loc in locs:
        try:
            xml = urllib.request.urlopen(loc, timeout=4).read().decode("utf-8", "replace")
        except Exception:
            continue
        for svc in SERVICES:
            m = re.search(r"<serviceType>" + re.escape(svc) + r"</serviceType>.*?<controlURL>([^<]*)</controlURL>",
                          xml, re.S)
            if m:
                return urljoin(loc, m.group(1)), svc
    return None


def _soap(ctl, svc, action, args=()):
    from xml.sax.saxutils import escape
    body = "".join(f"<{k}>{escape(str(v))}</{k}>" for k, v in args)  # "Gents & Gambits" must be &amp;
    env = (f'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
           f's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
           f'<u:{action} xmlns:u="{svc}">{body}</u:{action}></s:Body></s:Envelope>')
    req = urllib.request.Request(ctl, data=env.encode(), headers={
        "Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": f'"{svc}#{action}"'})
    try:
        return urllib.request.urlopen(req, timeout=5).read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:  # a UPnP error comes back as HTTP 500 with an errorCode
        text = e.read().decode("utf-8", "replace")
        code = re.search(r"<errorCode>(\d+)", text)
        desc = re.search(r"<errorDescription>([^<]*)", text)
        raise RuntimeError(f"{code.group(1) if code else e.code} {desc.group(1) if desc else ''}".strip())


class PortOpener:
    """Opens TCP <port> on the router while hosting (in the background) and finds the public address.
    state: working | open | noupnp | refused | shared (no public IPv4) | closed"""

    def __init__(self, port, label="Gents and Gambits"):
        self.port = port
        self.label = label
        self.state = "working"
        self.public_ip = None
        self.error = ""
        self._ctl = None
        self._mapped = False
        threading.Thread(target=self._open, daemon=True).start()
        atexit.register(self.close)

    def _open(self):
        try:
            found = discover()
            if not found:
                self.state = "noupnp"
                return
            self._ctl = found
            ctl, svc = found
            ip = re.search(r"<NewExternalIPAddress>([^<]*)", _soap(ctl, svc, "GetExternalIPAddress"))
            ip = ip.group(1).strip() if ip else ""
            if not ip or ip == "0.0.0.0" or PRIVATE.match(ip):
                self.state = "shared"  # the router itself is behind the provider's NAT: forwarding can't help
                return
            self.public_ip = ip
            lan = _lan_ip()
            last = None
            for lease in (0, 86400):  # some routers only take permanent leases, others only timed ones
                try:
                    _soap(ctl, svc, "AddPortMapping", [
                        ("NewRemoteHost", ""), ("NewExternalPort", self.port), ("NewProtocol", "TCP"),
                        ("NewInternalPort", self.port), ("NewInternalClient", lan), ("NewEnabled", 1),
                        ("NewPortMappingDescription", self.label), ("NewLeaseDuration", lease)])
                    self._mapped = True
                    break
                except RuntimeError as e:
                    last = e
            if self._mapped and self.state != "closed":
                self.state = "open"
            elif not self._mapped:
                self.state, self.error = "refused", str(last)
        except Exception as e:  # never let this break hosting
            if self.state == "working":
                self.state, self.error = "noupnp", type(e).__name__

    def close(self):
        """Remove the mapping again (hosting stopped / the game closed)."""
        if self.state == "closed":
            return
        self.state = "closed"
        if self._mapped and self._ctl:
            ctl, svc = self._ctl
            try:
                _soap(ctl, svc, "DeletePortMapping", [("NewRemoteHost", ""), ("NewExternalPort", self.port),
                                                      ("NewProtocol", "TCP")])
            except Exception:
                pass
            self._mapped = False

    def status(self):
        """One line for the lobby."""
        s = self.state
        if s == "working":
            return "Opening the port on your router for friends over the internet..."
        if s == "open":
            return f"Port {self.port} is open on your router: friends in other houses join with the address above."
        if s == "noupnp":
            return (f"Your router didn't answer (UPnP is off). For friends in other houses: forward TCP port "
                    f"{self.port} to this PC in your router, or all use a VPN like Radmin VPN or Tailscale.")
        if s == "refused":
            return (f"Your router refused to open port {self.port} ({self.error}). Forward TCP port {self.port} to "
                    f"this PC in your router, or all use a VPN like Radmin VPN or Tailscale.")
        if s == "shared":
            return ("Your internet connection has no public IPv4 address of its own, so friends in other houses "
                    "can't reach you directly. All use a VPN like Radmin VPN or Tailscale.")
        return ""
