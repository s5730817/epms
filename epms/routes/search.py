import logging

from flask import current_app, jsonify, request
from flask_login import login_required

from epms.routes import main_bp

logger = logging.getLogger(__name__)


@main_bp.route("/api/suggest")
@main_bp.route("/api/parts/suggestions")
@login_required
def part_suggestions():
    query = request.args.get("q", "").lower()
    if len(query) < 2:
        return jsonify([])
    results = current_app.extensions["part_search_cache"].search(query)
    logger.debug("Part suggestion query returned %d results", len(results))
    return jsonify([{"name": name, "part_id": part_id} for part_id, name in results])
