# HAIL

**A powerful CLI tool with 60+ commands that actually work.**

No fluff. No fake features. Every command is real, tested, and fast.

## Install

```bash
pip install psutil
git clone https://github.com/Ary5272/HAIL.git
cd HAIL
pip install -e .
```

Now just type `hail` from anywhere.

## Quick Examples

```bash
hail calc "sqrt(144) + 2^10"     # = 1036
hail ping                        # Connected to 8.8.8.8: 12ms
hail todo Buy groceries          # Todo #1 added.
hail convert 100 f to c          # 100 Fahrenheit = 37.78 Celsius
hail diagnose                    # Tells you why your PC is slow
hail tree ~/Desktop              # Directory tree
hail cheat git                   # Git cheat sheet
hail project myapp game          # Creates a Pygame starter project
hail random password 20          # Generates a 20-char password
```

## All Commands

### Utilities
| Command | What it does |
|---|---|
| `hail calc <expr>` | Calculator (math, trig, `sqrt`, `sin`, `pi`, etc.) |
| `hail timer start/stop` | Stopwatch |
| `hail timer 30` | 30-second countdown |
| `hail note <text>` | Save a quick note |
| `hail note list` | View all notes |
| `hail todo <task>` | Add a todo |
| `hail todo done <id>` | Mark todo complete |
| `hail random coin` | Flip a coin |
| `hail random dice 3` | Roll 3 dice |
| `hail random password 16` | Generate password |
| `hail random uuid` | Generate UUID |
| `hail random color` | Random hex color |
| `hail convert 10 km to mi` | Unit converter (temp, distance, weight, data, time) |
| `hail date` | Current date/time in multiple formats |
| `hail date 5 days ago` | What date was 5 days ago |
| `hail color #ff5500` | Hex to RGB/HSL converter |
| `hail lorem 3 paragraphs` | Lorem ipsum generator |
| `hail string slug Hello World` | String tools (slug, camel, snake, upper, reverse) |
| `hail cheat git` | Cheat sheets (git, python, bash, docker, vim, regex) |
| `hail clipboard` | Show clipboard contents |
| `hail clipboard <text>` | Copy text to clipboard |

### File & Storage
| Command | What it does |
|---|---|
| `hail clean` | Organize Downloads by file type |
| `hail clean --deep` | Clean temp files and caches |
| `hail tree [path]` | Directory tree viewer |
| `hail size [path]` | Find largest files |
| `hail disk [path]` | Disk usage breakdown with bar chart |
| `hail duplicates [path]` | Find duplicate files |
| `hail rename <dir> <pat> <rep>` | Bulk rename files (regex) |
| `hail diff <dir1> <dir2>` | Compare two folders |
| `hail zip <path>` | Compress to zip |
| `hail unzip <file.zip>` | Extract archive |
| `hail search <query> [path]` | Search text inside files |
| `hail hash <file>` | File checksum (md5/sha1/sha256) |
| `hail age <file>` | How old is a file |
| `hail count <file>` | Lines/words/chars (like `wc`) |
| `hail compare <f1> <f2>` | Compare two files line by line |
| `hail watch [path]` | Watch folder for changes (live) |

### System & Performance
| Command | What it does |
|---|---|
| `hail analyze` | Full system check (CPU, RAM, disk, processes) |
| `hail diagnose` | Explains WHY your system is slow |
| `hail processes` | View running processes (sorted by CPU) |
| `hail processes --ram` | View running processes (sorted by RAM) |
| `hail kill <name or pid>` | Kill a process |
| `hail startup` | View startup programs |
| `hail env [filter]` | Show environment variables |
| `hail path` | Show PATH entries |
| `hail benchmark` | CPU/memory/disk benchmark |
| `hail battery` | Battery status |

### Network
| Command | What it does |
|---|---|
| `hail ping [host]` | Connectivity test |
| `hail ip` | Show local + public IP |
| `hail website <url>` | Check if a site is up |
| `hail download <url>` | Download a file |
| `hail speedtest` | Internet speed test |
| `hail wifi` | WiFi info (SSID, signal, etc.) |
| `hail serve [port] [dir]` | HTTP file server |
| `hail ports` | Show listening ports |

### Dev Tools
| Command | What it does |
|---|---|
| `hail fix <file.py>` | Auto-fix a broken Python file |
| `hail format <file.py>` | Format a Python file |
| `hail explain <file>` | Explain what a file does |
| `hail imports <file.py>` | Check for missing imports |
| `hail packages [query]` | List installed Python packages |
| `hail pyenv` | Python environment info |
| `hail json <file>` | Pretty print / validate JSON |
| `hail csv <file> [rows]` | Quick CSV viewer |
| `hail encode base64 <text>` | Base64 / URL / hex encode |
| `hail decode base64 <text>` | Base64 / URL / hex decode |
| `hail extract <file>` | Extract emails, URLs, IPs from a file |
| `hail project <name> [tmpl]` | Create project from template |

### Project Templates
```bash
hail project myapp script      # Python script with arg parsing
hail project myapp game        # Pygame starter
hail project myapp web         # Flask web app
hail project myapp cli         # CLI tool with subcommands
hail project myapp api         # FastAPI REST API
hail project myapp automation  # File watcher/organizer
hail project myapp data        # Pandas data analysis
```

### Build & AI (requires model)
| Command | What it does |
|---|---|
| `hail build "description"` | Build a complete project from a description |
| `hail code "description"` | Write and run a single script |
| `hail run <file>` | Execute with auto-fix on errors |
| `hail goal "big task"` | Break into sub-tasks and execute all |
| `hail pipeline "task"` | Multi-agent: Planner/Coder/Debugger/Critic |
| `hail evolve` | Self-improve from past experience |

### History
| Command | What it does |
|---|---|
| `hail history` | Past task executions |
| `hail replay <id>` | Re-run a past task |
| `hail skills` | View learned skills |
| `hail strategies` | View learned strategies |

## Interactive Mode

Run `hail` with no arguments to enter the interactive REPL:

```
  _  _   _   ___ _
 | || | /_\ |_ _| |
 | __ |/ _ \ | || |__
 |_||_/_/ \_\___|____|
 AI that actually does things on your computer

hail > help
hail > calc 2+2
hail > diagnose
hail > todo Buy milk
```

## Requirements

- Python 3.9+
- `psutil` (installed automatically)
- No AI model needed for 95% of commands
- Works on Windows, Linux, macOS

## Design Principles

- **Everything works WITHOUT AI** -- AI is optional, not required
- **Fast and lightweight** -- pure Python, built-in libraries
- **No fake features** -- every command does something real
- **Clean output** -- no startup noise, just results
