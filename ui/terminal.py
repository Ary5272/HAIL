"""
Terminal UI -- The face of HAIL.

Designed for normal humans, not engineers.
Every command does something real and shows clear feedback.
"""

from __future__ import annotations

import asyncio
import time
from typing import Optional, TYPE_CHECKING

from hail.core.live_log import LiveLog

if TYPE_CHECKING:
    from hail.core.node import Node


# ANSI color codes
class C:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"


BANNER = f"""{C.CYAN}{C.BOLD}\
  _  _   _   ___ _
 | || | /_\\ |_ _| |
 | __ |/ _ \\ | || |__
 |_||_/_/ \\_\\___|____|{C.RESET}
 {C.DIM}AI that actually does things on your computer{C.RESET}
"""

HELP_TEXT = f"""
{C.BOLD}What can HAIL do?{C.RESET}

{C.BOLD} Build & Code{C.RESET}
 {C.GREEN}{C.BOLD}build{C.RESET} {C.GREEN}<description>{C.RESET}    Build a complete project from scratch
 {C.GREEN}{C.BOLD}code{C.RESET} {C.GREEN}<description>{C.RESET}     Write and run a single script
 {C.GREEN}{C.BOLD}run{C.RESET} {C.GREEN}<file or task>{C.RESET}     Execute a file (auto-fixes errors)
 {C.GREEN}{C.BOLD}fix{C.RESET} {C.GREEN}<file.py>{C.RESET}          Debug and fix a broken Python file
 {C.GREEN}{C.BOLD}explain{C.RESET} {C.GREEN}<file>{C.RESET}          Explain what a code file does
 {C.GREEN}{C.BOLD}format{C.RESET} {C.GREEN}<file.py>{C.RESET}        Format a Python file
 {C.GREEN}{C.BOLD}project{C.RESET} {C.GREEN}<name> [tmpl]{C.RESET}   Create project from template
 {C.GREEN}{C.BOLD}imports{C.RESET} {C.GREEN}<file.py>{C.RESET}       Check for missing imports

{C.BOLD} File & Storage{C.RESET}
 {C.CYAN}{C.BOLD}clean{C.RESET}                   Organize your Downloads folder
 {C.CYAN}{C.BOLD}clean --deep{C.RESET}             Clean system junk (temp, caches)
 {C.CYAN}{C.BOLD}tree{C.RESET} {C.CYAN}[path]{C.RESET}              Directory tree viewer
 {C.CYAN}{C.BOLD}size{C.RESET} {C.CYAN}[path]{C.RESET}              Find largest files
 {C.CYAN}{C.BOLD}duplicates{C.RESET} {C.CYAN}[path]{C.RESET}        Find duplicate files
 {C.CYAN}{C.BOLD}rename{C.RESET} {C.CYAN}<dir> <p> <r>{C.RESET}    Bulk rename files
 {C.CYAN}{C.BOLD}diff{C.RESET} {C.CYAN}<dir1> <dir2>{C.RESET}      Compare two folders
 {C.CYAN}{C.BOLD}zip{C.RESET} / {C.CYAN}{C.BOLD}unzip{C.RESET}              Compress / extract files
 {C.CYAN}{C.BOLD}search{C.RESET} {C.CYAN}<query> [path]{C.RESET}    Search text inside files
 {C.CYAN}{C.BOLD}hash{C.RESET} {C.CYAN}<file>{C.RESET}              File checksum

{C.BOLD} System & Performance{C.RESET}
 {C.YELLOW}{C.BOLD}analyze{C.RESET}                 System performance check
 {C.YELLOW}{C.BOLD}diagnose{C.RESET}                Why is my system slow?
 {C.YELLOW}{C.BOLD}processes{C.RESET} {C.YELLOW}[--ram]{C.RESET}      View running processes
 {C.YELLOW}{C.BOLD}kill{C.RESET} {C.YELLOW}<name|pid>{C.RESET}       Kill a process
 {C.YELLOW}{C.BOLD}disk{C.RESET} {C.YELLOW}[path]{C.RESET}            Disk usage breakdown
 {C.YELLOW}{C.BOLD}startup{C.RESET}                 View startup programs
 {C.YELLOW}{C.BOLD}env{C.RESET} {C.YELLOW}[filter]{C.RESET}           Environment variables
 {C.YELLOW}{C.BOLD}path{C.RESET}                    Show PATH entries

{C.BOLD} Network{C.RESET}
 {C.BLUE}{C.BOLD}ping{C.RESET} {C.BLUE}[host]{C.RESET}              Test connectivity
 {C.BLUE}{C.BOLD}ip{C.RESET}                      Show local + public IP
 {C.BLUE}{C.BOLD}website{C.RESET} {C.BLUE}<url>{C.RESET}            Check if site is up
 {C.BLUE}{C.BOLD}download{C.RESET} {C.BLUE}<url>{C.RESET}           Download a file

{C.BOLD} Utilities{C.RESET}
 {C.MAGENTA}{C.BOLD}calc{C.RESET} {C.MAGENTA}<expr>{C.RESET}             Calculator (math, trig, etc.)
 {C.MAGENTA}{C.BOLD}timer{C.RESET} {C.MAGENTA}[start|stop|N]{C.RESET}  Timer / countdown
 {C.MAGENTA}{C.BOLD}note{C.RESET} {C.MAGENTA}[text]{C.RESET}             Quick notes
 {C.MAGENTA}{C.BOLD}todo{C.RESET} {C.MAGENTA}[task]{C.RESET}             Todo list
 {C.MAGENTA}{C.BOLD}random{C.RESET} {C.MAGENTA}[type]{C.RESET}           Random generator
 {C.MAGENTA}{C.BOLD}watch{C.RESET} {C.MAGENTA}[path]{C.RESET}            Watch folder for changes
 {C.MAGENTA}{C.BOLD}convert{C.RESET} {C.MAGENTA}<val> <u> to <u>{C.RESET} Unit converter
 {C.MAGENTA}{C.BOLD}date{C.RESET} {C.MAGENTA}[query]{C.RESET}            Date/time tool
 {C.MAGENTA}{C.BOLD}lorem{C.RESET} {C.MAGENTA}[N] [words|p]{C.RESET}   Lorem ipsum generator
 {C.MAGENTA}{C.BOLD}color{C.RESET} {C.MAGENTA}<hex|rgb>{C.RESET}         Color converter
 {C.MAGENTA}{C.BOLD}string{C.RESET} {C.MAGENTA}<op> <text>{C.RESET}      String tools (upper/slug/etc)
 {C.MAGENTA}{C.BOLD}cheat{C.RESET} {C.MAGENTA}<topic>{C.RESET}           Quick reference sheets
 {C.MAGENTA}{C.BOLD}clipboard{C.RESET} {C.MAGENTA}[text]{C.RESET}        Show/set clipboard

{C.BOLD} Dev & Data Tools{C.RESET}
 {C.GREEN}{C.BOLD}packages{C.RESET} {C.GREEN}[query]{C.RESET}        List installed Python packages
 {C.GREEN}{C.BOLD}pyenv{C.RESET}                   Python environment info
 {C.GREEN}{C.BOLD}json{C.RESET} {C.GREEN}<file>{C.RESET}             Pretty print / validate JSON
 {C.GREEN}{C.BOLD}csv{C.RESET} {C.GREEN}<file> [rows]{C.RESET}       Quick CSV viewer
 {C.GREEN}{C.BOLD}encode{C.RESET}/{C.GREEN}{C.BOLD}decode{C.RESET} {C.GREEN}<fmt> <t>{C.RESET} Base64/URL/hex
 {C.GREEN}{C.BOLD}count{C.RESET} {C.GREEN}<file>{C.RESET}             Lines/words/chars (like wc)
 {C.GREEN}{C.BOLD}compare{C.RESET} {C.GREEN}<f1> <f2>{C.RESET}       Compare two files
 {C.GREEN}{C.BOLD}extract{C.RESET} {C.GREEN}<file>{C.RESET}           Extract emails/URLs/IPs
 {C.GREEN}{C.BOLD}serve{C.RESET} {C.GREEN}[port] [dir]{C.RESET}      HTTP file server
 {C.GREEN}{C.BOLD}ports{C.RESET}                   Show listening ports
 {C.GREEN}{C.BOLD}age{C.RESET} {C.GREEN}<file>{C.RESET}               How old is a file
 {C.GREEN}{C.BOLD}benchmark{C.RESET}               CPU/memory/disk benchmark
 {C.GREEN}{C.BOLD}speedtest{C.RESET}               Internet speed test
 {C.GREEN}{C.BOLD}wifi{C.RESET}                    WiFi connection info
 {C.GREEN}{C.BOLD}battery{C.RESET}                 Battery status

{C.BOLD} Intelligence{C.RESET}
 {C.MAGENTA}{C.BOLD}goal{C.RESET} {C.MAGENTA}<description>{C.RESET}    Break a big goal into steps and execute
 {C.MAGENTA}{C.BOLD}evolve{C.RESET}                  Self-improve from past experience
 {C.MAGENTA}{C.BOLD}pipeline{C.RESET} {C.MAGENTA}<task>{C.RESET}        Multi-agent pipeline

{C.BOLD} History & Learning{C.RESET}
 {C.YELLOW}{C.BOLD}history{C.RESET}                 View past task executions
 {C.YELLOW}{C.BOLD}replay{C.RESET} {C.YELLOW}<id>{C.RESET}            Re-run a past task
 {C.YELLOW}{C.BOLD}skills{C.RESET} / {C.YELLOW}{C.BOLD}strategies{C.RESET}   Learned patterns

{C.BOLD} Other{C.RESET}
 {C.DIM}open <app>{C.RESET}  {C.DIM}find <q>{C.RESET}  {C.DIM}demo <name>{C.RESET}  {C.DIM}ask <question>{C.RESET}
 {C.DIM}status{C.RESET}  {C.DIM}log{C.RESET}  {C.DIM}help{C.RESET}  {C.DIM}exit{C.RESET}
"""


