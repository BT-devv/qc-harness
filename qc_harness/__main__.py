"""`python3 -m qc_harness`. QC_HARNESS_HOME must be set before any Pam module resolves paths."""
import os
import sys


def main() -> int:
    argv = sys.argv[1:]
    if '--home' in argv[:-1]:
        os.environ['QC_HARNESS_HOME'] = os.path.abspath(os.path.expanduser(argv[argv.index('--home') + 1]))
    from qc_harness.harness.cli import main as run
    return run(argv)


if __name__ == '__main__':
    raise SystemExit(main())
