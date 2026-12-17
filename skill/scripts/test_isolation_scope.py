"""Exercise the installed audit hook in a separate Python interpreter."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_isolated_replay import guarded_environment


class IsolationScope(unittest.TestCase):
    def test_sibling_copy_is_allowed_but_source_and_network_are_blocked(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / '한글 경로' / 'clone'
            root.mkdir(parents=True)
            (root / 'private').write_bytes(b'source')
            parent = root.parent / 'clone_sibling'
            work = parent / 'submission'
            work.mkdir(parents=True)
            (work / 'input').write_bytes(b'copy')
            env = guarded_environment(root, parent)
            self.assertNotIn('UPSTAGE_API_KEY', env)
            script = """
import os, socket, sys
from pathlib import Path
assert os.environ.get('DHODH_ISOLATED_AUDIT') == '1'
assert Path('input').read_bytes() == b'copy'
for action in (lambda: Path(sys.argv[1]).read_bytes(), lambda: os.listdir(sys.argv[2]),
               lambda: os.scandir(sys.argv[2]), lambda: socket.getaddrinfo('localhost', 1)):
    try:
        action()
    except RuntimeError:
        continue
    raise AssertionError('Guard failed open')
"""
            cp = subprocess.run([sys.executable, '-B', '-c', script,
                                 str(root/'private'), str(root)], cwd=work, env=env, capture_output=True)
            self.assertEqual(cp.returncode, 0, cp.stderr)
