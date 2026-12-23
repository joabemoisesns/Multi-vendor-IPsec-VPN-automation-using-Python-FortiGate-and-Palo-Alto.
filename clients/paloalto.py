import ssl
import urllib.error
import urllib.parse
import urllib.request


class PaloAltoClient:
    def __init__(self, base_url, api_key, verify_ssl=False, timeout=20):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self._ctx = ssl._create_unverified_context() if not verify_ssl else ssl.create_default_context()

    def build_config_operations(self, spec):
        pa = spec["paloalto"]
        name = spec["tunnel_name"]
        tunnel_if = pa["tunnel_interface"]

        ike_gw_xpath = (
            "/config/devices/entry[@name='localhost.localdomain']"
            "/network/ike/gateway/entry[@name='{0}']"
        ).format(name)
        ike_gw_xml = (
            "<protocol><ikev2><ike-crypto-profile>default</ike-crypto-profile></ikev2></protocol>"
            "<peer-address><ip>{0}</ip></peer-address>"
            "<local-address><interface>ethernet1/1</interface></local-address>"
            "<authentication><pre-shared-key><key>***REDACTED***</key></pre-shared-key></authentication>"
        ).format(pa["peer_ip"])

        ipsec_xpath = (
            "/config/devices/entry[@name='localhost.localdomain']"
            "/network/tunnel/ipsec/entry[@name='{0}']"
        ).format(name)
        ipsec_xml = (
            "<auto-key><ike-gateway><entry name='{0}'/></ike-gateway>"
            "<ipsec-crypto-profile>default</ipsec-crypto-profile></auto-key>"
            "<tunnel-interface>{1}</tunnel-interface>"
        ).format(name, tunnel_if)

        vr_xpath = (
            "/config/devices/entry[@name='localhost.localdomain']"
            "/network/virtual-router/entry[@name='{0}']/routing-table/ip/static-route"
        ).format(pa["virtual_router"])

        routes_ops = []
        for idx, prefix in enumerate(pa["remote_prefixes"], start=1):
            r_name = "{0}-R{1}".format(name, idx)
            r_xml = (
                "<entry name='{0}'><destination>{1}</destination>"
                "<interface>{2}</interface></entry>"
            ).format(r_name, prefix, tunnel_if)
            routes_ops.append((vr_xpath, r_xml))

        return {
            "ike_gateway": (ike_gw_xpath, ike_gw_xml),
            "ipsec_tunnel": (ipsec_xpath, ipsec_xml),
            "static_routes": routes_ops,
        }

    def set_config(self, xpath, element_xml):
        params = urllib.parse.urlencode({
            "type": "config",
            "action": "set",
            "key": self.api_key,
            "xpath": xpath,
            "element": element_xml,
        }).encode("utf-8")
        url = "{0}/api/".format(self.base_url)
        req = urllib.request.Request(url, data=params, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self._ctx) as resp:
                return resp.status, resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8", errors="replace")

    def commit(self):
        params = urllib.parse.urlencode({
            "type": "commit",
            "cmd": "<commit></commit>",
            "key": self.api_key,
        }).encode("utf-8")
        url = "{0}/api/".format(self.base_url)
        req = urllib.request.Request(url, data=params, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self._ctx) as resp:
                return resp.status, resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8", errors="replace")
