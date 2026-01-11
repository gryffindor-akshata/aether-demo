"""Hello API endpoint."""

import logging

from flask import Blueprint, jsonify

logger = logging.getLogger(__name__)

hello_bp = Blueprint("hello", __name__)


@hello_bp.route("/hello", methods=["GET"])
def hello():
    """Hello World endpoint.

    Returns:
        JSON response with hello message and HTTP 200 status.
        On error, returns JSON error response with HTTP 500 status.
    """
    try:
        logger.debug("Hello endpoint called")
        return jsonify({"message": "Hello, World!"}), 200
    except Exception as e:
        logger.exception("Unexpected error in hello endpoint: %s", str(e))
        return jsonify({"error": "Internal server error"}), 500
