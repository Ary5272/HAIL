"""
HAIL -- AI that actually does things on your computer.

Usage:
  hail                          Interactive terminal

  BUILD & CODE:
  hail build "task"             Build a complete project
  hail code "task"              Write and run a script
  hail run <file>               Execute + auto-fix until success
  hail fix <file.py>            Debug and fix a broken file
  hail explain <file>           Explain what a file does
  hail format <file.py>         Format a Python file
  hail project <name> [tmpl]    Create project from template

  FILE & STORAGE:
  hail clean                    Organize Downloads by file type
  hail clean --deep             Clean system junk (temp files, caches)
  hail tree [path]              Directory tree viewer
  hail size [path]              Find largest files
  hail duplicates [path]        Find duplicate files
  hail rename <dir> <pat> <rep> Bulk rename files
  hail diff <dir1> <dir2>       Compare two folders
  hail zip <path>               Compress files
  hail unzip <file.zip>         Extract archive
  hail search <query> [path]    Search text inside files
  hail hash <file>              File checksum (sha256)

  SYSTEM & PERFORMANCE:
  hail analyze                  System performance check
  hail diagnose                 Why is my system slow?
  hail processes [--ram]        View running processes
  hail kill <name|pid>          Kill a process
  hail disk [path]              Disk usage breakdown
  hail startup                  View startup programs
  hail env [filter]             Show environment variables
  hail path                     Show PATH entries

  NETWORK:
  hail ping [host]              Test connectivity
  hail ip                       Show local + public IP
  hail website <url>            Check website status
  hail download <url>           Download a file

  DEV TOOLS:
  hail imports <file.py>        Check for missing imports
  hail packages [query]         List installed packages
  hail pyenv                    Python environment info

  UTILITIES:
  hail calc <expression>        Calculator
  hail timer [start|stop|N]     Timer / countdown
  hail note [add|list|del]      Quick notes
  hail todo [add|list|done|clr] Todo list
  hail random [type]            Random generator
  hail watch [path]             Watch folder for changes
  hail convert <v> <u> to <u>   Unit converter
  hail date [query]             Date/time tool
  hail lorem [N] [words|p]      Lorem ipsum text
  hail color <hex|rgb>          Color converter
  hail string <op> <text>       String tools
  hail cheat <topic>            Cheat sheets (git, python, etc)
  hail clipboard [text]         Show/set clipboard

  DATA & DEV:
  hail json <file>              Pretty print / validate JSON
  hail csv <file> [rows]        Quick CSV viewer
  hail encode/decode <fmt> <t>  Base64 / URL / hex
  hail count <file>             Lines/words/chars (wc)
  hail compare <f1> <f2>        Compare two files line by line
  hail extract <file>           Extract emails/URLs/IPs
  hail serve [port] [dir]       HTTP file server
  hail ports                    Show listening ports
  hail age <file>               How old is a file
  hail benchmark                CPU/memory/disk benchmark
  hail speedtest                Internet speed test
  hail wifi                     WiFi connection info
  hail battery                  Battery status

  INTELLIGENCE:
  hail goal "big task"          Break into sub-tasks, execute all
  hail pipeline "task"          Multi-agent pipeline
  hail evolve                   Self-improve from past experience

  HISTORY:
  hail history                  Past task executions
  hail replay <id>              Re-run a past task
  hail skills                   View learned skills
  hail strategies               View learned strategies

  hail open <app>               Launch an application
  hail find "query"             Find files
  hail demo <name>              Built-in demos
  hail --status                 Print status JSON
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from hail.core.config import HAILConfig
from hail.core.node import Node
from hail.core.live_log import LiveLog


def setup_logging(level: str = "INFO", quiet: bool = False):
    if quiet:
        level = "WARNING"
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    logging.getLogger("transformers").setLevel(logging.WARNING)
    logging.getLogger("torch").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("huggingface_hub").setLevel(logging.WARNING)
    logging.getLogger("filelock").setLevel(logging.WARNING)


# Commands that run instantly and exit (no need for full node boot logging)
QUICK_COMMANDS = {
    "calc", "timer", "note", "todo", "random", "rand", "tree", "size",
    "duplicates", "dupes", "rename", "diff", "zip", "unzip", "search",
    "hash", "diagnose", "processes", "procs", "ps", "kill", "disk",
    "startup", "env", "path", "ping", "ip", "website", "check",
    "download", "dl", "format", "fmt", "imports", "packages", "pkgs",
    "pyenv", "project", "convert", "encode", "decode", "json", "csv",
    "compare", "cmp", "count", "wc", "date", "extract", "battery", "bat",
    "lorem", "color", "cheat", "benchmark", "bench", "speedtest", "wifi",
    "clipboard", "clip", "age", "string", "str", "watch", "serve",
    "ports", "organize", "analyze", "clean", "find", "open", "explain",
    "fix", "run", "history", "replay", "skills", "strategies",
}


def parse_args():
    parser = argparse.ArgumentParser(
        prog="hail",
        description="HAIL -- A powerful CLI with 60+ commands",
        epilog=(
            "Quick commands: calc, timer, note, todo, random, convert, date, color, lorem, string, cheat, clipboard\n"
            "File tools:     clean, tree, size, duplicates, rename, diff, zip, unzip, search, hash\n"
            "System:         analyze, diagnose, processes, kill, disk, startup, env, path, benchmark, battery\n"
            "Network:        ping, ip, website, download, speedtest, wifi, serve, ports\n"
            "Dev tools:      fix, format, imports, packages, pyenv, json, csv, encode, decode, compare, count, extract, project\n"
            "Build:          build, code, run, explain, goal, pipeline, evolve\n"
            "History:        history, replay, skills, strategies\n"
            "Other:          open, find, demo, watch, age\n"
            "\nRun 'hail' with no arguments for interactive mode."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "command", nargs="?", default=None,
        help="Command to run (see list above)",
    )
    parser.add_argument(
        "args", nargs="*", default=[],
        help="Arguments for the command",
    )

    # Flag-based modes
    parser.add_argument("--status", action="store_true", help="Print status JSON")
    parser.add_argument("--exec", dest="execute", type=str, default=None, help="Execute a goal")
    parser.add_argument("--serve", action="store_true", help="Headless network node")

    # Options
    parser.add_argument("--config", type=str, default=None, help="Config file path")
    parser.add_argument("--log-level", type=str, default=None, help="Log level")
    parser.add_argument("--load-model", action="store_true", help="Auto-load model")
    parser.add_argument("--allow-shell", action="store_true", help="Enable shell execution")
    parser.add_argument("--network", action="store_true", help="Enable P2P networking")
    parser.add_argument("--quiet", action="store_true", help="Suppress live logging")

    return parser.parse_args()


async def main():
    args = parse_args()

    # Load config
    config = HAILConfig.load(args.config) if args.config else HAILConfig.load()
    config.apply_env_overrides()

    if args.log_level:
        config.log_level = args.log_level
    if args.allow_shell:
        config.safety.allow_shell_exec = True
    if args.network:
        config.network.enabled = True

    # Auto-quiet for direct commands (no startup noise)
    is_quick = args.command and args.command.lower() in QUICK_COMMANDS
    is_quiet = args.quiet or is_quick

    setup_logging(config.log_level, quiet=is_quiet)

    # Init live logger
    log = LiveLog.init(color=True)
    if is_quiet:
        log.mute()

    # Create and start node
    node = Node(config)
    await node.start()

    if args.load_model:
        node.intelligence.load_model()

    try:
        # Flag-based modes
        if args.status:
            import json
            print(json.dumps(node.status(), indent=2))
            return

        if args.execute:
            result = await node.execute(args.execute)
            print(result)
            return

        if args.serve:
            if not config.network.enabled:
                config.network.enabled = True
                await node.network.start()
            print(f"HAIL node {node.node_id} serving on port {config.network.listen_port}")
            print("Press Ctrl+C to stop.")
            await asyncio.Event().wait()
            return

        # Direct commands
        if args.command:
            cmd = args.command.lower()
            cmd_args = " ".join(args.args)

            if cmd == "build":
                if not cmd_args:
                    print("Usage: hail build \"project description\"")
                    print("\nExamples:")
                    print('  hail build "a password generator with GUI"')
                    print('  hail build "a web scraper for news headlines"')
                    print('  hail build "a todo app with file storage"')
                    return
                from hail.agents.base import TaskGoal
                result = await node.agents.execute_goal(TaskGoal(description=cmd_args, max_retries=5))
                print(result)

            elif cmd == "code":
                if not cmd_args:
                    print("Usage: hail code \"what to code\"")
                    return
                from hail.agents.base import TaskGoal
                result = await node.agents.execute_goal(TaskGoal(description=cmd_args))
                print(result)

            elif cmd == "run":
                if not cmd_args:
                    print("Usage: hail run <file.py or task>")
                    return
                print(node.os_control.run_task(cmd_args, node))

            elif cmd == "fix":
                if not cmd_args:
                    print("Usage: hail fix <file.py>")
                    return
                print(node.os_control.fix_file(cmd_args, node))

            elif cmd == "explain":
                if not cmd_args:
                    print("Usage: hail explain <file>")
                    return
                print(node.os_control.explain(cmd_args, node))

            elif cmd == "clean":
                if "--deep" in cmd_args:
                    from hail.core.utilities import deep_clean
                    apply = "--apply" in cmd_args
                    print(deep_clean(dry_run=not apply))
                else:
                    target = cmd_args or "downloads"
                    result = node.os_control.clean(target)
                    if result.files_moved:
                        print(f"Organized {result.files_moved} files into {len(result.categories_used)} folders")
                    elif result.errors:
                        for e in result.errors:
                            print(f"Error: {e}")
                    else:
                        print("Already clean!")

            elif cmd == "open":
                if not cmd_args:
                    print("Usage: hail open <app name>")
                    return
                print(node.os_control.open_app(cmd_args))

            elif cmd == "analyze":
                r = node.os_control.analyze()
                print(f"CPU: {r.cpu_percent}% | RAM: {r.ram_used_gb}/{r.ram_total_gb}GB ({r.ram_percent}%)")
                print(f"Disk: {r.disk_used_gb}/{r.disk_total_gb}GB ({r.disk_percent}%)")
                if r.warnings:
                    for w in r.warnings:
                        print(f"  WARNING: {w}")
                if r.top_processes:
                    print("\nTop processes:")
                    for p in r.top_processes[:5]:
                        print(f"  {p['name']:25s} CPU={p['cpu']:.1f}%  RAM={p['ram_mb']:.0f}MB")

            elif cmd == "find":
                if not cmd_args:
                    print("Usage: hail find <query>")
                    return
                results = node.os_control.find(cmd_args)
                for r in results[:20]:
                    print(f"  {r['path']}")
                if not results:
                    print("  No matches.")

            elif cmd == "demo":
                from hail.demos import run_demo, list_demos
                if not cmd_args:
                    print(list_demos())
                else:
                    print(run_demo(cmd_args))

            elif cmd == "goal":
                if not cmd_args:
                    print('Usage: hail goal "build a game and improve it 3 times"')
                    return
                result = await node.goals.execute_goal(cmd_args)
                print(result)

            elif cmd == "evolve":
                report = node.evolution.evolve()
                print(f"Tasks analyzed: {report.tasks_analyzed}")
                print(f"Success rate: {report.performance_score:.0%}")
                print(f"New strategies: {report.strategies_created}")
                if report.recommendations:
                    print("\nRecommendations:")
                    for r in report.recommendations:
                        print(f"  {r}")

            elif cmd == "history":
                tasks = node.history.get_all(limit=20)
                if not tasks:
                    print("No history yet.")
                else:
                    for t in tasks:
                        status = "OK" if t.success else "FAIL"
                        print(f"  {t.short_id} [{status}] {t.command:6s} {t.description[:60]}  {t.age_str}")

            elif cmd == "replay":
                if not cmd_args:
                    print("Usage: hail replay <task-id>")
                    return
                task = node.history.get_by_id(cmd_args)
                if not task:
                    print(f"Task not found: {cmd_args}")
                    return
                print(f"Replaying: {task.description}")
                from hail.agents.base import TaskGoal
                result = await node.agents.execute_goal(TaskGoal(description=task.description, max_retries=5))
                print(result)

            elif cmd == "pipeline":
                if not cmd_args:
                    print("Usage: hail pipeline \"task description\"")
                    return
                from hail.agents.pipeline import AgentPipeline
                pipe = AgentPipeline(node)
                result = await pipe.execute(cmd_args)
                print(f"Status: {'SUCCESS' if result.success else 'FAILED'}")
                print(f"Rounds: {result.iterations} | Model calls: {result.model_calls}")
                if result.output:
                    print(f"\nOutput:\n{result.output[:500]}")

            elif cmd == "skills":
                skills = node.memory.skills.list_all()
                if not skills:
                    print("No skills learned yet.")
                else:
                    for s in skills[:20]:
                        print(f"  {s.name:30s} reliability={s.reliability:.0%}  uses={s.success_count + s.fail_count}")

            elif cmd == "strategies":
                strats = node.evolution.list_strategies()
                if not strats:
                    print("No strategies yet. Run 'hail evolve' after completing tasks.")
                else:
                    for s in strats:
                        print(f"  {s.name:30s} [{s.category}] effectiveness={s.effectiveness:.0%}")

            # ── FILE & STORAGE TOOLS ─────────────────────────

            elif cmd == "tree":
                from hail.core.utilities import tree
                target = cmd_args or "."
                print(tree(target))

            elif cmd == "size":
                from hail.core.utilities import find_largest
                target = cmd_args or "."
                print(find_largest(target))

            elif cmd == "duplicates" or cmd == "dupes":
                from hail.core.utilities import find_duplicates
                target = cmd_args or "."
                print(find_duplicates(target))

            elif cmd == "rename":
                from hail.core.utilities import bulk_rename
                parts = cmd_args.split(None, 2) if cmd_args else []
                if len(parts) < 3:
                    print("Usage: hail rename <directory> <pattern> <replacement>")
                    print("  Add --apply to execute (default is dry run)")
                    return
                dry = "--apply" not in cmd_args
                rep = parts[2].replace("--apply", "").strip()
                print(bulk_rename(parts[0], parts[1], rep, dry_run=dry))

            elif cmd == "diff":
                from hail.core.utilities import diff_folders
                parts = cmd_args.split() if cmd_args else []
                if len(parts) < 2:
                    print("Usage: hail diff <folder1> <folder2>")
                    return
                print(diff_folders(parts[0], parts[1]))

            elif cmd == "zip":
                from hail.core.utilities import zip_files
                if not cmd_args:
                    print("Usage: hail zip <file_or_folder> [output.zip]")
                    return
                parts = cmd_args.split(None, 1)
                output = parts[1] if len(parts) > 1 else None
                print(zip_files(parts[0], output))

            elif cmd == "unzip":
                from hail.core.utilities import unzip_file
                if not cmd_args:
                    print("Usage: hail unzip <file.zip> [destination]")
                    return
                parts = cmd_args.split(None, 1)
                dest = parts[1] if len(parts) > 1 else None
                print(unzip_file(parts[0], dest))

            elif cmd == "search":
                from hail.core.utilities import text_search
                if not cmd_args:
                    print("Usage: hail search <query> [path]")
                    return
                parts = cmd_args.split(None, 1)
                query = parts[0]
                path = parts[1] if len(parts) > 1 else "."
                print(text_search(query, path))

            elif cmd == "hash":
                from hail.core.utilities import file_hash
                if not cmd_args:
                    print("Usage: hail hash <file> [md5|sha1|sha256]")
                    return
                parts = cmd_args.split()
                algo = parts[1] if len(parts) > 1 else "sha256"
                print(file_hash(parts[0], algo))

            # ── SYSTEM & PERFORMANCE ─────────────────────────

            elif cmd == "diagnose":
                from hail.core.utilities import diagnose
                print(diagnose())

            elif cmd == "processes" or cmd == "procs" or cmd == "ps":
                from hail.core.utilities import list_processes
                sort_by = "ram" if "--ram" in cmd_args else "cpu"
                count = 20
                for part in cmd_args.split():
                    try:
                        count = int(part)
                    except ValueError:
                        pass
                print(list_processes(sort_by, count))

            elif cmd == "kill":
                from hail.core.utilities import kill_process
                if not cmd_args:
                    print("Usage: hail kill <process-name or PID>")
                    return
                print(kill_process(cmd_args.strip()))

            elif cmd == "disk":
                from hail.core.utilities import disk_usage_breakdown
                target = cmd_args or "."
                print(disk_usage_breakdown(target))

            elif cmd == "startup":
                from hail.core.utilities import list_startup_programs
                print(list_startup_programs())

            elif cmd == "env":
                from hail.core.utilities import show_env_vars
                print(show_env_vars(cmd_args))

            elif cmd == "path":
                from hail.core.utilities import show_path
                print(show_path())

            # ── NETWORK ──────────────────────────────────────

            elif cmd == "ping":
                from hail.core.utilities import ping_test
                host = cmd_args.strip() or "8.8.8.8"
                print(ping_test(host))

            elif cmd == "ip":
                from hail.core.utilities import show_ip
                print(show_ip())

            elif cmd == "website" or cmd == "check":
                from hail.core.utilities import check_website
                if not cmd_args:
                    print("Usage: hail website <url>")
                    return
                print(check_website(cmd_args.strip()))

            elif cmd == "download" or cmd == "dl":
                from hail.core.utilities import download_file
                if not cmd_args:
                    print("Usage: hail download <url> [destination]")
                    return
                parts = cmd_args.split(None, 1)
                dest = parts[1] if len(parts) > 1 else None
                print(download_file(parts[0], dest))

            # ── DEV TOOLS ────────────────────────────────────

            elif cmd == "format" or cmd == "fmt":
                from hail.core.utilities import format_code
                if not cmd_args:
                    print("Usage: hail format <file.py>")
                    return
                print(format_code(cmd_args.strip()))

            elif cmd == "imports":
                from hail.core.utilities import check_imports
                if not cmd_args:
                    print("Usage: hail imports <file.py>")
                    return
                print(check_imports(cmd_args.strip()))

            elif cmd == "packages" or cmd == "pkgs":
                from hail.core.utilities import list_packages
                print(list_packages(cmd_args))

            elif cmd == "pyenv":
                from hail.core.utilities import check_env
                print(check_env())

            elif cmd == "project":
                from hail.core.utilities import create_project, list_templates
                if not cmd_args:
                    print(list_templates())
                    return
                parts = cmd_args.split()
                name = parts[0]
                template = parts[1] if len(parts) > 1 else "script"
                print(create_project(name, template))

            # ── UTILITIES ────────────────────────────────────

            elif cmd == "calc":
                from hail.core.utilities import calc
                if not cmd_args:
                    print("Usage: hail calc <expression>")
                    print("  Examples: 2+2, sqrt(144), sin(pi/4), 2^10")
                    return
                print(f"  = {calc(cmd_args)}")

            elif cmd == "timer":
                from hail.core.utilities import timer_start, timer_stop, countdown
                sub = cmd_args.strip().lower()
                if sub == "start":
                    print(f"  {timer_start()}")
                elif sub == "stop":
                    print(f"  {timer_stop()}")
                elif sub.isdigit():
                    countdown(int(sub))
                else:
                    print("Usage: hail timer [start|stop|<seconds>]")

            elif cmd == "note":
                from hail.core.utilities import note_add, note_list, note_delete
                parts = cmd_args.split(None, 1) if cmd_args else []
                sub = parts[0].lower() if parts else "list"
                if sub == "list" or not parts:
                    print(note_list())
                elif sub == "del" or sub == "delete" or sub == "rm":
                    if len(parts) > 1:
                        try:
                            print(note_delete(int(parts[1])))
                        except ValueError:
                            print("Usage: hail note del <id>")
                    else:
                        print("Usage: hail note del <id>")
                else:
                    # Treat everything as note text
                    print(note_add(cmd_args))

            elif cmd == "todo":
                from hail.core.utilities import todo_add, todo_list, todo_done, todo_clear
                parts = cmd_args.split(None, 1) if cmd_args else []
                sub = parts[0].lower() if parts else "list"
                if sub == "list" or not parts:
                    print(todo_list())
                elif sub == "done":
                    if len(parts) > 1:
                        try:
                            print(todo_done(int(parts[1])))
                        except ValueError:
                            print("Usage: hail todo done <id>")
                    else:
                        print("Usage: hail todo done <id>")
                elif sub == "clear" or sub == "clr":
                    print(todo_clear())
                else:
                    print(todo_add(cmd_args))

            elif cmd == "random" or cmd == "rand":
                from hail.core.utilities import random_gen
                print(random_gen(cmd_args))

            elif cmd == "watch":
                from hail.core.utilities import watch_folder
                target = cmd_args.strip() or "."
                print(watch_folder(target))

            elif cmd == "convert":
                from hail.core.utilities import convert
                print(convert(cmd_args))

            elif cmd == "encode":
                from hail.core.utilities import encode_decode
                print(encode_decode(cmd_args))

            elif cmd == "decode":
                from hail.core.utilities import encode_decode
                print(encode_decode(cmd_args))

            elif cmd == "json":
                from hail.core.utilities import json_tool
                if not cmd_args:
                    print("Usage: hail json <file.json> or hail json validate <file.json>")
                    return
                print(json_tool(cmd_args))

            elif cmd == "csv":
                from hail.core.utilities import csv_view
                if not cmd_args:
                    print("Usage: hail csv <file.csv> [rows]")
                    return
                print(csv_view(cmd_args))

            elif cmd == "serve":
                from hail.core.utilities import serve_files
                print(serve_files(cmd_args))

            elif cmd == "ports":
                from hail.core.utilities import show_ports
                print(show_ports())

            elif cmd == "compare" or cmd == "cmp":
                from hail.core.utilities import compare_files
                parts = cmd_args.split() if cmd_args else []
                if len(parts) < 2:
                    print("Usage: hail compare <file1> <file2>")
                    return
                print(compare_files(parts[0], parts[1]))

            elif cmd == "count" or cmd == "wc":
                from hail.core.utilities import count_file
                if not cmd_args:
                    print("Usage: hail count <file>")
                    return
                print(count_file(cmd_args.strip()))

            elif cmd == "date":
                from hail.core.utilities import date_tool
                print(date_tool(cmd_args))

            elif cmd == "extract":
                from hail.core.utilities import extract_patterns
                parts = cmd_args.split(None, 1) if cmd_args else []
                if not parts:
                    print("Usage: hail extract <file> [email|url|ip|all]")
                    return
                ptype = parts[1] if len(parts) > 1 else "all"
                print(extract_patterns(parts[0], ptype))

            elif cmd == "battery" or cmd == "bat":
                from hail.core.utilities import battery_status
                print(battery_status())

            elif cmd == "lorem":
                from hail.core.utilities import lorem
                print(lorem(cmd_args))

            elif cmd == "color":
                from hail.core.utilities import color_convert
                print(color_convert(cmd_args))

            elif cmd == "cheat":
                from hail.core.utilities import cheat
                print(cheat(cmd_args))

            elif cmd == "benchmark" or cmd == "bench":
                from hail.core.utilities import benchmark
                print(benchmark())

            elif cmd == "speedtest":
                from hail.core.utilities import speedtest
                print(speedtest())

            elif cmd == "wifi":
                from hail.core.utilities import wifi_info
                print(wifi_info())

            elif cmd == "clipboard" or cmd == "clip":
                from hail.core.utilities import clipboard
                print(clipboard(cmd_args))

            elif cmd == "age":
                from hail.core.utilities import file_age
                if not cmd_args:
                    print("Usage: hail age <file>")
                    return
                print(file_age(cmd_args.strip()))

            elif cmd == "string" or cmd == "str":
                from hail.core.utilities import string_tool
                print(string_tool(cmd_args))

            # ── ORGANIZE (alias for clean) ───────────────────

            elif cmd == "organize":
                target = cmd_args or "downloads"
                result = node.os_control.clean(target)
                if result.files_moved:
                    print(f"Organized {result.files_moved} files into {len(result.categories_used)} folders")
                elif result.errors:
                    for e in result.errors:
                        print(f"Error: {e}")
                else:
                    print("Already clean!")

            else:
                # Unknown command -- go interactive
                from hail.ui.terminal import TerminalUI
                ui = TerminalUI(node)
                await ui.run()
            return

        # No command -- interactive mode
        from hail.ui.terminal import TerminalUI
        ui = TerminalUI(node)
        await ui.run()

    except KeyboardInterrupt:
        pass
    finally:
        await node.stop()


def entry():
    """Console script entry point."""
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    entry()
