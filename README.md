# HAIL — Hardware-Adaptive Intelligence Layer

A fractal computing system where AI is not an app — it is the adaptive layer that controls and optimizes all computation. Runs on a $50 laptop. Scales to a data center.

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     HAIL NODE (Fractal)                     │
│                                                             │
│  ┌──────────┐  ┌──────────────┐  ┌────────────────────┐    │
│  │ Terminal  │  │   Agents     │  │   Intelligence     │    │
│  │ UI       │──│  ┌─────────┐ │  │  ┌──────────────┐  │    │
│  │          │  │  │ Coder   │ │  │  │ Neural Engine │  │    │
│  │ Commands │  │  │Optimizer│ │  │  │ (HuggingFace) │  │    │
│  │ REPL     │  │  │ Learner │ │  │  ├──────────────┤  │    │
│  │ Status   │  │  │ Debate  │ │  │  │ Rule Fallback│  │    │
│  └──────────┘  │  └─────────┘ │  │  │ (zero-cost)  │  │    │
│                │  Plan→Exec→  │  │  └──────────────┘  │    │
│                │  Verify→Refine│  │  Auto-selects model│    │
│                └──────────────┘  │  based on hardware  │    │
│                                  └────────────────────┘    │
│  ┌────────��─────┐  ┌──────────────┐  ┌────────────────┐    │
│  │   Memory     │  │   Plugins    │  │   Safety       │    │
│  │  ┌────────┐  │  │  file_ops    │  │  Permissions   │    │
│  │  │Context │  │  │  shell       │  │  Sandboxing    │    │
│  │  │(ring)  │  │  │  web/http    │  │  Audit log     │    │
│  │  ├────────┤  │  │  [user...]   │  │  Blocked cmds  │    │
│  │  │LongTerm│  │  └─────────────��┘  └────────────────┘    │
│  │  │(SQLite)│  │                                           │
│  │  ├────────┤  │  ┌──────────────┐  ┌────────────────┐    │
│  │  │Skills  │  │  │  Scheduler   │  │   Network      │    │
│  │  │(JSON)  │  │  │  Priority Q  │  │  P2P TCP       │    │
│  │  └────────┘  │  │  Resource    │  │  mDNS discovery│    │
│  └──────────────┘  │  budgets     │  │  Task delegation│   │
│                    └───────���──────┘  └────────────────┘    │
│                                                             │
│  ┌──────────────────────────────────────────────────────┐   │
│  │              Hardware Monitor (background)            │   │
│  │  CPU cores/freq | RAM total/free | GPU/VRAM | Disk   │   │
│  │  → ComputeTier: MINIMAL | LOW | MEDIUM | HIGH | CLUSTER │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

## How It Adapts

| Tier | Hardware | Model | Quantization | Concurrent Tasks |
|------|----------|-------|-------------|-----------------|
| MINIMAL | ≤4GB RAM, no GPU | None (rules only) | N/A | 1 |
| LOW | 4-8GB RAM, CPU | TinyLlama 1.1B | 4-bit | 2 |
| MEDIUM | 8-16GB RAM | Phi-3 Mini / Mistral-7B | 8-bit | 4 |
| HIGH | 16-32GB, GPU | Llama-3-8B+ | fp16 | 8 |
| CLUSTER | 32GB+ / multi-node | Mixtral 8x7B | fp16 | 32 |

The system **never crashes** — if resources shrink, it degrades gracefully:
- Unloads models → switches to smaller ones → falls back to rule engine
- Compresses memory → evicts old context
- Reduces concurrency → queues tasks

## Quick Start

### Minimal Install (any machine)

```bash
pip install psutil
cd hail
python -m hail
```

This gives you the rule-based engine (file ops, math, search, system info) with zero AI model dependencies.

### Low-End (4-8GB RAM, CPU only)

```bash
pip install psutil transformers torch --index-url https://download.pytorch.org/whl/cpu
python -m hail --load-model
```

Auto-downloads TinyLlama 1.1B and runs 4-bit quantized on CPU.

### Mid-Tier (16GB RAM)

