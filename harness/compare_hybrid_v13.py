"""Run color-swapped subprocess matches against the identified hybrid variant."""
import json
from pathlib import Path
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
HYBRID = ROOT.parent / 'hybrid-v13-test'
OUT = ROOT / 'docs/results/2026-12-08-hybrid-v13'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for seed in (71, 72):
        commands = {
            'misty_clock': shlex.join([sys.executable, str(ROOT / 'bot/protocol.py'),
                                      '--agent', 'misty_clock', '--seed', str(seed)]),
            'hybrid_all_deep': shlex.join([sys.executable, str(HYBRID / 'bot/protocol.py'),
                                          '--agent', 'hybrid_all_deep', '--seed', str(seed + 100)]),
        }
        for white, black in (('misty_clock', 'hybrid_all_deep'), ('hybrid_all_deep', 'misty_clock')):
            path = OUT / f'{seed}-{white}.json'
            subprocess.run([sys.executable, str(ROOT / 'referee.py'), '--trusted-local',
                            '--white', commands[white], '--black', commands[black],
                            '--white-name', white, '--black-name', black,
                            '--base-time', '180', '--increment', '2', '--max-plies', '1000',
                            '--output', str(path)], check=True, cwd=ROOT)
            game = json.loads(path.read_text())
            rows.append(dict(white=white, black=black, seed=seed, result=game['result'],
                             reason=game['reason'], plies=len(game['frames']) - 1))
            (OUT / 'summary.json').write_text(json.dumps(rows, indent=2) + '\n')


if __name__ == '__main__':
    main()
