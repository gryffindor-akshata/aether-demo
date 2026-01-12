"""Health API endpoint."""

import logging

from flask import Blueprint, jsonify

logger = logging.getLogger(__name__)

health_bp = Blueprint("health", __name__)


@health_bp.route("/health", methods=["GET"])
def health():
    """Health check endpoint.

    Returns:
        JSON response with health status and HTTP 200 status.
    """
    logger.debug("Health endpoint called")
    return jsonify({"status": "healthy", "service": "aether-demo"}), 200
