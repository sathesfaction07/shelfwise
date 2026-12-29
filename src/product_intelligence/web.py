"""The web page: python app.py, then http://localhost:5050"""
import json
import os
import queue
import threading
import time

from flask import Flask, Response, jsonify, request, send_from_directory

from product_intelligence import config
from product_intelligence.finops.budget import BudgetExceededError, daily_budget
from product_intelligence.observability import logging as events
from product_intelligence.pipeline import BadSearchError, Search, run

app = Flask(__name__, static_folder="static")
_one_at_a_time = threading.Lock()
HEARTBEAT_SECONDS = 2
_END = object()


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/settings")
def settings():
    """What the page needs to know to describe itself honestly."""
    from product_intelligence.providers.sample import shelf_names

    sample = config.DATA_SOURCE == "sample"
    return jsonify(
        data=config.DATA_SOURCE, ai=config.AI_MODE,
        model=None if config.AI_MODE == "off" else config.MODEL_ID,
        shelves=shelf_names() if sample else [],
        window_days=config.REVIEW_WINDOW_DAYS, weights=config.SCORE_WEIGHTS,
        marketplaces={"US": config.MARKETPLACES["US"]} if sample else config.MARKETPLACES)


@app.get("/budget")
def budget():
    try:
        day = daily_budget.today()
    except BudgetExceededError as exc:
        return jsonify(error=str(exc)), 503
    return jsonify(**day, limit=config.DAILY_COST_BUDGET_USD)


@app.post("/analyze")
def analyze():
    """Run one search and stream each step as it happens (server-sent events)."""
    try:
        search = Search.read(request.get_json(silent=True))
    except BadSearchError as exc:
        return jsonify(error=str(exc)), 400
    if not _one_at_a_time.acquire(blocking=False):
        return jsonify(error="Another search is still running. Try again when it is done."), 409

    waiting: queue.Queue = queue.Queue()
    stopped = threading.Event()

    def work():
        steps = None
        try:
            steps = run(search, progress=lambda counts: waiting.put(("pages", counts)))
            for step in steps:
                waiting.put(step)
                if stopped.is_set():
                    break
        except Exception as exc:  # noqa: BLE001 - the page must be told, whatever it was
            events.log_error("search_failed", exc)
            waiting.put(("error", {"error": "Something went wrong inside Shelfwise. "
                                            "The server log has the details."}))
            waiting.put(("done", {"complete": False}))
        finally:
            if steps is not None:
                steps.close()
            _one_at_a_time.release()
            waiting.put(_END)

    # Started here, not in the stream: if the visitor leaves before the first byte, the stream
    # never runs, and the lock would stay locked until the server is restarted.
    threading.Thread(target=work, daemon=True).start()

    def stream():
        started = time.monotonic()
        try:
            while True:
                try:
                    step = waiting.get(timeout=HEARTBEAT_SECONDS)
                except queue.Empty:
                    step = ("heartbeat", {"seconds": int(time.monotonic() - started)})
                if step is _END:
                    return
                event, details = step
                yield f"event: {event}\ndata: {json.dumps(details, ensure_ascii=False)}\n\n"
        finally:
            stopped.set()

    return Response(stream(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def serve() -> None:
    events.start()
    # Only this computer can reach it. Set HOST=0.0.0.0 to share it, but there is no sign-in:
    # anyone who can open the page can spend your AI budget.
    host, port = os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", 5050))
    print(f"Shelfwise is at http://localhost:{port}  (data: {config.DATA_SOURCE}, "
          f"AI: {config.AI_MODE}). Ctrl+C stops it.", flush=True)
    app.run(host=host, port=port, threaded=True)