```bash
pip install psutil transformers torch accelerate
python -m hail --load-model
```

Loads Phi-3 Mini or Mistral-7B with 8-bit quantization.

### High-End (GPU)

```bash
pip install psutil transformers torch accelerate bitsandbytes
python -m hail --load-model
```

Loads the best model that fits your VRAM in fp16.

### Distributed (Multi-Node)

On each node:
```bash
python -m hail --serve --network
```

Nodes auto-discover each other on the local network via mDNS and can delegate tasks to the most capable peer.

## Commands

```
ask <question>      — Ask the AI anything
code <task>         — Autonomous coding agent
run <command>       — Execute shell command
optimize            — Auto-optimize system
learn               — Self-improvement cycle
debate <question>   — Multi-agent debate

model load/status   — Manage AI models
memory status       — Memory usage
skills list         — Learned skills
peers               — Connected nodes
status              — System dashboard
self-analyze        — Analyze HAIL's own code
```

## Architecture Deep Dive

### Fractal Node Design

Every HAIL instance is a `Node`. The same `Node` class runs on a Raspberry Pi and on an 8-GPU server. The node inspects its hardware and activates only what fits:

- **MINIMAL**: Node + RuleEngine + FileOps. ~5MB RAM.
- **LOW**: + TinyLlama inference. ~2GB RAM.
- **HIGH**: + Full agent pool + GPU inference + network. Uses what's available.

All subsystems are **lazy-loaded**: importing HAIL costs almost nothing. The Intelligence Engine only loads when you first ask a question. The Network only activates when enabled.

### Agent PEVR Loop

Every agent follows: **Plan → Execute → Verify → Refine**

1. **Plan**: Break goal into typed steps (think, write_code, run_code, debug, etc.)
2. **Execute**: Run each step, recording results and action traces
3. **Verify**: Check if the goal was actually achieved
4. **Refine**: If verification fails, generate fix steps and retry (up to N times)

Successful task completions are automatically saved as **Skills** — reusable procedures that can be replayed for similar future tasks.

### Memory Hierarchy

```
Context Memory (ring buffer, ~4K tokens)
    ↓ overflow compresses to ↓
Long-Term Memory (SQLite + FTS5 full-text search)
    ↓ patterns extracted to ↓
Skill Memory (JSON files, versioned, scored by reliability)
```

### Hardware Adaptation Flow

```
detect_hardware()
    → HardwareProfile (CPU, RAM, GPU, disk, network)
    → ComputeTier classification
    → Model selection (biggest that fits)
    → Quantization selection (4bit/8bit/fp16)
    → Scheduler concurrency limit
    → Memory budget allocation
```

This runs every 15 seconds in the background, so if resources change (e.g., another app frees RAM), HAIL adapts.

### Plugin System

Plugins are Python modules with a `register(node)` function that returns a `Plugin` with `PluginTool` entries. Each tool declares:
- What it does
- What permission it needs (shell, file_write, network)
- Its callable function

Built-in plugins: `file_ops`, `shell`, `web`. Drop `.py` files in `~/.hail/plugins/` to add your own.

## File Structure

