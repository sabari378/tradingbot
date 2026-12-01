import os
import subprocess
import sys
from pathlib import Path

from nirv.services.demo_account_lock import account_order_lock


def test_two_processes_cannot_enter_account_order_section_together(tmp_path):
    lock = tmp_path / "account.lock"
    events = tmp_path / "events.txt"
    source = """
import sys,time,os
from pathlib import Path
from nirv.services.demo_account_lock import account_order_lock
with account_order_lock(sys.argv[1]):
 with Path(sys.argv[2]).open('a') as f:f.write('start '+str(os.getpid())+'\\n')
 time.sleep(.15)
 with Path(sys.argv[2]).open('a') as f:f.write('end '+str(os.getpid())+'\\n')
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).parents[1])
    jobs = [subprocess.Popen([sys.executable, "-c", source, str(lock), str(events)], env=env) for _ in range(2)]
    assert all(p.wait(timeout=10) == 0 for p in jobs)
    lines = events.read_text().splitlines()
    assert [line.split()[0] for line in lines] == ["start", "end", "start", "end"]
    assert lines[0].split()[1] == lines[1].split()[1]
    assert lines[2].split()[1] == lines[3].split()[1]
    # Released on normal exit and can be reacquired.
    with account_order_lock(lock):
        pass