class TerminalUI:
    """Interactive terminal interface -- user-focused and simple."""

    def __init__(self, node: "Node"):
        self.node = node
        self._running = False
        self._log = LiveLog.get()

    async def run(self):
        """Main REPL loop."""
        self._running = True
        self._safe_print(BANNER)
        self._print_status_line()
        self._safe_print(f"\n  Type {C.GREEN}help{C.RESET} for commands, or just describe what you need.\n")

        while self._running:
            try:
                prompt = f"{C.CYAN}hail{C.RESET} {C.DIM}>{C.RESET} "
                user_input = await asyncio.get_event_loop().run_in_executor(
                    None, lambda: input(prompt)
                )
                user_input = user_input.strip()
                if not user_input:
                    continue
                await self._handle_input(user_input)
            except (EOFError, KeyboardInterrupt):
                self._safe_print(f"\n{C.YELLOW}Shutting down...{C.RESET}")
                self._running = False
            except Exception as e:
                self._safe_print(f"{C.RED}Error: {e}{C.RESET}")

    def _safe_print(self, text: str):
        try:
            print(text, flush=True)
        except UnicodeEncodeError:
            safe = text.encode("ascii", errors="replace").decode("ascii")
            print(safe, flush=True)

    def _print_status_line(self):
        profile = self.node.profile
        gpu_str = ""
        if profile.gpu_available and profile.gpus:
            gpu_str = f" | GPU: {profile.gpus[0].name}"
        engine = self.node.intelligence if self.node._intelligence else None
        model_str = engine.current_model if engine and engine.is_model_loaded else "none"

        self._safe_print(
            f"  {C.DIM}Tier:{C.RESET} {C.BOLD}{profile.tier.name}{C.RESET}"
            f" | {C.DIM}RAM:{C.RESET} {profile.ram_available_mb}MB free"
            f" | {C.DIM}CPU:{C.RESET} {profile.cpu_cores_logical}T"
            f"{gpu_str}"
            f" | {C.DIM}Model:{C.RESET} {model_str}"
        )

    async def _handle_input(self, text: str):
        parts = text.split(maxsplit=1)
        cmd = parts[0].lower()
        args = parts[1] if len(parts) > 1 else ""

        # Primary user commands
        dispatch = {
            # Build & Code
            "build": self._cmd_build,
            "code": self._cmd_code,
            "run": self._cmd_run,
            "fix": self._cmd_fix,
            "explain": self._cmd_explain,
            "format": self._cmd_format, "fmt": self._cmd_format,
            "project": self._cmd_project,
            "imports": self._cmd_imports,
            # File & Storage
            "clean": self._cmd_clean, "organize": self._cmd_clean,
            "tree": self._cmd_tree,
            "size": self._cmd_size,
            "duplicates": self._cmd_duplicates, "dupes": self._cmd_duplicates,
            "rename": self._cmd_rename,
            "diff": self._cmd_diff,
            "zip": self._cmd_zip,
            "unzip": self._cmd_unzip,
            "search": self._cmd_search,
            "hash": self._cmd_hash,
            # OS Control
            "open": self._cmd_open,
            "find": self._cmd_find,
            "info": self._cmd_info,
            # System & Performance
            "analyze": self._cmd_analyze,
            "diagnose": self._cmd_diagnose,
            "processes": self._cmd_processes, "procs": self._cmd_processes, "ps": self._cmd_processes,
            "kill": self._cmd_kill,
            "disk": self._cmd_disk,
            "startup": self._cmd_startup,
            "env": self._cmd_env,
            "path": self._cmd_path,
            # Network
            "ping": self._cmd_ping,
            "ip": self._cmd_ip,
            "website": self._cmd_website, "check": self._cmd_website,
            "download": self._cmd_download, "dl": self._cmd_download,
            # Utilities
            "calc": self._cmd_calc,
            "timer": self._cmd_timer,
            "note": self._cmd_note,
            "todo": self._cmd_todo,
            "random": self._cmd_random, "rand": self._cmd_random,
            "watch": self._cmd_watch,
            # Dev Tools
            "packages": self._cmd_packages, "pkgs": self._cmd_packages,
            "pyenv": self._cmd_pyenv,
            # New tools
            "convert": self._cmd_convert,
            "encode": self._cmd_encode,
            "decode": self._cmd_decode,
            "json": self._cmd_json,
            "csv": self._cmd_csv,
            "serve": self._cmd_serve,
            "ports": self._cmd_ports,
            "compare": self._cmd_compare, "cmp": self._cmd_compare,
            "count": self._cmd_count, "wc": self._cmd_count,
            "date": self._cmd_date,
            "extract": self._cmd_extract,
            "battery": self._cmd_battery, "bat": self._cmd_battery,
            "lorem": self._cmd_lorem,
            "color": self._cmd_color,
            "cheat": self._cmd_cheat,
            "benchmark": self._cmd_benchmark, "bench": self._cmd_benchmark,
            "speedtest": self._cmd_speedtest,
            "wifi": self._cmd_wifi,
            "clipboard": self._cmd_clipboard, "clip": self._cmd_clipboard,
            "age": self._cmd_age,
            "string": self._cmd_string, "str": self._cmd_string,
            # Demos
            "demo": self._cmd_demo,
            # Intelligence
            "goal": self._cmd_goal,
            "evolve": self._cmd_evolve,
            "pipeline": self._cmd_pipeline,
            # History & Learning
            "history": self._cmd_history,
            "replay": self._cmd_replay,
            "strategies": self._cmd_strategies,
            # AI
            "ask": self._cmd_ask,
            # System (available but not prominent)
            "status": self._cmd_status,
            "model": self._cmd_model,
            "memory": self._cmd_memory,
            "skills": self._cmd_skills,
            "log": self._cmd_log,
            "plugins": self._cmd_plugins,
            "permissions": self._cmd_permissions,
            # Meta
            "help": self._cmd_help,
            "exit": self._cmd_exit,
            "quit": self._cmd_exit,
        }

        handler = dispatch.get(cmd)
        if handler:
            await handler(args)
        else:
            # Treat unknown input as a question to the AI
            await self._cmd_ask(text)

    # ── Primary Commands ───────────────────────────────────

    async def _cmd_build(self, args: str):
        if not args:
            self._safe_print(f"  {C.BOLD}What do you want to build?{C.RESET}")
            self._safe_print(f"  Example: {C.GREEN}build a password generator with GUI{C.RESET}")
            self._safe_print(f"  Example: {C.GREEN}build a web scraper for news headlines{C.RESET}")
            self._safe_print(f"  Example: {C.GREEN}build a todo app with file storage{C.RESET}")
            return
        from hail.agents.base import TaskGoal
        result = await self.node.agents.execute_goal(
            TaskGoal(description=args, max_retries=5)
        )
        self._safe_print(f"\n{result}\n")

    async def _cmd_code(self, args: str):
        if not args:
            self._safe_print(f"  {C.BOLD}What should I code?{C.RESET}")
            self._safe_print(f"  Example: {C.GREEN}code a fibonacci calculator{C.RESET}")
            return
        from hail.agents.base import TaskGoal
        result = await self.node.agents.execute_goal(TaskGoal(description=args))
        self._safe_print(f"\n{result}\n")

    async def _cmd_run(self, args: str):
        if not args:
            self._safe_print(f"  {C.BOLD}What should I run?{C.RESET}")
            self._safe_print(f"  Example: {C.GREEN}run script.py{C.RESET}")
            self._safe_print(f"  Example: {C.GREEN}run my_project/main.py{C.RESET}")
            return
        result = self.node.os_control.run_task(args.strip(), self.node)
        self._safe_print(f"\n{result}\n")

    async def _cmd_fix(self, args: str):
        if not args:
            self._safe_print(f"  {C.BOLD}Which file should I fix?{C.RESET}")
            self._safe_print(f"  Example: {C.GREEN}fix script.py{C.RESET}")
            return
        result = self.node.os_control.fix_file(args.strip(), self.node)
        self._safe_print(f"\n{result}\n")

    async def _cmd_explain(self, args: str):
        if not args:
            self._safe_print(f"  {C.BOLD}Which file should I explain?{C.RESET}")
            self._safe_print(f"  Example: {C.GREEN}explain main.py{C.RESET}")
            return
        result = self.node.os_control.explain(args.strip(), self.node)
        self._safe_print(f"\n{result}\n")

    # ── OS Control ─────────────────────────────────────────

    async def _cmd_clean(self, args: str):
        if "--deep" in args:
            from hail.core.utilities import deep_clean
            apply = "--apply" in args
            self._safe_print(deep_clean(dry_run=not apply))
            return
        target = args.strip() or "downloads"
        result = self.node.os_control.clean(target)
        if result.errors:
            for e in result.errors:
                self._safe_print(f"  {C.RED}{e}{C.RESET}")
        elif result.files_moved == 0:
            self._safe_print(f"  Already clean! No files to organize.")
        else:
            self._safe_print(
                f"\n  {C.GREEN}Done!{C.RESET} Moved {result.files_moved} files "
                f"into {len(result.categories_used)} folders: {', '.join(result.categories_used)}"
            )
            if result.files_skipped:
                self._safe_print(f"  {C.DIM}({result.files_skipped} files without category skipped){C.RESET}")

    async def _cmd_open(self, args: str):
        if not args:
            self._safe_print(f"  {C.BOLD}What should I open?{C.RESET}")
            self._safe_print(f"  Example: {C.GREEN}open chrome{C.RESET}, {C.GREEN}open notepad{C.RESET}, {C.GREEN}open calculator{C.RESET}")
            return
        result = self.node.os_control.open_app(args)
        self._safe_print(f"  {result}")

    async def _cmd_analyze(self, _: str = ""):
        result = self.node.os_control.analyze()
        self._safe_print(f"\n{C.BOLD}  System Analysis{C.RESET}")
        self._safe_print(f"  {'='*40}")
        self._safe_print(f"  CPU:      {result.cpu_percent}% ({result.cpu_cores} threads @ {result.cpu_freq_mhz:.0f}MHz)")
        self._safe_print(f"  RAM:      {result.ram_used_gb}/{result.ram_total_gb} GB ({result.ram_percent}%)")
        self._safe_print(f"  Disk:     {result.disk_used_gb}/{result.disk_total_gb} GB ({result.disk_percent}%)")
        self._safe_print(f"  Network:  {'Up' if result.network_up else 'Down'}")
        self._safe_print(f"  Uptime:   {result.uptime_hours}h (boot: {result.boot_time})")
        self._safe_print(f"  Temp:     {result.temp_files_mb:.0f} MB")

        if result.warnings:
            self._safe_print(f"\n  {C.BOLD}Warnings:{C.RESET}")
            for w in result.warnings:
                self._safe_print(f"  {C.YELLOW}  ! {w}{C.RESET}")

        if result.top_processes:
            self._safe_print(f"\n  {C.BOLD}Top CPU processes:{C.RESET}")
            for p in result.top_processes[:5]:
                self._safe_print(f"    {p['name']:25s} CPU={p['cpu']:5.1f}%  RAM={p['ram_mb']:.0f}MB")

        if result.top_ram_processes:
            self._safe_print(f"\n  {C.BOLD}Top RAM processes:{C.RESET}")
            for p in result.top_ram_processes[:5]:
                self._safe_print(f"    {p['name']:25s} RAM={p['ram_mb']:.0f}MB  CPU={p['cpu']:5.1f}%")
        self._safe_print("")

    async def _cmd_find(self, args: str):
        if not args:
            self._safe_print(f"  {C.BOLD}What are you looking for?{C.RESET}")
            self._safe_print(f"  Example: {C.GREEN}find report.pdf{C.RESET}")
            self._safe_print(f"  Example: {C.GREEN}find TODO in src/{C.RESET}")
            return

        search_dir = "."
        content_search = False
        if " in " in args:
            parts = args.rsplit(" in ", 1)
            query = parts[0].strip()
            search_dir = parts[1].strip()
            content_search = True
        else:
            query = args.strip()

        results = self.node.os_control.find(query, search_dir, content_search)
        if not results:
            self._safe_print(f"  No matches for '{query}'")
            return

        self._safe_print(f"\n  Found {len(results)} matches:")
        for r in results[:30]:
            if r["match"] == "filename":
                self._safe_print(f"  {C.GREEN}{r['path']}{C.RESET}  ({r['size']:,} bytes)")
            else:
                self._safe_print(f"  {C.BLUE}{r['path']}{C.RESET}:{r.get('line','')}  {C.DIM}{r.get('context','')}{C.RESET}")
        if len(results) > 30:
            self._safe_print(f"  {C.DIM}... and {len(results)-30} more{C.RESET}")
        self._safe_print("")

    async def _cmd_info(self, args: str):
        if not args:
            self._safe_print("Usage: info <path>")
            return
        result = self.node.os_control.info(args.strip())
        self._safe_print(f"\n{result}\n")

    # ── File & Storage ────────────────────────────────────

    async def _cmd_tree(self, args: str):
        from hail.core.utilities import tree
        self._safe_print(tree(args.strip() or "."))

    async def _cmd_size(self, args: str):
        from hail.core.utilities import find_largest
        self._safe_print(find_largest(args.strip() or "."))

    async def _cmd_duplicates(self, args: str):
        from hail.core.utilities import find_duplicates
        self._safe_print(f"{C.DIM}  Scanning for duplicates...{C.RESET}")
        self._safe_print(find_duplicates(args.strip() or "."))

    async def _cmd_rename(self, args: str):
        from hail.core.utilities import bulk_rename
        parts = args.split(None, 2) if args else []
        if len(parts) < 3:
            self._safe_print("Usage: rename <directory> <pattern> <replacement> [--apply]")
            return
        dry = "--apply" not in args
        rep = parts[2].replace("--apply", "").strip()
        self._safe_print(bulk_rename(parts[0], parts[1], rep, dry_run=dry))

    async def _cmd_diff(self, args: str):
        from hail.core.utilities import diff_folders
        parts = args.split() if args else []
        if len(parts) < 2:
            self._safe_print("Usage: diff <folder1> <folder2>")
            return
        self._safe_print(diff_folders(parts[0], parts[1]))

    async def _cmd_zip(self, args: str):
        from hail.core.utilities import zip_files
        if not args:
            self._safe_print("Usage: zip <file_or_folder> [output.zip]")
            return
        parts = args.split(None, 1)
        output = parts[1] if len(parts) > 1 else None
        self._safe_print(zip_files(parts[0], output))

    async def _cmd_unzip(self, args: str):
        from hail.core.utilities import unzip_file
        if not args:
            self._safe_print("Usage: unzip <file.zip> [destination]")
            return
        parts = args.split(None, 1)
        dest = parts[1] if len(parts) > 1 else None
        self._safe_print(unzip_file(parts[0], dest))

    async def _cmd_search(self, args: str):
        from hail.core.utilities import text_search
        if not args:
            self._safe_print("Usage: search <query> [path]")
            return
        parts = args.split(None, 1)
        query = parts[0]
        path = parts[1] if len(parts) > 1 else "."
        self._safe_print(text_search(query, path))

    async def _cmd_hash(self, args: str):
        from hail.core.utilities import file_hash
        if not args:
            self._safe_print("Usage: hash <file> [md5|sha1|sha256]")
            return
        parts = args.split()
        algo = parts[1] if len(parts) > 1 else "sha256"
        self._safe_print(file_hash(parts[0], algo))

    # ── System & Performance ──────────────────────────────

    async def _cmd_diagnose(self, _: str = ""):
        from hail.core.utilities import diagnose
        self._safe_print(f"{C.DIM}  Running diagnostics...{C.RESET}")
        self._safe_print(diagnose())

    async def _cmd_processes(self, args: str = ""):
        from hail.core.utilities import list_processes
        sort_by = "ram" if "--ram" in args else "cpu"
        count = 15
        for part in args.split():
            try:
                count = int(part)
            except ValueError:
                pass
        self._safe_print(list_processes(sort_by, count))

    async def _cmd_kill(self, args: str):
        from hail.core.utilities import kill_process
        if not args:
            self._safe_print("Usage: kill <process-name or PID>")
            return
        self._safe_print(kill_process(args.strip()))

    async def _cmd_disk(self, args: str = ""):
        from hail.core.utilities import disk_usage_breakdown
        self._safe_print(disk_usage_breakdown(args.strip() or "."))

    async def _cmd_startup(self, _: str = ""):
        from hail.core.utilities import list_startup_programs
        self._safe_print(list_startup_programs())

    async def _cmd_env(self, args: str = ""):
        from hail.core.utilities import show_env_vars
        self._safe_print(show_env_vars(args.strip()))

    async def _cmd_path(self, _: str = ""):
        from hail.core.utilities import show_path
        self._safe_print(show_path())

    # ── Network ───────────────────────────────────────────

    async def _cmd_ping(self, args: str = ""):
        from hail.core.utilities import ping_test
        host = args.strip() or "8.8.8.8"
        self._safe_print(ping_test(host))

    async def _cmd_ip(self, _: str = ""):
        from hail.core.utilities import show_ip
        self._safe_print(show_ip())

    async def _cmd_website(self, args: str):
        from hail.core.utilities import check_website
        if not args:
            self._safe_print("Usage: website <url>")
            return
        self._safe_print(check_website(args.strip()))

    async def _cmd_download(self, args: str):
        from hail.core.utilities import download_file
        if not args:
            self._safe_print("Usage: download <url> [destination]")
            return
        parts = args.split(None, 1)
        dest = parts[1] if len(parts) > 1 else None
        self._safe_print(download_file(parts[0], dest))

    # ── Utilities ─────────────────────────────────────────

    async def _cmd_calc(self, args: str):
        from hail.core.utilities import calc
        if not args:
            self._safe_print(f"Usage: calc <expression>")
            self._safe_print(f"  Examples: 2+2, sqrt(144), sin(pi/4), 2^10")
            return
        self._safe_print(f"  {C.BOLD}= {calc(args)}{C.RESET}")

    async def _cmd_timer(self, args: str = ""):
        from hail.core.utilities import timer_start, timer_stop, countdown
        sub = args.strip().lower()
        if sub == "start":
            self._safe_print(f"  {timer_start()}")
        elif sub == "stop":
            self._safe_print(f"  {timer_stop()}")
        elif sub.isdigit():
            countdown(int(sub))
        else:
            self._safe_print("Usage: timer [start|stop|<seconds>]")

    async def _cmd_note(self, args: str = ""):
        from hail.core.utilities import note_add, note_list, note_delete
        parts = args.split(None, 1) if args else []
        sub = parts[0].lower() if parts else "list"
        if sub == "list" or not parts:
            self._safe_print(note_list())
        elif sub in ("del", "delete", "rm"):
            if len(parts) > 1:
                try:
                    self._safe_print(note_delete(int(parts[1])))
                except ValueError:
                    self._safe_print("Usage: note del <id>")
            else:
                self._safe_print("Usage: note del <id>")
        else:
            self._safe_print(note_add(args))

    async def _cmd_todo(self, args: str = ""):
        from hail.core.utilities import todo_add, todo_list, todo_done, todo_clear
        parts = args.split(None, 1) if args else []
        sub = parts[0].lower() if parts else "list"
        if sub == "list" or not parts:
            self._safe_print(todo_list())
        elif sub == "done":
            if len(parts) > 1:
                try:
                    self._safe_print(todo_done(int(parts[1])))
                except ValueError:
                    self._safe_print("Usage: todo done <id>")
            else:
                self._safe_print("Usage: todo done <id>")
        elif sub in ("clear", "clr"):
            self._safe_print(todo_clear())
        else:
            self._safe_print(todo_add(args))

    async def _cmd_random(self, args: str = ""):
        from hail.core.utilities import random_gen
        self._safe_print(random_gen(args))

    async def _cmd_watch(self, args: str = ""):
        from hail.core.utilities import watch_folder
        target = args.strip() or "."
        self._safe_print(watch_folder(target))

    # ── Dev Tools ─────────────────────────────────────────

    async def _cmd_format(self, args: str):
        from hail.core.utilities import format_code
        if not args:
            self._safe_print("Usage: format <file.py>")
            return
        self._safe_print(format_code(args.strip()))

    async def _cmd_project(self, args: str = ""):
        from hail.core.utilities import create_project, list_templates
        if not args:
            self._safe_print(list_templates())
            return
        parts = args.split()
        name = parts[0]
        template = parts[1] if len(parts) > 1 else "script"
        self._safe_print(create_project(name, template))

    async def _cmd_imports(self, args: str):
        from hail.core.utilities import check_imports
        if not args:
            self._safe_print("Usage: imports <file.py>")
            return
        self._safe_print(check_imports(args.strip()))

    async def _cmd_packages(self, args: str = ""):
        from hail.core.utilities import list_packages
        self._safe_print(list_packages(args.strip()))

    async def _cmd_pyenv(self, _: str = ""):
        from hail.core.utilities import check_env
        self._safe_print(check_env())

    # ── New Tools ─────────────────────────────────────────

    async def _cmd_convert(self, args: str = ""):
        from hail.core.utilities import convert
        self._safe_print(convert(args))

    async def _cmd_encode(self, args: str = ""):
        from hail.core.utilities import encode_decode
        self._safe_print(encode_decode(args))

    async def _cmd_decode(self, args: str = ""):
        from hail.core.utilities import encode_decode
        self._safe_print(encode_decode(args))

    async def _cmd_json(self, args: str = ""):
        from hail.core.utilities import json_tool
        if not args:
            self._safe_print("Usage: json <file.json> or json validate <file.json>")
            return
        self._safe_print(json_tool(args))

    async def _cmd_csv(self, args: str = ""):
        from hail.core.utilities import csv_view
        if not args:
            self._safe_print("Usage: csv <file.csv> [rows]")
            return
        self._safe_print(csv_view(args))

    async def _cmd_serve(self, args: str = ""):
        from hail.core.utilities import serve_files
        self._safe_print(serve_files(args))

    async def _cmd_ports(self, _: str = ""):
        from hail.core.utilities import show_ports
        self._safe_print(show_ports())

    async def _cmd_compare(self, args: str = ""):
        from hail.core.utilities import compare_files
        parts = args.split() if args else []
        if len(parts) < 2:
            self._safe_print("Usage: compare <file1> <file2>")
            return
        self._safe_print(compare_files(parts[0], parts[1]))

    async def _cmd_count(self, args: str = ""):
        from hail.core.utilities import count_file
        if not args:
            self._safe_print("Usage: count <file>")
            return
        self._safe_print(count_file(args.strip()))

    async def _cmd_date(self, args: str = ""):
        from hail.core.utilities import date_tool
        self._safe_print(date_tool(args))

    async def _cmd_extract(self, args: str = ""):
        from hail.core.utilities import extract_patterns
        parts = args.split(None, 1) if args else []
        if not parts:
            self._safe_print("Usage: extract <file> [email|url|ip|all]")
            return
        ptype = parts[1] if len(parts) > 1 else "all"
        self._safe_print(extract_patterns(parts[0], ptype))

    async def _cmd_battery(self, _: str = ""):
        from hail.core.utilities import battery_status
        self._safe_print(battery_status())

    async def _cmd_lorem(self, args: str = ""):
        from hail.core.utilities import lorem
        self._safe_print(lorem(args))

    async def _cmd_color(self, args: str = ""):
        from hail.core.utilities import color_convert
        self._safe_print(color_convert(args))

    async def _cmd_cheat(self, args: str = ""):
        from hail.core.utilities import cheat
        self._safe_print(cheat(args))

    async def _cmd_benchmark(self, _: str = ""):
        from hail.core.utilities import benchmark
        self._safe_print(benchmark())

    async def _cmd_speedtest(self, _: str = ""):
        from hail.core.utilities import speedtest
        self._safe_print(speedtest())

    async def _cmd_wifi(self, _: str = ""):
        from hail.core.utilities import wifi_info
        self._safe_print(wifi_info())

    async def _cmd_clipboard(self, args: str = ""):
        from hail.core.utilities import clipboard
        self._safe_print(clipboard(args))

    async def _cmd_age(self, args: str = ""):
        from hail.core.utilities import file_age
        if not args:
            self._safe_print("Usage: age <file>")
            return
        self._safe_print(file_age(args.strip()))

    async def _cmd_string(self, args: str = ""):
        from hail.core.utilities import string_tool
        self._safe_print(string_tool(args))

    # ── Demos ──────────────────────────────────────────────

    async def _cmd_demo(self, args: str):
        from hail.demos import run_demo, list_demos
        if not args:
            self._safe_print(f"\n{list_demos()}\n")
            return
        output = run_demo(args.strip())
        self._safe_print(f"\n{output}\n")

    # ── AI ─────────────────────────────────────────────────

    async def _cmd_ask(self, text: str):
        self._safe_print(f"{C.DIM}  Thinking...{C.RESET}")
        response = self.node.intelligence.generate(text)
        self._safe_print(f"\n{response}\n")
        self.node.memory.store(f"Q: {text}\nA: {response[:200]}", category="conversation")

    async def _cmd_model(self, args: str):
        subcmd = args.strip().lower()
        if subcmd == "load":
            self._safe_print(f"{C.YELLOW}  Loading best model for this hardware...{C.RESET}")
            self.node.intelligence.load_model()
            if self.node.intelligence.is_model_loaded:
                self._safe_print(f"{C.GREEN}  Loaded: {self.node.intelligence.current_model}{C.RESET}")
            else:
                self._safe_print(f"{C.YELLOW}  No model fits. Using rule-based fallback.{C.RESET}")
        elif subcmd == "status":
            eng = self.node.intelligence.status()
            self._safe_print(f"  Mode:   {eng['mode']}")
            self._safe_print(f"  Model:  {eng['current_model'] or 'none'}")
            self._safe_print(f"  Rules:  {eng['rule_engine_rules']} rules loaded")
        elif subcmd == "unload":
            self.node.intelligence._unload_model()
            self._safe_print(f"{C.GREEN}  Model unloaded.{C.RESET}")
        else:
            self._safe_print("Usage: model [load|status|unload]")

    # ── System (available but not prominent) ───────────────

    async def _cmd_status(self, _: str = ""):
        status = self.node.status()
        profile = self.node.profile
        self._safe_print(f"\n{C.BOLD}  System Status{C.RESET}")
        self._safe_print(f"  {'='*40}")
        self._safe_print(f"  Node:       {status['node_id']}")
        self._safe_print(f"  Tier:       {C.BOLD}{status['tier']}{C.RESET}")
        self._safe_print(f"  Uptime:     {status['uptime_seconds']}s")
        self._safe_print(f"  RAM:        {status['ram_used_percent']}% used ({profile.ram_available_mb}MB free)")
        self._safe_print(f"  CPU:        {status['cpu_percent']}%")
        self._safe_print(f"  GPU:        {'Yes' if status['gpu_available'] else 'No'}")
        sched = status['scheduler']
        self._safe_print(f"  Tasks:      {sched['active']} active, {sched['queued']} queued (max {sched['max_concurrent']})")
        if self.node._intelligence:
            eng = self.node.intelligence.status()
            self._safe_print(f"  Engine:     {eng['mode']}")
        if self.node._memory:
            ctx = self.node.memory.context
            lt = self.node.memory.longterm.stats()
            skills = self.node.memory.skills.list_all()
            self._safe_print(f"  Memory:     {ctx.token_count} ctx tokens, {lt['total_entries']} long-term, {len(skills)} skills")
        self._safe_print("")

    async def _cmd_memory(self, args: str):
        parts = args.strip().split(maxsplit=1)
        subcmd = parts[0].lower() if parts and parts[0] else "status"

        if subcmd == "status" or not subcmd:
            ctx = self.node.memory.context
            lt = self.node.memory.longterm.stats()
            skills = self.node.memory.skills.list_all()
            self._safe_print(f"\n{C.BOLD}  Memory{C.RESET}")
            self._safe_print(f"  Context:    {ctx.token_count} tokens")
            self._safe_print(f"  Long-term:  {lt['total_entries']} entries")
            self._safe_print(f"  Skills:     {len(skills)}")
        elif subcmd == "search":
            query = parts[1] if len(parts) > 1 else ""
            if not query:
                self._safe_print("Usage: memory search <query>")
                return
            results = self.node.memory.recall(query)
            if results:
                for r in results:
                    self._safe_print(f"  [{r['category']}] {r['text'][:100]}")
            else:
                self._safe_print("  No matches.")
        self._safe_print("")

    async def _cmd_skills(self, _: str = ""):
        skills = self.node.memory.skills.list_all()
        if not skills:
            self._safe_print("  No skills learned yet. Complete some tasks first!")
            return
        self._safe_print(f"\n{C.BOLD}  Learned Skills ({len(skills)}){C.RESET}")
        for s in skills[:20]:
            rel = f"{s.reliability:.0%}"
            uses = s.success_count + s.fail_count
            self._safe_print(f"  {C.GREEN}{s.name:30s}{C.RESET} reliability={rel}  uses={uses}  v{s.version}")
            self._safe_print(f"    {C.DIM}{s.description[:80]}{C.RESET}")
        self._safe_print("")

    async def _cmd_log(self, _: str = ""):
        entries = self._log.get_log(20)
        if not entries:
            self._safe_print("  No actions logged yet.")
            return
        self._safe_print(f"\n{C.BOLD}  Recent Actions{C.RESET}")
        for e in entries:
            ts = time.strftime("%H:%M:%S", time.localtime(e["timestamp"]))
            self._safe_print(f"  {C.DIM}{ts}{C.RESET} [{e['step']:5s}] {e['message']}")
        self._safe_print("")

    async def _cmd_plugins(self, _: str = ""):
        plugins = self.node.plugins.list_plugins()
        tools = self.node.plugins.list_tools()
        self._safe_print(f"\n{C.BOLD}  Plugins ({len(plugins)}){C.RESET}")
        for p in plugins:
            self._safe_print(f"    {C.GREEN}{p['name']}{C.RESET} v{p['version']} -- {p['description']} ({p['tools']} tools)")
        self._safe_print(f"\n{C.BOLD}  Tools ({len(tools)}){C.RESET}")
        for t in tools:
            perm = f" [{t['permission']}]" if t['permission'] else ""
            self._safe_print(f"    {C.CYAN}{t['name']:20s}{C.RESET} {t['description']}{perm}")
        self._safe_print("")

    async def _cmd_permissions(self, args: str = ""):
        if args.startswith("grant "):
            perm = args[6:].strip()
            self.node.safety.grant(perm)
            self._safe_print(f"{C.GREEN}  Granted: {perm}{C.RESET}")
        elif args.startswith("revoke "):
            perm = args[7:].strip()
            self.node.safety.revoke(perm)
            self._safe_print(f"{C.YELLOW}  Revoked: {perm}{C.RESET}")
        else:
            status = self.node.safety.status()
            self._safe_print(f"\n{C.BOLD}  Permissions{C.RESET}")
            for k, v in status.items():
                color = C.GREEN if v else C.RED
                self._safe_print(f"    {k:20s} {color}{v}{C.RESET}")
            self._safe_print(f"\n  Usage: permissions grant/revoke <shell|file_write|network>")

    # ── Intelligence Commands ──────────────────────────────

    async def _cmd_goal(self, args: str):
        if not args:
            self._safe_print(f"  {C.BOLD}What's your goal?{C.RESET}")
            self._safe_print(f"  Example: {C.GREEN}goal build a game and improve it 3 times{C.RESET}")
            self._safe_print(f"  Example: {C.GREEN}goal create a calculator then add history feature{C.RESET}")
            return
        result = await self.node.goals.execute_goal(args)
        self._safe_print(f"\n{result}\n")

    async def _cmd_evolve(self, _: str = ""):
        report = self.node.evolution.evolve()
        self._safe_print(f"\n{C.BOLD}  Evolution Report{C.RESET}")
        self._safe_print(f"  {'='*45}")
        self._safe_print(f"  Tasks analyzed:      {report.tasks_analyzed}")
        self._safe_print(f"  Successes:           {report.successes}")
        self._safe_print(f"  Failures:            {report.failures}")
        self._safe_print(f"  Performance score:   {report.performance_score:.0%}")
        self._safe_print(f"  New strategies:      {report.strategies_created}")
        self._safe_print(f"  Updated strategies:  {report.strategies_updated}")

        if report.patterns_found:
            self._safe_print(f"\n  {C.BOLD}Patterns:{C.RESET}")
            for p in report.patterns_found:
                self._safe_print(f"    {p}")

        if report.recommendations:
            self._safe_print(f"\n  {C.BOLD}Recommendations:{C.RESET}")
            for r in report.recommendations:
                self._safe_print(f"    {C.YELLOW}{r}{C.RESET}")
        self._safe_print("")

    async def _cmd_pipeline(self, args: str):
        if not args:
            self._safe_print(f"  {C.BOLD}What should the pipeline build?{C.RESET}")
            self._safe_print(f"  This uses 4 agents: Planner, Coder, Debugger, Critic")
            self._safe_print(f"  Example: {C.GREEN}pipeline a fibonacci calculator{C.RESET}")
            return
        from hail.agents.pipeline import AgentPipeline
        pipe = AgentPipeline(self.node)
        result = await pipe.execute(args)

        self._safe_print(f"\n{C.BOLD}  Pipeline Result{C.RESET}")
        self._safe_print(f"  Status:     {'SUCCESS' if result.success else 'FAILED'}")
        self._safe_print(f"  Rounds:     {result.iterations}")
        self._safe_print(f"  Model calls: {result.model_calls}")
        self._safe_print(f"  Rejections: {result.rejections}")
        self._safe_print(f"  Duration:   {result.duration:.1f}s")

        if result.pipeline_log:
            self._safe_print(f"\n  {C.BOLD}Pipeline Log:{C.RESET}")
            for entry in result.pipeline_log:
                self._safe_print(f"    {entry}")

        if result.output:
            self._safe_print(f"\n  {C.BOLD}Output:{C.RESET}")
            self._safe_print(f"  {result.output[:500]}")
        self._safe_print("")

    # ── History & Learning ─────────────────────────────────

    async def _cmd_history(self, args: str = ""):
        if args.strip() == "stats":
            stats = self.node.history.get_stats()
            self._safe_print(f"\n{C.BOLD}  Task History Stats{C.RESET}")
            self._safe_print(f"  Total tasks:   {stats['total']}")
            self._safe_print(f"  Successes:     {stats['successes']}")
            self._safe_print(f"  Failures:      {stats['failures']}")
            self._safe_print(f"  Success rate:  {stats['success_rate']:.0%}")
            self._safe_print(f"  Avg duration:  {stats['avg_duration']}s")
            if stats.get('commands'):
                self._safe_print(f"  Commands:      {stats['commands']}")
            self._safe_print("")
            return

        query = args.strip()
        if query:
            tasks = self.node.history.search(query)
        else:
            tasks = self.node.history.get_all(limit=15)

        if not tasks:
            self._safe_print("  No task history yet. Run some tasks first!")
            return

        self._safe_print(f"\n{C.BOLD}  Task History{C.RESET} (latest first)")
        for t in tasks:
            status = f"{C.GREEN}OK{C.RESET}" if t.success else f"{C.RED}FAIL{C.RESET}"
            self._safe_print(
                f"  {C.DIM}{t.short_id}{C.RESET} [{status}] {t.command:6s} {t.description[:50]:50s} {C.DIM}{t.age_str}{C.RESET}"
            )
        self._safe_print(f"\n  {C.DIM}Use 'replay <id>' to re-run a task, 'history stats' for statistics{C.RESET}\n")

    async def _cmd_replay(self, args: str):
        if not args:
            self._safe_print("Usage: replay <task-id>")
            self._safe_print("Use 'history' to see task IDs")
            return

        task = self.node.history.get_by_id(args.strip())
        if not task:
            self._safe_print(f"  Task '{args}' not found. Use 'history' to see IDs.")
            return

        self._safe_print(f"  Replaying: {task.description}")
        if task.command in ("build", "code", "coder", "builder"):
            from hail.agents.base import TaskGoal
            max_retries = 5 if task.command in ("build", "builder") else 3
            result = await self.node.agents.execute_goal(
                TaskGoal(description=task.description, max_retries=max_retries)
            )
            self._safe_print(f"\n{result}\n")
        elif task.command == "goal":
            result = await self.node.goals.execute_goal(task.description)
            self._safe_print(f"\n{result}\n")
        elif task.command == "run":
            result = self.node.os_control.run_task(task.description, self.node)
            self._safe_print(f"\n{result}\n")
        else:
            self._safe_print(f"  Cannot replay command type: {task.command}")

    async def _cmd_strategies(self, _: str = ""):
        strategies = self.node.evolution.list_strategies()
        if not strategies:
            self._safe_print("  No strategies learned yet. Run 'evolve' after completing some tasks!")
            return
        self._safe_print(f"\n{C.BOLD}  Learned Strategies ({len(strategies)}){C.RESET}")
        for s in strategies:
            eff = f"{s.effectiveness:.0%}"
            self._safe_print(
                f"  {C.GREEN}{s.name:30s}{C.RESET} [{s.category:8s}] effectiveness={eff}  applied={s.times_applied}x"
            )
            self._safe_print(f"    {C.DIM}{s.description[:80]}{C.RESET}")
        self._safe_print("")

    # ── Meta ───────────────────────────────────────────────

    async def _cmd_help(self, _: str = ""):
        self._safe_print(HELP_TEXT)

    async def _cmd_exit(self, _: str = ""):
        self._running = False
        await self.node.stop()
        self._safe_print(f"{C.GREEN}  HAIL stopped.{C.RESET}")
