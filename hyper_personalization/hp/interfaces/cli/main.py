from __future__ import annotations

import argparse
import sys

from hp.interfaces.cli import (app_commands, assistant_commands, demand_commands, demo_commands, engine_commands,
                              foundation_commands, instore_commands, journey_commands, learning_commands, ops_commands,
                              program_doc, service_commands, sim_suite_commands, sim_world_commands, simulation_commands,
                              substitute_commands, sync_commands, tool_commands, ui_commands)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    p = argparse.ArgumentParser(prog="hp", description="PEPITO hyper-personalization decision engine")
    sub = p.add_subparsers(dest="cmd", required=True)
    for module in (engine_commands, journey_commands, substitute_commands, ops_commands, simulation_commands,
                   sim_world_commands, sim_suite_commands,
                   ui_commands, sync_commands, tool_commands, instore_commands, service_commands, demand_commands,
                   assistant_commands, foundation_commands, learning_commands, app_commands, demo_commands, program_doc):
        module.register(sub)
    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
