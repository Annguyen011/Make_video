from __future__ import annotations

import threading

import pytest

from free_video_studio.application.queue import QueueService, cache_key_for
from free_video_studio.domain.errors import ErrorCode, StudioError
from free_video_studio.domain.models import TaskKind, TaskState
from free_video_studio.infrastructure.db.session import Database


@pytest.fixture()
def queue(db: Database) -> QueueService:
    return QueueService(db)


def test_enqueue_and_claim(queue: QueueService) -> None:
    task = queue.enqueue(TaskKind.VIDEO_GEN, {"prompt": "x"})
    assert task.state == TaskState.QUEUED.value
    claimed = queue.claim_next("w1")
    assert claimed is not None and claimed.id == task.id
    assert claimed.state == TaskState.VALIDATING.value
    assert queue.claim_next("w2") is None


def test_double_click_single_job(queue: QueueService) -> None:
    # Idempotency is enforced by the caller's key; the queue itself never
    # creates two claims for one task.
    task = queue.enqueue(TaskKind.VIDEO_GEN, {"prompt": "same"})
    first = queue.claim_next("w1")
    second = queue.claim_next("w2")
    assert first is not None and first.id == task.id
    assert second is None


def test_concurrent_claim_one_winner(queue: QueueService) -> None:
    for i in range(5):
        queue.enqueue(TaskKind.VIDEO_GEN, {"prompt": f"x{i}"})
    results: list[str | None] = []
    barrier = threading.Barrier(5)

    def worker(idx: int) -> None:
        barrier.wait()
        claimed = queue.claim_next(f"w{idx}")
        results.append(claimed.id if claimed else None)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    ids = [r for r in results if r]
    assert len(ids) == len(set(ids)) == 5


def test_plan_dependency_promotion(queue: QueueService) -> None:
    created = queue.enqueue_plan(
        [
            {"key": "a", "kind": TaskKind.IMAGE_GEN, "request": {}, "deps": ()},
            {"key": "b", "kind": TaskKind.VIDEO_GEN, "request": {}, "deps": ("a",)},
        ]
    )
    assert created["a"].state == TaskState.QUEUED.value
    assert created["b"].state == TaskState.WAITING_DEPENDENCY.value
    claimed = queue.claim_next("w1")
    assert claimed is not None and claimed.id == created["a"].id
    queue.complete(claimed.id)
    assert queue.get(created["b"].id).state == TaskState.QUEUED.value


def test_plan_cycle_rejected(queue: QueueService) -> None:
    with pytest.raises(StudioError) as exc:
        queue.enqueue_plan(
            [
                {"key": "a", "kind": TaskKind.VIDEO_GEN, "request": {}, "deps": ("b",)},
                {"key": "b", "kind": TaskKind.VIDEO_GEN, "request": {}, "deps": ("a",)},
            ]
        )
    assert exc.value.code == ErrorCode.CYCLE_DETECTED


def test_placeholders_resolved(queue: QueueService) -> None:
    created = queue.enqueue_plan(
        [
            {"key": "a", "kind": TaskKind.IMAGE_GEN, "request": {}, "deps": ()},
            {
                "key": "b",
                "kind": TaskKind.VIDEO_GEN,
                "request": {"input_from": {"start_image": "$task:a"}},
                "deps": ("a",),
            },
        ]
    )
    assert created["b"].request_json["input_from"]["start_image"] == created["a"].id


def test_invalid_transition_rejected(queue: QueueService) -> None:
    task = queue.enqueue(TaskKind.VIDEO_GEN, {})
    with pytest.raises(StudioError) as exc:
        queue.transition(task.id, TaskState.SUCCEEDED)
    assert exc.value.code == ErrorCode.STATE_CONFLICT


