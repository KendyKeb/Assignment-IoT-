"""Background camera worker consumes SQLite-backed door triggers.

The MQTT event loop never runs neural inference. AI outcomes return via a
separate queue and are committed/published on GatewayService's main thread.
"""
from __future__ import annotations
import hashlib
import logging
import queue
import threading
import time
from datetime import datetime, timezone
from typing import Any

from Gateway.app.ai.engine import CameraAiEngine, AiOutcome
from Gateway.app.mqtt.contracts import utc_now

log = logging.getLogger(__name__)


def outcome_event(trigger: dict[str, Any], outcome: AiOutcome) -> dict[str, Any]:
    # Stable per-trigger ID protects against duplicate inference on restart.
    digest = hashlib.sha256(trigger['event_id'].encode('utf-8')).hexdigest()[:32]
    status = outcome.identity_status
    return {
        'schema_version': 1,
        'event_id': f'ai-{digest}',
        'device_id': 'gateway-ai',
        'event': 'person_detected' if outcome.person_count > 0 else 'no_person',
        'timestamp': utc_now(),
        'trigger_event_id': trigger['event_id'],
        'person_count': outcome.person_count,
        'identity_status': status,
        'identity': status,  # CoreIOT rule chain expects key 'identity'
        'reason': outcome.reason,
    }


def led_color(status: str) -> str:
    return {'known': 'green', 'unverified': 'red', 'no_person': 'off',
            'recognition_error': 'neutral'}[status]


class AiWorker:
    def __init__(self, db, cfg: dict[str, Any], results: queue.Queue, engine=None):
        self.db = db
        self.cfg = cfg
        self.results = results
        self.engine = engine if engine is not None else CameraAiEngine(cfg)
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None

    def start(self) -> None:
        self.db.reset_running_ai_jobs()
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._run, name='door-ai-worker', daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=5)

    def _run(self) -> None:
        while not self.stop_event.is_set():
            jobs = self.db.pending_ai_jobs(limit=1)
            if not jobs:
                self.stop_event.wait(0.2)
                continue
            job = jobs[0]
            if not self.db.claim_ai_job(job['event_id']):
                continue
            try:
                import json
                trigger = json.loads(job['trigger_json'])
                # Do not infer a CURRENT face status from a stale door trigger.
                created_at = datetime.fromisoformat(job['created_at'].replace('Z', '+00:00'))
                triggered_at = datetime.fromisoformat(
                    (trigger.get('timestamp') or job['created_at']).replace('Z', '+00:00'))
                now = datetime.now(timezone.utc)
                age = max((now - created_at).total_seconds(), (now - triggered_at).total_seconds())
                people = []
                if (triggered_at - now).total_seconds() > 10:
                    outcome = AiOutcome('recognition_error', 0, 'future_door_trigger')
                elif age > float(self.cfg['max_trigger_age_seconds']):
                    outcome = AiOutcome('recognition_error', 0, 'stale_door_trigger')
                else:
                    outcome = self.engine.analyze()
                    if outcome.identity_status != 'recognition_error':
                        people = getattr(self.engine, 'person_results', [])
                if outcome.identity_status not in {'known', 'unverified', 'no_person', 'recognition_error'}:
                    raise ValueError('Unexpected AI outcome')
                result = outcome_event(trigger, outcome)
                self.db.save_local_ai_people(result, people)
            except Exception:
                log.exception('AI event %s failed', job['event_id'])
                result = outcome_event({'event_id': job['event_id']},
                                       AiOutcome('recognition_error', 0, 'worker_exception'))
            while not self.stop_event.is_set():
                try:
                    self.results.put((job['event_id'], result), timeout=0.2)
                    break
                except queue.Full:
                    continue
