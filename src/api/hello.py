"""Hello endpoint module."""

import logging
from flask import Blueprint, jsonify

logger = logging.getLogger(__name__)

hello_bp = Blueprint('hello', __name__)


@hello_bp.route('/hello', methods=['GET'])
def get_hello():
    """
    GET /hello endpoint.

    Returns a JSON response with a greeting message.

    Returns:
        Response: JSON with {"message": "Hello, World!"} and HTTP 200 status.
    """
    try:
        return jsonify({"message": "Hello, World!"}), 200
    except Exception as e:
        logger.error(f"Unexpected error in /hello endpoint: {e}")
        return jsonify({"error": "Internal server error"}), 500
