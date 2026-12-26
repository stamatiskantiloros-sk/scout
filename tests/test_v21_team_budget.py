"""One durable allowance for planned workers, follow-ups and retries on a team task."""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from scout import cli, team
from scout.agent import Scout
from scout.subtasks import Part
from scout.task import TaskRecord
from test_phase1 import call
from test_v21_team_board import ScriptedTeamLLM, _run_parent, offline_client
from timing import TEST_BROWSER_TIMEOUT


def parent():
    rec = TaskRecord.create("Compare sources", tor=False)
    rec.state["team_mode"] = True
    rec.save()
    return rec


def questions(n):
    return [f"Study topic {i}" for i in range(n)]


def split(scout, items):
    return scout.call(None, "research_subtasks", {"subtasks": items})


@pytest.mark.parametrize("coordinated,expected", [(True, 6), (False, 17)])
def test_repeated_splits_in_one_turn_and_forced_call(coordinated, expected):
    rec = parent() if coordinated else TaskRecord.create("Compare sources", tor=False)
    requests = [call("research_subtasks", subtasks=[f"Study group {k} topic {i}" for i in range(n)])
                for k, n in enumerate((4, 2, 2, 3, 6))]
    llm = ScriptedTeamLLM({"Compare": [requests, [call("finish", report="[done] compared")]], "Study": []})
    result = _run_parent(rec, llm)
    assert result.status == "done"
    assert len(TaskRecord.list_ids()) == expected + 1
    assert [s.ok for s in result.steps[:5]] == [True, True] + [not coordinated] * 3
    assert ("research_subtasks" in llm.tools_seen["Compare"][1]) is not coordinated
    assert "finish" in llm.tools_seen["Compare"][1]
    if coordinated:
        assert result.state["team_board"]["fanout"] == 2
        assert "0 of 6 worker attempts" in str(llm.messages_seen["Compare"][1])
        assert "Work directly" in result.steps[2].summary
    else:
        assert "team_board" not in result.state


def test_concurrent_parent_calls_share_reservations():
    rec = parent()
    scout = Scout(rec, llm=ScriptedTeamLLM({"Study": []}), client_factory=offline_client)
    ready = threading.Barrier(2, timeout=TEST_BROWSER_TIMEOUT)

    def request(group):
        ready.wait()
        return split(scout, [f"{q} group {group}" for q in questions(4)])

    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(request, ["alpha", "beta"]))
    assert sorted(len(r["parts"]) for r in replies) == [2, 4]
    assert len(TaskRecord.list_ids()) == 7
    assert team.attempts_remaining(TaskRecord.load(rec.id).state) == 0


def test_campaign_reload_clips_valid_work_in_order_and_reports_omissions(capsys):
    rec = parent()
    llm = ScriptedTeamLLM({"Compare": [[call("research_subtasks", subtasks=questions(4))],
                                       [call("session_notes", notes="Continue comparing")]], "Study": []})
    assert _run_parent(rec, llm, session_minutes=15, max_steps=1).pause_reason == "session-end"
    resumed = TaskRecord.load(rec.id)
    assert cli.main(["team", rec.id, "--json"]) == 0
    capacity = json.loads(capsys.readouterr().out)["board"]["capacity"]
    assert capacity["attempts_remaining"] == capacity["recruits_remaining"] == 2
    assert capacity["attempts_used"] == 4 and capacity["max_task_attempts"] == 6
    items = ["bad", "Read alpha", "READ ALPHA", "Read beta", "Read gamma"]
    llm = ScriptedTeamLLM({"Compare": [[call("research_subtasks", subtasks=items)],
                                       [call("finish", report="[done] compared")]], "Read": []})
    result = _run_parent(resumed, llm, session_minutes=15)
    reply = json.loads(next(m["content"] for m in result.messages if m["role"] == "tool"))
    assert [p["question"] for p in reply["parts"]] == ["Read alpha", "Read beta"]
    assert [r["item"] for r in reply["refused"]] == ["bad", "Read gamma"]
    assert reply["team"]["capacity"]["attempts_remaining"] == 0
    assert len(TaskRecord.list_ids()) == 7


