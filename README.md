# LocalForge

**LocalForge** is a production-grade, fully local AI-powered code generation IDE built with Python and Tkinter. It uses [Ollama](https://ollama.com) as the LLM backend, so all AI processing runs entirely on your machine — no internet connection required.

---

## Features

- **Local-first AI**: All LLM inference via Ollama (supports any locally installed model)
- **Project Planning**: Describe your project in natural language → get a structured file generation plan
- **Streaming Code Generation**: Watch files being generated token-by-token in real time
- **Git Integration**: Automatic git commits after each file is generated, full log viewer, diff viewer
- **Context Management**: Rolling summary keeps the AI aware of your entire project history
- **File Re-generation**: Right-click any file to regenerate it with new instructions
- **Clean Architecture**: Domain / Application / Infrastructure / Interface layers, fully testable
- **Zero UI dependencies**: Tkinter only (Python standard library)

---

## Prerequisites

### 1. Python 3.10+

```bash
python --version  # Should be 3.10 or higher
```

### 2. Ollama

Install Ollama from [https://ollama.com](https://ollama.com):

```bash
# macOS / Linux
curl -fsSL https://ollama.com/install.sh | sh

# Start the Ollama server
ollama serve
```

Pull at least one model:

```bash
ollama pull llama3.2       # Recommended — fast and capable
ollama pull codellama      # Code-focused model
ollama pull mistral        # Alternative general-purpose model
```

### 3. git

```bash
git --version  # Verify git is installed
```

---

## Installation

```bash
# Clone the repository
git clone <repo-url>
cd Local_agent

# Create and activate a virtual environment (recommended)
python -m venv .venv
source .venv/bin/activate      # Linux / macOS
# .venv\Scripts\activate.bat   # Windows

# Install dependencies
pip install -r requirements.txt

# Install Tkinter if not already installed (Linux)
sudo apt-get install python3-tk   # Ubuntu / Debian
# sudo dnf install python3-tkinter  # Fedora
```

---

## Usage

```bash
python -m localforge.main
```

Or directly:

```bash
python localforge/main.py
```

### First Launch

1. **Select a project folder** — LocalForge requires a working folder. It cannot be skipped.
2. **Choose an Ollama model** — The model dropdown is populated from your locally installed models.
3. **Describe your project** — Type a natural language description in the prompt panel.
4. **Generate a plan** — Click "🚀 プランを生成" to get a structured file generation plan.
5. **Review the plan** — Inspect the file list and JSON. Edit the JSON directly if needed.
6. **Approve & Generate** — Click "✅ 承認して生成" to start generating files one by one.
7. **Watch generation** — Switch to the "⚡ 生成出力" tab to see streaming output.

### File Re-generation

Right-click any file in the file tree → "新しい指示で再生成..." → enter additional instructions → "🔄 再生成"

### Git Operations (Right Panel)

- **Init** — Initialize a git repository in the project folder
- **Commit** — Commit all current changes
- **View Diff** — Open a diff viewer showing all uncommitted changes

---

## Project Structure

```
localforge/
├── main.py                        # Entry point
├── domain/
│   ├── models.py                  # Pydantic domain models
│   ├── ports.py                   # Protocol interfaces (LLMPort, FileSystemPort, GitPort)
│   └── exceptions.py              # Custom exception hierarchy
├── application/
│   ├── project_service.py         # Project lifecycle management
│   ├── generation_service.py      # LLM orchestration (plan + file generation)
│   └── context_service.py         # Context assembly and rolling summary
├── infrastructure/
│   ├── ollama_client.py           # Ollama HTTP API wrapper (streaming)
│   ├── filesystem_adapter.py      # File read/write via pathlib.Path
│   └── git_adapter.py             # Git operations (GitPython + subprocess fallback)
└── interface/
    ├── main_window.py             # Main Tkinter window
    ├── state.py                   # Centralized UI state (StringVar / BooleanVar)
    └── widgets/
        ├── folder_panel.py        # File tree (ttk.Treeview)
        ├── model_selector.py      # Model dropdown (ttk.Combobox)
        ├── prompt_panel.py        # Prompt input (tk.Text)
        ├── plan_viewer.py         # Plan display + approve/edit/reject
        ├── generation_panel.py    # Streaming output + progress bar
        └── context_viewer.py      # context.md viewer + git log
```

---

## Per-Project Files

LocalForge creates a `.localforge/` directory in your project folder:

| File | Purpose | Tracked by git? |
|------|---------|----------------|
| `.localforge/config.json` | Project metadata, selected model | No |
| `.localforge/context.md` | Rolling AI project context | **Yes** |
| `.localforge/generation_log.jsonl` | Append-only LLM interaction log | **Yes** |
| `.localforge/app.log` | Application log (rotating) | No |

---

## Global Settings

LocalForge stores window geometry and last-opened folder in `~/.localforge_prefs.json`.

---

## Architecture Notes

- **Threading**: All Ollama HTTP calls run in worker threads. UI updates flow through `queue.Queue` + `widget.after(50, poll_queue)` — the main thread is never blocked.
- **Clean Architecture**: No business logic in widget classes. No direct Ollama calls from the interface layer. State is passed explicitly via dependency injection.
- **pathlib.Path only**: `os.path` is never used.
- **Pydantic models**: All domain models and configs are validated Pydantic `BaseModel` subclasses.

---

## Running Tests

```bash
python -m pytest tests/ -v
```

---

## Troubleshooting

### "Ollamaサーバーに接続できません"

Make sure Ollama is running:

```bash
ollama serve
```

Verify it's accessible:

```bash
curl http://localhost:11434/api/tags
```

### "Tkinterが利用できません"

Install Tkinter for your platform:

```bash
# Ubuntu / Debian
sudo apt-get install python3-tk

# macOS (via Homebrew Python)
brew install python-tk

# Fedora
sudo dnf install python3-tkinter
```

### "gitコマンドが見つかりません"

Install git:

```bash
# Ubuntu / Debian
sudo apt-get install git

# macOS
xcode-select --install
```

---

## License

MIT License — see [LICENSE](LICENSE) for details.
