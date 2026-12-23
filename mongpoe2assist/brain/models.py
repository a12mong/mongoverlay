"""Asking a language model, by way of programs the player has installed and signed in to: `claude` of Anthropic, `agy` and `gemini-api` of Google.

This program never sees a password or a key: each keeps its own.  What is asked goes in through standard input and the
answer comes back as one line of JSON per event, so the progress can be shown.  None of them may do anything but
answer: two are models that can use a computer, and what they read here was written by strangers.

Only `gemini-api` can watch a clip: it hands the link to Google, whose models look at YouTube themselves.  `agy` has
nothing to open a link with when it is run by another program (tried with 1.6.3).
"""
import json
import os
import pathlib
import queue
import shutil
import subprocess
import threading
import time

from ..core import paths

TOOLS = {'agy': 'agy (Gemini)', 'claude': 'claude', 'gemini': 'gemini-api'}
WATCHES = 'gemini'              # the one that can watch clips
TIMEOUT = 900                   # s for one answer
QUIET = 0x08000000              # no console window
SYSTEM = 'You turn notes about a game into data. You answer with one JSON object and nothing else.'
CLAUDE = ('-p', '--output-format', 'stream-json', '--verbose', '--include-partial-messages', '--no-session-persistence', '--strict-mcp-config', '--disable-slash-commands',
          '--setting-sources', '', '--tools', '', '--model', 'sonnet', '--system-prompt', SYSTEM)
AGY = ('--input-format', 'stream-json', '--output-format', 'stream-json')
# the mode 'auto' of `agy` lets it read every file and run commands without asking: '' turns that off, and then all that is
# not allowed is refused, because there is nobody it could ask
AGY_SETTINGS = {'agentMode': '', 'toolPermission': 'request-review', 'allowNonWorkspaceAccess': False,
                'permissions': {'allow': [], 'deny': ['command(*)', 'write_file(*)', 'mcp(*)', 'read_url(*)', 'execute_url(*)']}}
GEMINI = 'generate', '--body', '@-', '-o', 'json'
# these cost nothing with a free key and can watch clips, the best one first. In the evening the large ones often have no room for hours, and the small one has
GEMINI_MODELS = 'gemini-helium', 'gemini-4-hydrogen', 'gemini-3.8-flash', 'gemini-3.6-flash', 'gemini-3.5-flash-lite'
OWN = {'agy': ('agy.exe', 'agy/bin'), 'gemini': ('gemini-api.exe', 'Programs/gemini-api')}         # and the folder in LOCALAPPDATA where its installer puts it
SIGNS = (('login', ('not logged in', 'please run /login', 'authentication', 'unauthorized', 'invalid api key', 'no api key', 'api key not', 'oauth', 'sign in', 'log in', 'credentials')),
         ('limit', ('usage limit', 'rate limit', 'quota', 'credit balance', 'too many requests', 'resource_exhausted', 'session limit')),
         ('busy', ('high demand', 'service_unavailable', 'overloaded')))


class ModelError(Exception):
    """args: 'missing', 'login', 'limit', 'busy', 'time', 'stopped' or 'failed', and what the program said."""


class Answer(str):
    """What a model has said. by: which one it was, where the tool alone does not tell."""
    by = ''


def find(tool):
    """The command that starts it, as a list, or None when it is not installed."""
    if tool in OWN:
        name, folder = OWN[tool]
        own = pathlib.Path(os.environ.get('LOCALAPPDATA', ''), folder, name)            # the PATH of a program that was started before is the old one
        exe = shutil.which(name) or (str(own) if own.is_file() else None)
        return [exe] if exe else None
    exe = shutil.which('claude.exe') or next((str(p) for p in (pathlib.Path.home() / '.local' / 'bin' / 'claude.exe',) if p.is_file()), None)
    if exe:
        return [exe]
    shim = shutil.which('claude.cmd')
    if shim:            # made by npm: what it starts is started directly, for cmd.exe would take some letters of a command for its own
        script, node = pathlib.Path(shim).parent / 'node_modules' / '@anthropic-ai' / 'claude-code' / 'cli.js', shutil.which('node.exe')
        if script.is_file() and node:
            return [node, str(script)]
        inner = next((p for p in (script.parent / 'bin').glob('claude*.exe')), None)
        return [str(inner)] if inner else None
    return None


def there():
    """Names of the tools that are installed."""
    return [t for t in TOOLS if find(t)]


def _surroundings():
    """The variables a tool gets. CLAUDECODE is set when this program is started from within Claude Code, which would refuse to start once more."""
    return {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}


def billed(command=None):
    """Is every answer of `claude` paid for, because it uses a key of the API and not a subscription? None: it does not tell. Asks no model."""
    command = command or find('claude')
    if not command:
        return None
    try:
        said = subprocess.run([*command, 'auth', 'status'], stdin=subprocess.DEVNULL, capture_output=True, timeout=30, env=_surroundings(), creationflags=QUIET).stdout
        state = json.loads(said)
        # where there are both, the key is used and the subscription is not
        return bool(state['loggedIn']) and (not state.get('subscriptionType') or (state.get('apiKeySource') or 'none') != 'none')
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        return None


def _request(prompt, clip='', model=GEMINI_MODELS[0]):
    """What `gemini-api` sends to Google: the question, after the video it is about. Nothing is kept there.
    static: the whole of it is looked at in one go. Left to choose the parts for itself, a model went back and forth for minutes in a clip that takes half a minute this way."""
    video = [{'type': 'video', 'uri': clip, 'processing': 'static'}] if clip else []
    return {'model': model, 'system_instruction': SYSTEM, 'input': [*video, {'type': 'text', 'text': prompt}], 'store': False, 'stream': True}


