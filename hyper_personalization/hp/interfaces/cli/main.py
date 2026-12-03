from __future__ import annotations

import argparse

from hp.interfaces.cli import (assistant_commands, demand_commands, demo_commands, engine_commands, instore_commands,
                              journey_commands, ops_commands, program_doc, service_commands, simulation_commands, substitute_commands,
                              sync_commands, tool_commands, ui_commands)


def main(argv=None):
    p = argparse.ArgumentParser(prog="hp", description="PEPITO hyper-personalization decision engine")
    sub = p.add_subparsers(dest="cmd", required=True)
    for module in (engine_commands, journey_commands, substitute_commands, ops_commands, simulation_commands,
                   ui_commands, sync_commands, tool_commands, instore_commands, service_commands, demand_commands,
                   assistant_commands, demo_commands, program_doc):
        module.register(sub)
    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
