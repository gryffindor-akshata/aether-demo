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
    """
    logger.debug("Hello endpoint called")
    return jsonify({"message": "Hello, World!"}), 200