```
hail/
├── __init__.py              # Package metadata
├── __main__.py              # Entry point (CLI + REPL)
├── setup.py                 # Package installer
├── requirements.txt         # Dependencies by tier
│
├── core/
│   ├── hardware.py          # Hardware detection + monitoring
│   ├── config.py            # Hierarchical configuration
│   ├── scheduler.py         # Priority task scheduler
│   └── node.py              # Fractal node (central orchestrator)
│
├── memory/
│   ├── __init__.py          # Unified MemorySystem
│   ├── context.py           # Short-term ring buffer
│   ├── longterm.py          # SQLite + FTS5 persistent memory
│   └── skills.py            # Learned procedure storage
│
├── intelligence/
│   ├── engine.py            # Adaptive inference engine
│   ├── models.py            # Model registry + auto-selection
│   └── fallback.py          # Rule-based zero-cost fallback
│
├── agents/
│   ├── base.py              # Agent ABC + PEVR loop
│   ├── coder.py             # Autonomous coding agent
│   ├── optimizer.py         # System optimization agent
│   ├── learner.py           # Self-improvement agent
│   ├── debate.py            # Multi-agent debate system
│   └── pool.py              # Agent routing + coordination
│
├── network/
│   ├── protocol.py          # JSON-over-TCP message protocol
│   ├── peer.py              # P2P connection management
│   └── discovery.py         # mDNS node discovery
│
├── plugins/
│   ├── manager.py           # Plugin loader + tool registry
│   └── builtins/
│       ├── file_ops.py      # File read/write/search
│       ├── shell.py         # Sandboxed command execution
│       └── web.py           # HTTP requests
│
├── safety/
│   ├── permissions.py       # Permission gates
│   └── audit.py             # Action audit trail
│
├── self_improve/
│   └── __init__.py          # Codebase analysis + optimization
│
└── ui/
    └── terminal.py          # Interactive REPL with status
```

## Performance Optimization

1. **Lazy loading**: No subsystem initializes until first use
2. **Quantized inference**: 4-bit NF4 quantization cuts model RAM by 4x
3. **FTS5 search**: SQLite full-text search for memory (no vector DB needed)
4. **Ring buffer context**: Fixed-size, zero allocation after init
5. **Background monitoring**: Hardware detection on a separate thread
6. **Resource budgets**: Each task gets RAM/CPU/time limits
7. **Graceful degradation**: Models auto-downgrade under memory pressure
8. **Rule engine bypass**: Simple tasks skip neural inference entirely

## Example Workflows

### Kid with a Weak Laptop (4GB RAM)
```
$ python -m hail
hail > calculate 355 / 113
355 / 113 = 3.1415929203539825

hail > list files .
  [directory listing]

hail > search for "TODO" in ./src
  [search results]
```
Rule-based mode works instantly with zero model loading.

### Developer (16GB RAM)
```
$ python -m hail --load-model --allow-shell
Loading best model for this hardware...
Loaded: phi-3-mini

hail > code a Python function that finds all prime numbers up to N using sieve of eratosthenes
[Coder agent: Plan → Write → Run → Verify]
  [OK] Analyze the task
  [OK] Write the code
       → def sieve(n): ...
  [OK] Run and test
       → Primes up to 100: [2, 3, 5, 7, ...]

hail > optimize
[Optimizer agent analyzing...]
  System running optimally. No changes needed.
```

### Data Center (Multi-GPU)
```
$ python -m hail --serve --network --load-model
HAIL node a3f7c2 serving on port 9471
Discovered peer: b8e1d4 at 192.168.1.42:9471
Discovered peer: c9f2a1 at 192.168.1.43:9471

# From another node:
hail > debate "What's the best sorting algorithm for mostly-sorted data?"
[Multi-agent debate across nodes...]
Winner: coder (score=0.82)
Solution: TimSort — designed for real-world data with natural runs...
```

## Roadmap

### v0.2 — Swarm Intelligence
- Distributed task execution across nodes
- Consensus-based decision making
- Shared skill library across the network

### v0.3 — Self-Evolution
- Safe code rewriting with rollback
- Prompt optimization via A/B testing
- Automated benchmark suite

### v0.4 — Cognitive Architecture
- Working memory with attention mechanisms
- Goal decomposition trees
- Causal reasoning chains

### v0.5 — OS Integration
- System tray / desktop integration
- File system event monitoring
- Automated workflow triggers
- Voice interface

### v1.0 — Global Intelligence Network
- DHT-based peer discovery (internet-scale)
- Federated learning across nodes
- Reputation system for peer reliability
- Encrypted communication
- Capability marketplace

## Design Philosophy

HAIL is not a chatbot wrapper. It is a **computing paradigm** where intelligence is a system resource — like RAM or CPU cycles — that adapts to what's available and allocates itself to where it's needed most.

The fractal architecture means the same code that runs a personal assistant on a $50 laptop can also coordinate a distributed intelligence network across a data center. No code changes, no configuration changes — just more hardware.