def test_interrupted_before_dispatch_keeps_reservations_and_one_place_cannot_split(monkeypatch):
    rec = parent()
    scout = Scout(rec, llm=ScriptedTeamLLM({}), client_factory=offline_client)
    assert "error" in split(scout, ["bad", "One topic", "ONE TOPIC"])
    assert "team_board" not in rec.state

    def interrupt(*args, **kwargs):
        assert TaskRecord.load(rec.id).state["team_board"]["attempts_used"] == 5
        raise KeyboardInterrupt

    monkeypatch.setattr(scout, "_fan_out", interrupt)
    with pytest.raises(KeyboardInterrupt):
        split(scout, questions(5))
    llm = ScriptedTeamLLM({"Compare": [[call("research_subtasks", subtasks=questions(2))],
                                       [call("finish", report="[done] direct")]]})
    result = _run_parent(TaskRecord.load(rec.id), llm)
    assert "research_subtasks" not in llm.tools_seen["Compare"][0]
    assert "1 of 6 worker attempts" in str(llm.messages_seen["Compare"][0])
    assert not result.steps[0].ok and result.status == "done"
    assert all(p["status"] == "unserved" for p in result.state["team_board"]["parts"].values())
    assert team.attempts_remaining(result.state) == 1
    assert TaskRecord.list_ids() == [rec.id]


def test_retry_reserved_before_record_creation_and_first_failure_kept_when_full(monkeypatch):
    rec = parent()
    created = []
    new = TaskRecord.new

    def observe(objective, **kwargs):
        created.append(TaskRecord.load(rec.id).state["team_board"]["attempts_used"])
        return new(objective, **kwargs)

    def fail(messages, idx):
        raise RuntimeError("no catalog available")

    monkeypatch.setattr(TaskRecord, "new", staticmethod(observe))
    llm = ScriptedTeamLLM({"Study": [fail, fail], "A first attempt failed": [[call("finish", report="retried")]]})
    scout = Scout(rec, llm=llm, client_factory=offline_client)
    monkeypatch.setattr(scout, "_parallel", lambda: 1)
    reply = split(scout, questions(5))
    assert created == [5, 6, 6, 6, 6, 6]
    first, second = reply["parts"][:2]
    assert "retried" in first["summary"]
    assert second["status"] == "failed" and "no catalog available" in second["summary"]
    assert TaskRecord.load(second["task_id"]).status == "failed"
    board = rec.state["team_board"]
    board.update(parts={}, revisions=[])
    rec.save()
    assert team.attempts_remaining(TaskRecord.load(rec.id).state) == 0


def test_last_place_recruited_on_second_split_is_saved_before_start(monkeypatch):
    rec = parent()
    observed = []

    def follow_up(messages, idx):
        observed.append(TaskRecord.load(rec.id).state["team_board"]["attempts_used"])
        return [call("finish", report="checked archive")]

    llm = ScriptedTeamLLM({
        "Study": [],
        "Read alpha": [[call("team_work", action="recruit", question="Compare archive versions"),
                        call("team_work", action="recruit", question="Locate missing publications")]],
        "Read beta": [],
        "Compare archive": [follow_up],
    })
    scout = Scout(rec, llm=llm, client_factory=offline_client)
    monkeypatch.setattr(scout, "_parallel", lambda: 1)
    split(scout, questions(3))
    result = split(scout, ["Read alpha", "Read beta"])
    assert observed == [6] and len(TaskRecord.list_ids()) == 7
    assert result["team"]["recruited"] == 1
    replies = [json.loads(m["content"]) for m in llm.messages_seen["Read alpha"][1] if m["role"] == "tool"]
    assert [r["accepted"] for r in replies] == [True, False]
    assert [r["parts_remaining"] for r in replies] == [0, 0]
    assert team.attempts_remaining(TaskRecord.load(rec.id).state) == 0


