# Setup: inference access to Apertus

How to get from a fresh clone to a working call to Apertus v1.5. Written for a
person or a coding agent: run each step, then run its check before moving on.

The reasons behind this setup are in the architecture docs:
[context (§3)](architecture/03-context-and-scope.md),
[deployment (§7)](architecture/07-deployment-view.md),
[configuration and secrets (§8.7)](architecture/08-crosscutting-concepts.md#87-configuration),
[model choice (§9, AD1)](architecture/09-architecture-decisions.md) and
[gateway risks (§11)](architecture/11-risks-and-technical-debt.md).

## What you need

- Python 3.12 or newer and `git`.
- The team API key. There is one key for the whole team. Alperen has it and
  sends it privately. Agents: you cannot obtain the key yourself. If `.env` is
  missing or still holds the placeholder, stop and ask your human for it.

**Key rule:** the repo is public. The key goes into `.env` and nowhere else: not
into `.env.example`, code, docs, commit messages, issues, logs or chat with an
AI tool. Use the placeholder `replace-with-team-key` in every example.

## Steps

Run everything from the repo root. Commands are for macOS and Linux; where
Windows differs, the PowerShell command is given.

### 1. Check Python

```sh
python3 --version
```

Windows: `py --version`

Check: prints `Python 3.12` or higher.

### 2. Create the virtual environment

```sh
python3 -m venv .venv
```

Windows: `py -m venv .venv`

Check: the folder `.venv` exists.

On Debian or Ubuntu, if this fails with `ensurepip is not available`, run
`sudo apt install python3-venv` and repeat.

### 3. Activate it

```sh
source .venv/bin/activate
```

Windows: `.venv\Scripts\Activate.ps1`

Check: `python -c "import sys; print(sys.prefix)"` prints a path ending in
`.venv`.

Activation lasts for the current terminal only. Agents whose shell does not
keep state between commands: skip activation and call the interpreter by path
in every later step, `.venv/bin/python` (Windows: `.venv\Scripts\python.exe`).

### 4. Install the two packages

```sh
python -m pip install openai python-dotenv
```

Check: `python -c "import openai, dotenv; print('ok')"` prints `ok`.

The repo has no `pyproject.toml` yet. Once it does, `uv sync` replaces steps 2
to 4.

### 5. Create `.env`

Skip this step if `.env` already exists; do not overwrite it.

```sh
cp .env.example .env
```

Windows: `Copy-Item .env.example .env`

Open `.env` in an editor and replace `replace-with-team-key` with the team key.
Leave the other three lines as they are:

```
LLM_BASE_URL=https://gateway.keera.ch/api/v1
LLM_API_KEY=replace-with-team-key
LLM_NAME=apertus-v1-5-70b
LLM_NAME_FAST=apertus-v1-5-8b
```

No quotes, no spaces around `=`.

Check: this prints the four variable names and no values.

```sh
cut -d= -f1 .env
```

Windows: `Get-Content .env | ForEach-Object { ($_ -split '=')[0] }`

### 6. Confirm `.env` is not tracked

```sh
git status --short
git check-ignore .env
```

Check: `.env` does not appear in the `git status` output, and
`git check-ignore` prints `.env`. If `.env` is listed by `git status`, stop:
do not commit, and tell the team.

### 7. Run the hello-world test

```sh
python scripts/hello_apertus.py
```

Windows: `python scripts\hello_apertus.py`

Check: after a few seconds it prints a short greeting in German, for example
`Grüezi! Wie kann ich Ihnen heute helfen?`. The wording changes from run to
run. Measured on 2026-12-04: 4 to 10 seconds for the 70B model. The gateway is
shared by about 150 participants, so it can be slower at busy times.

This is what the script does:

```python
import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
client = OpenAI(base_url=os.environ["LLM_BASE_URL"],
                api_key=os.environ["LLM_API_KEY"])
r = client.chat.completions.create(
    model=os.environ["LLM_NAME"],
    messages=[{"role": "user", "content": "Grüezi!"}])
print(r.choices[0].message.content)
```

### 8. Check the fast model (optional)

```sh
LLM_NAME=apertus-v1-5-8b python scripts/hello_apertus.py
```

Windows:

```powershell
$env:LLM_NAME = "apertus-v1-5-8b"; python scripts\hello_apertus.py; Remove-Item Env:LLM_NAME
```

Check: prints a greeting, as in step 7. A variable set in the shell wins over
the value in `.env`, which is why this override works.

## Models

| Variable | Value | Use |
| --- | --- | --- |
| `LLM_NAME` | `apertus-v1-5-70b` | Default for all answers |
| `LLM_NAME_FAST` | `apertus-v1-5-8b` | Fast option; compared against 70B in the evaluation |

The gateway also offers `apertus-v1-5-8b-thinking` and
`apertus-v1-5-70b-thinking`. We do not use them; see
[AD1](architecture/09-architecture-decisions.md).

## Docker

Containers get the same values from the same file. Nothing is baked into the
image:

```yaml
services:
  app:
    env_file: .env
```

## Troubleshooting

| What you see | Cause | Fix |
| --- | --- | --- |
| `KeyError: 'LLM_BASE_URL'` (or another variable name) | `.env` is missing, is not in the repo root, or lacks that line | Redo step 5 and compare the names with `.env.example`. A file saved as `.env.txt` (Windows Notepad) does not count |
| `openai.AuthenticationError: Error code: 401 - the API key provided is not valid` | The key is wrong, still the placeholder, or has quotes or a trailing space | Paste the key again exactly as received. If it still fails, ask Alperen whether the key changed |
| `openai.NotFoundError: Error code: 404 - the model '...' does not exist or this key may not use it` | Typo in `LLM_NAME` or `LLM_NAME_FAST` | Use the exact names from the Models table above |
| `ModuleNotFoundError: No module named 'openai'` or `'dotenv'` | The virtual environment is not active, or step 4 was skipped | Redo steps 3 and 4. The package is installed as `python-dotenv` and imported as `dotenv` |
| `openai.APITimeoutError`, `openai.APIConnectionError`, or no output for more than a minute | The gateway is busy or unreachable, or the network blocks it | Wait and run again. Try the 8B model (step 8). Check `LLM_BASE_URL` for typos and try another network (event Wi-Fi, VPN). If it lasts, ask the organisers |
| `Activate.ps1 cannot be loaded because running scripts is disabled` (Windows) | PowerShell execution policy | Run `Set-ExecutionPolicy -Scope Process RemoteSigned`, then repeat step 3 |
| `python3: command not found` | Python is installed under another name | Try `python` (Linux, macOS) or `py` (Windows) |

## If the key leaks

If the key was committed, pushed, or pasted somewhere public, tell Alperen at
once so the organisers can replace it. Deleting the commit is not enough: the
key stays in the Git history and in forks.
