import json
import ssl
import urllib.error
import urllib.request


class FortiGateClient:
    def __init__(self, base_url, api_token, verify_ssl=False, timeout=15):
        self.base_url = base_url.rstrip("/")
        self.api_token = api_token
        self.timeout = timeout
        self._ctx = ssl._create_unverified_context() if not verify_ssl else ssl.create_default_context()

    def build_vpn_payloads(self, spec, psk):
        fgt = spec["fortigate"]
        pa = spec["paloalto"]
        name = spec["tunnel_name"]

        phase1 = {
            "name": name,
            "interface": fgt["wan_interface"],
            "ike-version": str(spec["ike_version"]),
            "peertype": "any",
            "net-device": "disable",
            "proposal": spec["ike_proposal"].lower(),
            "dhgrp": str(spec["dh_group"]),
            "remote-gw": fgt["peer_ip"],
            "psksecret": "<REDACTED_IN_DRY_RUN>" if psk is None else psk,
        }

        src_subnet = fgt["local_prefixes"][0] if fgt.get("local_prefixes") else "0.0.0.0/0"
        dst_subnet = fgt["remote_prefixes"][0] if fgt.get("remote_prefixes") else (
            fgt["remote_prefixes"][0] if fgt.get("remote_prefixes") else "0.0.0.0/0"
        )

        phase2 = {
            "name": "{0}-P2".format(name),
            "phase1name": name,
            "proposal": spec["ipsec_proposal"].lower(),
            "pfs": "enable",
            "dhgrp": str(spec["pfs_group"]),
            "auto-negotiate": "enable",
            "src-subnet": src_subnet,
            "dst-subnet": dst_subnet,
        }

        routes = [
            {
                "dst": prefix,
                "device": name,
                "comment": "Part2 route-based IPsec to PA",
            }
            for prefix in fgt["remote_prefixes"]
        ]

        policy = {
            "name": "{0}-OUT".format(name),
            "srcintf": [{"name": fgt["lan_interface"]}],
            "dstintf": [{"name": name}],
            "srcaddr": [{"name": "all"}],
            "dstaddr": [{"name": "all"}],
            "action": "accept",
            "schedule": "always",
            "service": [{"name": "ALL"}],
            "nat": "disable",
        }

        return {
            "phase1": ("POST", "/api/v2/cmdb/vpn.ipsec/phase1-interface?vdom=root", phase1),
            "phase2": ("POST", "/api/v2/cmdb/vpn.ipsec/phase2-interface?vdom=root", phase2),
            "routes": ("POST", "/api/v2/cmdb/router/static?vdom=root", routes),
            "policy": ("POST", "/api/v2/cmdb/firewall/policy?vdom=root", policy),
        }

    def send_json(self, method, path, payload):
        url = "{0}{1}".format(self.base_url, path)
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if self.api_token:
            req.add_header("Authorization", "Bearer {0}".format(self.api_token))
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self._ctx) as resp:
                return resp.status, resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8", errors="replace")

    def upsert_json(self, create_path, item_path, payload):
        status, body = self.send_json("POST", create_path, payload)
        if status < 400:
            return status, body
        put_payload = dict(payload)
        put_payload.pop("name", None)
        if put_payload.get("psksecret") in (None, "", "<REDACTED_IN_DRY_RUN>"):
            put_payload.pop("psksecret", None)
        return self.send_json("PUT", item_path, put_payload)
