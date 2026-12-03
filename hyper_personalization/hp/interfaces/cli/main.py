from __future__ import annotations

import argparse

from hp.interfaces.cli import (demo_commands, engine_commands, journey_commands, ops_commands, program_doc,
                              simulation_commands, sync_commands, tool_commands, ui_commands)


def main(argv=None):
    p = argparse.ArgumentParser(prog="hp", description="PEPITO hyper-personalization decision engine")
    sub = p.add_subparsers(dest="cmd", required=True)
    for module in (engine_commands, journey_commands, ops_commands, simulation_commands, ui_commands, sync_commands,
                   tool_commands, demo_commands, program_doc):
        module.register(sub)
    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
