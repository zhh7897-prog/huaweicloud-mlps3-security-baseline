#!/usr/bin/env python3
"""
Huawei Cloud MLPS 2.0 Level-3 Security Baseline Auditor
Checks:
  1. Ingress security group rules exposing high-risk ports to 0.0.0.0/0 or ::/0
  2. RDS instances bound to public Elastic IPs
  3. CTS management trackers enabled with OBS archival buckets
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

HIGH_RISK_PORTS = {22, 3389, 3306, 5432, 6379, 27017, 9200}


def hcloud_json(args: list[str]) -> Any:
    """Invoke Huawei Cloud official hcloud CLI and return parsed JSON."""
    proc = subprocess.run(
        ["hcloud", *args, "--cli-output=json"],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout or "{}")


def check_public_secgroup_rules(region: str) -> list[dict[str, Any]]:
    risks: list[dict[str, Any]] = []
    resp = hcloud_json(["VPC", "ListSecurityGroupRules", f"--cli-region={region}", "--direction=ingress"])
    for rule in resp.get("security_group_rules", []):
        cidr = (rule.get("remote_ip_prefix") or "").strip()
        if cidr not in ("0.0.0.0/0", "::/0"):
            continue
        pmin, pmax = rule.get("port_range_min"), rule.get("port_range_max")
        exposed = (
            sorted(HIGH_RISK_PORTS)
            if (pmin is None or pmax is None)
            else [p for p in sorted(HIGH_RISK_PORTS) if int(pmin) <= p <= int(pmax)]
        )
        if exposed:
            risks.append(
                {
                    "security_group_id": rule.get("security_group_id"),
                    "rule_id": rule.get("id"),
                    "cidr": cidr,
                    "protocol": (rule.get("protocol") or "all").lower(),
                    "exposed_high_risk_ports": exposed,
                }
            )
    return risks


def check_rds_public_access(region: str) -> list[dict[str, Any]]:
    risks: list[dict[str, Any]] = []
    resp = hcloud_json(["RDS", "ListInstances", f"--cli-region={region}"])
    for inst in resp.get("instances", []):
        ips = inst.get("public_ips") or []
        if ips:
            risks.append(
                {
                    "instance_id": inst.get("id"),
                    "name": inst.get("name"),
                    "engine": (inst.get("datastore") or {}).get("type"),
                    "public_ips": ips,
                }
            )
    return risks


def check_cts_trackers(region: str) -> dict[str, Any]:
    resp = hcloud_json(["CTS", "ListTrackers", f"--cli-region={region}"])
    trackers = resp.get("trackers", [])
    enabled_obs = [
        t
        for t in trackers
        if (t.get("status") or "").lower() == "enabled"
        and bool((t.get("obs_info") or {}).get("bucket_name"))
    ]
    return {"total_trackers": len(trackers), "enabled_with_obs": len(enabled_obs)}


def main() -> int:
    parser = argparse.ArgumentParser(description="Huawei Cloud MLPS 2.0 Level-3 Baseline Security Auditor")
    parser.add_argument("--region", default="cn-south-1", help="Huawei Cloud region (default: cn-south-1)")
    parser.add_argument("--output", type=Path, default=None, help="Optional JSON report output file")
    args = parser.parse_args()

    sg_risks = check_public_secgroup_rules(args.region)
    rds_risks = check_rds_public_access(args.region)
    cts_status = check_cts_trackers(args.region)

    report = {
        "region": args.region,
        "summary": {
            "high_risk_sg_rules": len(sg_risks),
            "public_rds_instances": len(rds_risks),
            "cts_enabled_with_obs": cts_status["enabled_with_obs"],
            "passed": (len(sg_risks) == 0 and len(rds_risks) == 0 and cts_status["enabled_with_obs"] > 0),
        },
        "sg_findings": sg_risks,
        "rds_findings": rds_risks,
        "cts_status": cts_status,
    }

    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(text, encoding="utf-8")
        print(f"Report written to {args.output}")
    else:
        print(text)

    return 0 if report["summary"]["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
