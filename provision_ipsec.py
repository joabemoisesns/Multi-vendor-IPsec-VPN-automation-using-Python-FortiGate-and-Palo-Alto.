import argparse
import json
import os
import sys

from clients.fortigate import FortiGateClient
from clients.paloalto import PaloAltoClient


def load_spec(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def main():
    parser = argparse.ArgumentParser(description="Provision route-based IKEv2 IPsec VPN (dry-run default)")
    parser.add_argument("--spec", required=True, help="Path to vpn_spec JSON")
    parser.add_argument("--apply", action="store_true", help="Execute API calls (default is dry-run)")
    parser.add_argument("--confirm", default="", help="Must be 'APPLY-VPN' when using --apply")
    parser.add_argument("--commit-pa", action="store_true", help="Trigger Palo Alto commit after apply")
    args = parser.parse_args()

    spec = load_spec(args.spec)
    fgt_spec = spec["fortigate"]
    pa_spec = spec["paloalto"]

    fgt_token = os.environ.get(fgt_spec["api_token_env"], "")
    pa_key = os.environ.get(pa_spec["api_key_env"], "")
    psk = os.environ.get("IPSEC_PSK", "")

    fgt = FortiGateClient(fgt_spec["host"], fgt_token, verify_ssl=fgt_spec.get("verify_ssl", False))
    pa = PaloAltoClient(pa_spec["host"], pa_key, verify_ssl=pa_spec.get("verify_ssl", False))

    fgt_plan = fgt.build_vpn_payloads(spec, psk if args.apply else None)
    psk = os.environ.get("IPSEC_PSK", "")
    pa_plan = pa.build_config_operations(spec, psk=psk)

    print("=== DRY-RUN PREVIEW (no secrets logged) ===")
    print("FortiGate operations:", list(fgt_plan.keys()))
    print("Palo Alto operations:", list(pa_plan.keys()))

    if not args.apply:
        print("Mode: DRY-RUN. Pass --apply --confirm APPLY-VPN to execute.")
        return 0

    if args.confirm != "APPLY-VPN":
        print("ERROR: Two-step confirmation failed. Pass --confirm APPLY-VPN.", file=sys.stderr)
        return 2

    if not fgt_token or not pa_key or not psk:
        print("ERROR: Missing FGT_API_TOKEN, PA_API_KEY, or IPSEC_PSK in environment.", file=sys.stderr)
        return 2

    for key in ("phase1", "phase2", "policy"):
        method, path, payload = fgt_plan[key]
        if key == "phase1" and method == "POST":
            name = payload.get("name", "")
            base_path, sep, query = path.partition("?")
            item_path = "{0}/{1}{2}{3}".format(base_path, name, sep, query)
            status, body = fgt.upsert_json(path, item_path, payload)
        else:
            status, body = fgt.send_json(method, path, payload)
        print("FGT {0}: HTTP {1}".format(key, status))
        if status >= 400:
            print(body[:400], file=sys.stderr)
            return 1

    method, path, routes_payload = fgt_plan["routes"]
    for route in routes_payload:
        status, body = fgt.send_json(method, path, route)
        print("FGT route {0}: HTTP {1}".format(route["dst"], status))
        if status >= 400:
            print(body[:400], file=sys.stderr)
            return 1

    for key in ("ike_gateway", "ipsec_tunnel"):
        xpath, xml_elem = pa_plan[key]
        status, body = pa.set_config(xpath, xml_elem)
        print("PA {0}: HTTP {1}".format(key, status))
        if status >= 400:
            print(body[:400], file=sys.stderr)
            return 1

    for xpath, xml_elem in pa_plan["static_routes"]:
        status, body = pa.set_config(xpath, xml_elem)
        print("PA route: HTTP {0}".format(status))
        if status >= 400:
            print(body[:400], file=sys.stderr)
            return 1

    if args.commit_pa:
        status, body = pa.commit()
        print("PA commit: HTTP {0}".format(status))
        import xml.etree.ElementTree as ET
        try:
            root = ET.fromstring(body)
            job_el = root.find(".//job")
            job_id = job_el.text if job_el is not None else ""
        except Exception:
            job_id = ""
        if job_id:
            ok, result, _ = pa.wait_for_job(job_id)
            print("PA commit job {0}: result={1} ok={2}".format(job_id, result, ok))

    return 0


if __name__ == "__main__":
    sys.exit(main())