def test_recruits_and_retries_compete_for_last_place():
    rec = parent()
    scout = Scout(rec, llm=ScriptedTeamLLM({"Study": []}), client_factory=offline_client)
    split(scout, questions(3))
    parts = [Part(1, "Read first source"), Part(2, "Read second source")]
    session = team.TeamSession(rec.state, parts, parallel=2, persist=scout._persist_team_board)
    a, b = [session.next_to_start() for _ in parts]
    worker = session.worker_handle(a)

    def recruit(question):
        return worker.call({"action": "recruit", "question": question})["accepted"]

    assert not recruit("bad") and not recruit(b.question)
    assert worker.call({"action": "gap", "topic": "coverage dates"})["ok"]
    assert worker.call({"action": "take_gap"})["ok"]
    assert worker.call({"action": "wait", "wait_for": "board", "since_rev": 0})["ok"]
    assert worker.call({"action": "status"})["board"]["capacity"]["recruits_remaining"] == 1
    ready = threading.Barrier(2, timeout=TEST_BROWSER_TIMEOUT)

    def compete(fn, arg):
        ready.wait()
        return fn(arg)

    with ThreadPoolExecutor(2) as pool:
        one = pool.submit(compete, recruit, "Compare archive versions")
        two = pool.submit(compete, session.reserve_retry, b)
        assert one.result() != two.result()
    assert not recruit("Locate missing publications")
    assert TaskRecord.load(rec.id).state["team_board"]["attempts_used"] == 6
    view = json.loads(worker.board_message()[0]["content"].splitlines()[1])
    assert view["capacity"]["recruits_remaining"] == view["capacity"]["attempts_remaining"] == 0
    session.close()


@pytest.mark.parametrize("status", ["running", "stale", "stopped", "stalled", "failed"])
def test_legacy_interruption_between_retry_save_and_board_update(status, capsys):
    rec = parent()
    # The retry exists on disk. The board still points at the first child.
    ids = []
    for label in ("Alpha", "Beta", "Gamma", "Gamma retry"):
        child = TaskRecord.new(label, tor=False)
        child.state["parent"] = rec.id
        child.save()
        ids.append(child.id)
    rec.state["team_board"] = {
        "next_part": 4, "fanout": 1,
        "parts": {f"p{i}": {"task_id": tid, "status": status if i == 3 else "done"}
                  for i, tid in enumerate(ids[:3], 1)},
        "revisions": [{"op": "attempt", "part_id": f"p{i}", "summary": "attempt 1"} for i in (1, 2, 3)],
    }
    rec.save()
    assert cli.main(["team", rec.id, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["board"]["capacity"]["attempts_remaining"] == 2
    scout = Scout(TaskRecord.load(rec.id), llm=ScriptedTeamLLM({"Study": []}), client_factory=offline_client)
    scout._team_resume()
    assert len(split(scout, questions(3))["parts"]) == 2
    assert len(TaskRecord.list_ids()) == 7  # parent plus six children, including the unlinked retry
    assert team.attempts_remaining(TaskRecord.load(rec.id).state) == 0


def test_legacy_high_water_and_surviving_retries_are_counted_before_stale_cleanup():
    state = {"team_mode": True, "team_board": {
        "next_part": 5, "fanout": 2, "parts": {"p4": {"status": "running", "detail": "attempt 2"}},
        "revisions": [{"op": "attempt", "part_id": "p4", "summary": "attempt 2 (child)"}],
    }}
    assert team.attempts_remaining(state) == 1
    assert team.release_stale(state)
    assert state["team_board"]["attempts_used"] == 5
    state["team_board"].update(parts={}, revisions=[])
    assert team.attempts_remaining(state) == 1
    state["team_board"] = {"next_part": 18, "parts": {}}
    assert team.attempts_remaining(state) == 0
    state["team_board"] = {"next_part": 4, "parts": {}, "revisions": [
        {"op": "attempt", "part_id": "p1", "summary": "attempt 2 (child)"}]}
    assert team.attempts_remaining(state) == 2
    state["team_board"]["revisions_dropped"] = 20
    assert team.attempts_remaining(state) == 0


@pytest.mark.parametrize("board", [None, [], {}, {"next_part": -1}, {"next_part": True},
                                   {"next_part": 3, "attempts_used": 0, "fanout": 3},
                                   {"next_part": 3, "attempts_used": "0"}, {"next_part": 3, "attempts_used": False},
                                   {"next_part": 3, "attempts_used": -1}, {"next_part": 3, "attempts_used": 10**100},
                                   {"next_part": 3, "revisions": [{"op": "attempt", "part_id": []}]}])
def test_bad_budget_cannot_open_another_split(board):
    rec = parent()
    rec.state["team_board"] = board
    scout = Scout(rec, llm=ScriptedTeamLLM({}), client_factory=offline_client)
    scout._team_resume()
    assert team.attempts_remaining(rec.state) == 0
    assert "error" in split(scout, questions(2))
    assert TaskRecord.list_ids() == [rec.id]
