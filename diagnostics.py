"""Payment gateway network diagnostics endpoint (PR Gate demo fixture)."""

import ipaddress
import re
import subprocess
from flask import Blueprint, jsonify, request

diagnostics_bp = Blueprint("diagnostics", __name__)

_HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}\Z)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)*"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\Z"
)


def _is_valid_host(host: str) -> bool:
    if not host or any(ch.isspace() for ch in host):
        return False
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return bool(_HOSTNAME_RE.match(host))


@diagnostics_bp.route("/api/v1/payments/diagnostics/ping", methods=["GET"])
def ping_gateway():
    """Run a quick connectivity check against a payment processor host."""
    target_host = request.args.get("host", "payments-gateway.internal")
    if not _is_valid_host(target_host):
        return jsonify({"error": "Invalid host parameter"}), 400
    output = subprocess.check_output(["ping", "-c", "1", target_host], text=True)
    return jsonify({"host": target_host, "result": output})