def test_fail_blocks_descendants(queue: QueueService) -> None:
    created = queue.enqueue_plan(
        [
            {"key": "a", "kind": TaskKind.VIDEO_GEN, "request": {}, "deps": ()},
            {"key": "b", "kind": TaskKind.COMPOSE, "request": {}, "deps": ("a",)},
        ]
    )
    claimed = queue.claim_next("w1")
    queue.fail(claimed.id, ErrorCode.GENERATION_FAILED, "boom")
    assert queue.get(created["a"].id).state == TaskState.FAILED.value
    assert queue.get(created["b"].id).state == TaskState.BLOCKED_DEPENDENCY.value


def test_failure_does_not_stop_independent_tasks(queue: QueueService) -> None:
    created = queue.enqueue_plan(
        [
            {"key": "a", "kind": TaskKind.VIDEO_GEN, "request": {"p": 1}, "deps": ()},
            {"key": "b", "kind": TaskKind.VIDEO_GEN, "request": {"p": 2}, "deps": ()},
        ]
    )
    claimed = queue.claim_next("w1")
    queue.fail(claimed.id, ErrorCode.GENERATION_FAILED, "boom")
    other = created["b"] if claimed.id == created["a"].id else created["a"]
    assert queue.get(other.id).state == TaskState.QUEUED.value


def test_retry_failed(queue: QueueService) -> None:
    task = queue.enqueue(TaskKind.VIDEO_GEN, {})
    queue.claim_next("w1")
    queue.fail(task.id, ErrorCode.GENERATION_FAILED, "boom")
    retried = queue.retry(task.id)
    assert retried.state == TaskState.QUEUED.value


def test_cancel_cascades(queue: QueueService) -> None:
    created = queue.enqueue_plan(
        [
            {"key": "a", "kind": TaskKind.VIDEO_GEN, "request": {}, "deps": ()},
            {"key": "b", "kind": TaskKind.COMPOSE, "request": {}, "deps": ("a",)},
            {"key": "c", "kind": TaskKind.QA, "request": {}, "deps": ("b",)},
        ]
    )
    queue.cancel(created["a"].id)
    assert queue.get(created["a"].id).state == TaskState.CANCELLED.value
    assert queue.get(created["b"].id).state == TaskState.CANCELLED.value
    assert queue.get(created["c"].id).state == TaskState.CANCELLED.value


def test_cancel_active_requests_cancel(queue: QueueService) -> None:
    task = queue.enqueue(TaskKind.VIDEO_GEN, {})
    queue.claim_next("w1")
    result = queue.cancel(task.id)
    assert result.state == TaskState.CANCEL_REQUESTED.value


def test_recovery_never_resubmits(queue: QueueService) -> None:
    task = queue.enqueue(TaskKind.VIDEO_GEN, {})
    queue.claim_next("w1")
    queue.set_external_id(task.id, "ext-1")
    report = queue.recover_on_startup(stale_after_seconds=0)
    assert report["reconciled"] == 1
    assert queue.get(task.id).state == TaskState.RECONCILE_REQUIRED.value


def test_cache_key_changes_with_inputs() -> None:
    a = cache_key_for("VIDEO_GEN", {"p": 1}, input_hashes=["h1"])
    b = cache_key_for("VIDEO_GEN", {"p": 1}, input_hashes=["h2"])
    c = cache_key_for("VIDEO_GEN", {"p": 1}, input_hashes=["h1"])
    assert a != b
    assert a == c


def test_duplicate_enqueue_is_idempotent_while_active(queue: QueueService) -> None:
    a = queue.enqueue(TaskKind.VIDEO_GEN, {"prompt": "x"})
    b = queue.enqueue(TaskKind.VIDEO_GEN, {"prompt": "x"})
    assert a.id == b.id
    c = queue.enqueue(TaskKind.VIDEO_GEN, {"prompt": "y"})
    assert c.id != a.id


def test_same_request_after_completion_creates_new_task(queue: QueueService) -> None:
    a = queue.enqueue(TaskKind.VIDEO_GEN, {"prompt": "x"})
    queue.claim_next("w1")
    queue.complete(a.id)
    b = queue.enqueue(TaskKind.VIDEO_GEN, {"prompt": "x"})
    assert b.id != a.id
