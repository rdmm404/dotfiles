"""The flat Herdr mods use the shared design tokens, not bare numbers.

Corners, line widths, gaps, padding and text sizes must come from the tokens
in lib/herdr_flat/flat.js, which lib/herdr_flat/sync writes into each mod's
main.js between `// <flat-tokens>` markers.
Margins are left alone: the shipped code uses them for optical alignment.
A line that must keep a literal says why with `// flat: keep`.
"""
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'lib/herdr_flat/flat.js'
MODS = ROOT / 'global/.config/herdr-app/mods'
SESSIONS = MODS / 'flat-launch/sessions.py'
TOKENS = set(re.findall(r'^export const (\w+)', SOURCE.read_text(), re.M))
GOVERNED = re.compile(
    r'\.(gap|gap_x|gap_y|p|px|py|pt|pb|pl|pr|text_size|rounded(?:_[a-z]+)?|border(?:_[tblrxy])?)'
    r'\(([^()]*)\)')
NUMBER = re.compile(r'(?<![\w.#])(\d+(?:\.\d+)?)(?![\w.])')
FIXED_WIDTH = re.compile(r'\.border(?:_[tblrxy])?_(?:[2-9]|\d\d)\(\)')
KEEP = '// flat: keep'


def flat_mods():
    return sorted(p for p in MODS.glob('flat-*') if p.is_dir())


def violations(path):
    found = []
    where = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path.name
    for no, line in enumerate(path.read_text().splitlines(), 1):
        if KEEP in line:
            continue
        for m in GOVERNED.finditer(line):
            arg = m.group(2)
            numbers = [n for n in NUMBER.findall(arg) if float(n) != 0]
            uses_token = any(re.search(rf'\b{t}\b', arg) for t in TOKENS)
            if numbers and not uses_token:
                found.append(f'{where}:{no}: {m.group(0)}')
        for m in FIXED_WIDTH.finditer(line):
            found.append(f'{where}:{no}: {m.group(0)} (lines are LINE wide)')
    return found


class FlatTokensTest(unittest.TestCase):
    def test_there_are_flat_mods(self):
        self.assertTrue(flat_mods())

    def test_every_token_block_matches_the_source(self):
        result = subprocess.run([str(ROOT / 'lib/herdr_flat/sync'), '--check'],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_style_values_come_from_tokens(self):
        found = []
        for mod in flat_mods():
            for js in sorted(mod.glob('*.js')):
                found += violations(js)
        self.assertEqual(found, [], 'bare style numbers:\n' + '\n'.join(found))

    def test_a_bare_number_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp) / 'probe.js'
            probe.write_text('div().gap(8).rounded(R).px(S2).pl(S2 + 22).p(0)\n'
                             'div().rounded(6) // flat: keep\n')
            self.assertEqual([v.rsplit(': ', 1)[1] for v in violations(probe)], ['.gap(8)'])


class LaunchSessionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name).resolve()
        self.work = self.home / 'repo'
        self.work.mkdir()
        self.env = {
            'PATH': os.environ['PATH'],
            'HOME': str(self.home),
            'XDG_DATA_HOME': str(self.home / 'data'),
        }

    def make_opencode_db(self, path=None):
        db = path or (self.home / 'data/opencode/opencode.db')
        db.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(db)
        con.execute('PRAGMA journal_mode=WAL')
        con.execute('''CREATE TABLE session_v2 (
            id TEXT PRIMARY KEY,
            parent_id TEXT,
            directory TEXT NOT NULL,
            title TEXT,
            time_updated INTEGER NOT NULL,
            time_archived INTEGER
        )''')
        con.execute('''CREATE TABLE session_message (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            type TEXT NOT NULL,
            seq INTEGER NOT NULL,
            data TEXT NOT NULL
        )''')
        return con

    def run_sessions(self, *args, env=None):
        merged = dict(self.env, **(env or {}))
        res = subprocess.run([sys.executable, str(SESSIONS), *args],
                             env=merged, capture_output=True, text=True, check=True)
        return json.loads(res.stdout)

    def test_opencode_sessions_and_filters(self):
        con = self.make_opencode_db()
        con.executemany(
            'INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?)',
            [
                ('ses_titled', None, str(self.work) + '/', 'Fix checkout', 1797600300000, None),
                ('ses_untitled', None, str(self.work), None, 1797600200000, None),
                ('ses_empty', None, str(self.work), '', 1797600250000, None),
                ('ses_child', 'ses_titled', str(self.work), 'Subagent task', 1797600400000, None),
                ('ses_archived', None, str(self.work), 'Old automated', 1797600500000, 1797600500000),
                ('ses_missing_dir', None, str(self.home / 'gone'), 'Deleted wt', 1797600600000, None),
            ],
        )
        con.executemany(
            'INSERT INTO session_message VALUES (?, ?, ?, ?, ?)',
            [
                ('m1', 'ses_untitled', 'system', 0, json.dumps({'text': 'ignore me'})),
                ('m2', 'ses_untitled', 'user', 1, json.dumps({'text': 'first  prompt\nsecond line'})),
                ('m3', 'ses_untitled', 'user', 2, json.dumps({'text': 'later prompt'})),
            ],
        )
        con.commit()
        con.close()

        got = self.run_sessions('10')
        self.assertEqual([s['id'] for s in got], ['ses_titled', 'ses_untitled'])
        self.assertEqual(got[0], {
            'agent': 'opencode',
            'id': 'ses_titled',
            'folder': str(self.work),
            'title': 'Fix checkout',
            'titled': True,
            'argv': ['opencode', '--session', 'ses_titled'],
            'mtime': 1797600300,
        })
        self.assertEqual(got[1]['title'], 'first prompt second line')
        self.assertFalse(got[1]['titled'])
        self.assertEqual(got[1]['mtime'], 1797600200)

    def test_merges_with_claude_and_respects_limit(self):
        con = self.make_opencode_db()
        con.executemany(
            'INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?)',
            [
                ('ses_newest', None, str(self.work), 'OC newest', 1797600300000, None),
                ('ses_oldest', None, str(self.work), 'OC oldest', 1797600100000, None),
            ],
        )
        con.commit()
        con.close()

        claude_dir = self.home / '.claude/projects/demo'
        claude_dir.mkdir(parents=True)
        claude_file = claude_dir / 'cid-1.jsonl'
        claude_file.write_text(
            json.dumps({'type': 'custom-title', 'customTitle': 'Claude mid', 'cwd': str(self.work)}) + '\n'
        )
        os.utime(claude_file, (1797600200, 1797600200))

        got = self.run_sessions('2')
        self.assertEqual([(s['agent'], s['id']) for s in got],
                         [('opencode', 'ses_newest'), ('claude', 'cid-1')])

    def test_opencode_db_override_and_missing_db(self):
        self.assertEqual(self.run_sessions('10'), [])
        alt = self.home / 'custom.db'
        con = self.make_opencode_db(alt)
        con.execute('INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?)',
                    ('ses_alt', None, str(self.work), 'Alt DB', 1797600100000, None))
        con.commit()
        con.close()
        got = self.run_sessions('10', env={'OPENCODE_DB': str(alt)})
        self.assertEqual([s['id'] for s in got], ['ses_alt'])


if __name__ == '__main__':
    unittest.main()
