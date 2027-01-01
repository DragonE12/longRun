#!/usr/bin/env python3
"""Runs the tests. See "Tests" in README.md."""
import os, shutil, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); a = sys.argv[1:]; t = time.time()
if '--fresh' in a: a.remove('--fresh'); shutil.rmtree(os.path.join(HERE, '.recorded'), ignore_errors=True)
files = ['test_app.py', 'test_runs.py', 'test_roads.py', 'test_buttons.py', 'test_safety.py', 'test_database.py']
runs = [(f, subprocess.Popen([sys.executable, os.path.join(HERE, f), *a], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)) for f in files]  # side by side
out = [(f, p.communicate()[0], p.returncode) for f, p in runs]
for f, s, _ in out: print(f'\n{f}\n{s.rstrip()}')
ok = sum(s.count('\nok ') + s.startswith('ok ') for _, s, _ in out); bad = [f for f, _, c in out if c]
print(f'\n{ok} passed' + (f', and something failed in {", ".join(bad)}' if bad else '') + f'. {time.time() - t:.0f}s'); sys.exit(1 if bad or not ok else 0)
