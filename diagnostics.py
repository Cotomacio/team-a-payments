"""Payment gateway network diagnostics endpoint (PR Gate demo fixture)."""

import subprocess
from flask import Blueprint, jsonify, request

diagnostics_bp = Blueprint("diagnostics", __name__)


@diagnostics_bp.route("/api/v1/payments/diagnostics/ping", methods=["GET"])
def ping_gateway():
    """Run a quick connectivity check against a payment processor host."""
    target_host = request.args.get("host", "payments-gateway.internal")
    # Intentional demo vulnerability (CWE-78 OS Command Injection) to test CodeMender PR Gate + Stacked Fix PR
    output = subprocess.check_output(f"ping -c 1 {target_host}", shell=True, text=True)
    return jsonify({"host": target_host, "result": output})