def _events(tool, line):
    """('text', piece) or ('done', whole answer) or ('error', text) from one line of output, or None."""
    try:
        e = json.loads(line)
    except ValueError:
        return None
    if not isinstance(e, dict):
        return None
    if tool == 'claude':
        if e.get('type') == 'stream_event':
            delta = (e.get('event') or {}).get('delta') or {}
            return ('text', delta['text']) if isinstance(delta.get('text'), str) else None
        if e.get('type') == 'result':
            text = str(e.get('result') or e.get('error') or e.get('subtype') or '')
            return ('error', text) if e.get('is_error') or e.get('subtype') != 'success' else ('done', text)
        return None
    if tool == 'gemini':
        e = e['data'] if isinstance(e.get('data'), dict) else e
        kind, delta = e.get('event_type'), e['delta'] if isinstance(e.get('delta'), dict) else {}
        if kind == 'step.delta':            # what it thinks comes as other kinds of text
            return ('text', delta['text']) if delta.get('type') == 'text' and isinstance(delta.get('text'), str) else None
        if kind == 'interaction.completed':
            state = (e.get('interaction') or {}).get('status')
            return None if state == 'requires_continuation' else ('error', state) if state in ('failed', 'cancelled', 'incomplete', 'budget_exceeded') else ('done', '')
        return ('error', json.dumps(e['error'], ensure_ascii=False)) if e.get('error') else None
    if e.get('event') == 'step_update':
        piece = (e.get('step_update') or {}).get('text_delta')
        return ('text', piece) if isinstance(piece, str) else None
    if e.get('event') == 'result':
        r = e.get('result') or {}
        return ('done', str(r.get('response') or '')) if r.get('status') == 'SUCCESS' else ('error', str(r.get('error') or r.get('status')))
    return None


def _blame(text):
    low = text.lower()
    try:                    # `gemini-api` wraps it up
        text = str(json.loads(text)['message'])
    except (ValueError, KeyError, TypeError):
        pass
    return ModelError(next((kind for kind, words in SIGNS if any(w in low for w in words)), 'failed'), text.strip()[-600:])


def ask(tool, prompt, progress=lambda letters: None, stop=None, command=None, timeout=TIMEOUT, clip=''):
    """The Answer of a model. progress(letters so far) is called while it comes; stop: threading.Event; clip: link to a video that it is to watch, only for WATCHES. Raises ModelError."""
    command = command or find(tool)
    if not command:
        raise ModelError('missing', tool)
    models = GEMINI_MODELS if tool == 'gemini' else ('',)
    for model in models:
        try:
            said = Answer(_ask(tool, prompt, progress, stop, command, timeout, clip, model))
            said.by = model
            return said
        except ModelError as e:
            if e.args[0] not in ('busy', 'limit') or model == models[-1]:           # each of them has a limit of its own
                raise


def _ask(tool, prompt, progress, stop, command, timeout, clip, model):
    place = paths.data('brain', 'tmp', 'x').parent          # an empty folder: they look around in the one they are started in
    if tool == 'agy':
        rules = place / 'agy.json'
        paths.save(rules, json.dumps(AGY_SETTINGS).encode())
        args, said = [*AGY, '--settings', str(rules)], json.dumps({'event': 'user', 'message': {'content': prompt}}, ensure_ascii=False) + '\n'
    elif tool == 'gemini':
        args, said = list(GEMINI), json.dumps(_request(prompt, clip, model))
    else:
        args, said = list(CLAUDE), prompt
    try:
        p = subprocess.Popen([*command, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=place, env=_surroundings(), creationflags=QUIET)
    except OSError as e:
        raise ModelError('failed', str(e)) from e
    lines, errors = queue.SimpleQueue(), []

    def feed():
        try:
            p.stdin.write(said.encode('utf-8'))
            p.stdin.close()
        except OSError:         # it has ended already: what it said tells why
            pass

    def listen():
        for raw in p.stdout:
            lines.put(raw.decode('utf-8', 'replace'))
        lines.put(None)

    threads = [threading.Thread(target=work, daemon=True) for work in (feed, listen, lambda: errors.append(p.stderr.read().decode('utf-8', 'replace')))]
    for t in threads:
        t.start()
    end, pieces, other, patience = time.monotonic() + timeout, [], [], 0
    try:
        while True:
            if stop is not None and stop.is_set():
                raise ModelError('stopped', '')
            if time.monotonic() > end:
                raise ModelError('time', '')
            try:
                line = lines.get(timeout=.2)
            except queue.Empty:
                continue
            if line is None:
                break
            what = _events(tool, line)
            if what is None:
                other.append(line)
            elif what[0] == 'text':
                pieces.append(what[1])
                progress(sum(map(len, pieces)))
            elif what[0] == 'done':
                patience = 3            # after its answer it has only to close
                return what[1] or ''.join(pieces)
            else:
                raise _blame(what[1])
        p.wait(5)
        threads[2].join(2)
        if tool == 'gemini' and p.returncode == 3:
            raise ModelError('login', ''.join(errors).strip()[-600:])
        raise _blame(''.join(errors) or ''.join(other[-3:]) or f'exit code {p.returncode}')
    except subprocess.TimeoutExpired:
        raise ModelError('failed', 'no answer') from None
    finally:
        try:
            p.wait(patience)
        except subprocess.TimeoutExpired:           # it and whatever it has started
            subprocess.run(['taskkill', '/F', '/T', '/PID', str(p.pid)], capture_output=True, creationflags=QUIET)
            p.kill()
            p.wait(10)
        for t in threads:
            t.join(2)
        for pipe in p.stdout, p.stderr:
            pipe.close()
