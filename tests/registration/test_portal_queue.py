"""Two portal reads of one question run at the same time (get_gpa and get_program): the second waits for the first
instead of being told the window is busy (2026-12-24). A write still refuses anything that comes meanwhile."""
import threading

from app.skill_runtime.academic_registration import qldt_portal


class Portal(qldt_portal.QldtPortal):
    def __init__(self):
        super().__init__()
        self.started, self.go = threading.Event(), threading.Event()

    def _operate(self, operation, *args):
        if not self.started.is_set():
            self.started.set()
            self.go.wait(5)
        return {"status": "finished", "operation": operation}


def while_running(first, second):
    portal, results = Portal(), {}
    thread = threading.Thread(target=lambda: results.update(first=portal.run(first)))
    thread.start()
    assert portal.started.wait(5)
    threading.Timer(0.2, portal.go.set).start()
    results["second"] = portal.run(second)
    portal.go.set()
    thread.join(5)
    return results


def test_a_read_waits_for_the_read_before_it():
    results = while_running("aggregate_result", "program")
    assert results["first"]["status"] == results["second"]["status"] == "finished"


def test_a_read_does_not_wait_for_a_registration_step():
    assert while_running("prepare", "program")["second"]["status"] == "busy"


def test_a_registration_step_does_not_queue():
    assert while_running("program", "submit")["second"]["status"] == "busy"
