import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


class PaloAltoClient:
    def __init__(self, base_url, api_key, verify_ssl=False, timeout=20):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self._ctx = ssl._create_unverified_context() if not verify_ssl else ssl.create_default_context()

    def build_config_operations(self, spec, psk=None):
        pa = spec["paloalto"]
        name = spec["tunnel_name"]
        tunnel_if = pa["tunnel_interface"]
        psk_val = psk if psk else "CHANGE_ME_PSK"

        ike_gw_xpath = (
            "/config/devices/entry[@name='localhost.localdomain']"
            "/network/ike/gateway/entry[@name='{0}']"
        ).format(name)
        ike_gw_xml = (
            "<protocol><ikev2><ike-crypto-profile>Phase-1</ike-crypto-profile></ikev2></protocol>"
            "<peer-address><ip>{0}</ip></peer-address>"
            "<local-address><interface>ethernet1/1</interface></local-address>"
            "<authentication><pre-shared-key><key>{1}</key></pre-shared-key></authentication>"
        ).format(pa["peer_ip"], psk_val)

        ipsec_xpath = (
            "/config/devices/entry[@name='localhost.localdomain']"
            "/network/tunnel/ipsec/entry[@name='{0}']"
        ).format(name)
        ipsec_xml = (
            "<auto-key><ike-gateway><entry name='{0}'/></ike-gateway>"
            "<ipsec-crypto-profile>Phase-2</ipsec-crypto-profile></auto-key>"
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

    def wait_for_job(self, job_id, poll_interval=3, max_wait=180):
        deadline = time.time() + max_wait
        while time.time() < deadline:
            query = urllib.parse.urlencode({
                "type": "op",
                "cmd": "<show><jobs><id>{0}</id></jobs></show>".format(job_id),
                "key": self.api_key,
            })
            url = "{0}/api/?{1}".format(self.base_url, query)
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=self.timeout, context=self._ctx) as resp:
                body = resp.read().decode("utf-8", errors="replace")
            root = ET.fromstring(body)
            status_el = root.find(".//job/status")
            result_el = root.find(".//job/result")
            status = status_el.text if status_el is not None else ""
            result = result_el.text if result_el is not None else ""
            if status == "FIN":
                return result == "OK", result, body
            time.sleep(poll_interval)
        return False, "TIMEOUT", ""
