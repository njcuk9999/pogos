#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
pogos_run_demos

Set up and run every POGOS demo (developer test of the whole pipeline)

Every demo is tried with every combination of its reduction steps that
pogos_setup can select (one step or skip per level, any subset on the
multiple choice levels) - e.g. SOSSISSE and SOSSISSE+SORBET.WLCA are two
separate tasks. Each task is:

    1. pogos_setup (non interactive, the demo id is the project and yaml
       name, online inputs are downloaded now - the shared download cache
       in {path}/downloads means each file is only fetched once)
    2. pogos_run of the yaml it created (plots off)

--cores tasks run at the same time; whenever one completes or fails the
next pending task starts. Only the setups of one demo wait for each other
(they download the same input files - the first downloads them, the next
ones reuse the download cache); the scheduler starts tasks of other demos
first. A failing task never stops the others.

A task can only run if every selected step has input files: its main
input comes from the step of the level just before it (e.g. SOSSISSE ->
SORBET) or is defined by the demo (downloadable from MAST / the POGOS
server, or an existing absolute path). Tasks without them (e.g. SORBET on
its own when the demo gives no light curve) are flagged by --list, listed
in the summary as not run, and only tried with --all.

--steps limits the steps used (e.g. --steps=SOSSISSE,SORBET runs every
combination of SOSSISSE and the SORBET steps only) and --full_chains keeps,
per demo, only the longest combination(s) (SOSSISSE+SORBET, not SOSSISSE or
SORBET on their own).

Only this tool is recorded in the pogos_gui process registry (kind
"alldemo" - stopping it stops every task). The Status tab ({path}/pogos_gui
/run_status, or --status_dir) shows one record per task from the start
(pending until it starts, then its Setup stage and the stages of its
pogos_run) plus this tool's own record (one stage per task).

Output (in {path}/run_demos/{YYYYMMDD-HHMMSS}/):

    logs/{nn}_{demo id}.log   setup + run output of each task
    run_demos.log             this tool's own log
    summary.txt               timing / status table + the errors
    summary.json              the same as json

Usage:
    python -m pogos.tools.pogos_run_demos /path/to/pogos --cores=4
    python -m pogos.tools.pogos_run_demos /path/to/pogos --list
    python -m pogos.tools.pogos_run_demos /path/to/pogos --only=SOSS
    python -m pogos.tools.pogos_run_demos /path/to/pogos \
        --steps=SOSSISSE,SORBET --full_chains

Created on 2026-11-27

@author: cook
"""
import argparse
import json
import os
import re
import shlex
import signal
import socket
import subprocess
import sys
import threading
import time
from typing import Any, Dict, List, Optional

from aperocore.gui import procs as gui_procs
from aperocore.gui import slurm as gui_slurm

# =============================================================================
# Define variables
# =============================================================================
__NAME__ = 'pogos.tools.pogos_run_demos'
# the process registry kind of this tool (also on its Status record)
KIND = 'alldemo'
# the kind of the Status record of each task
TASK_KIND = 'alldemo-task'
# the first stage of every task record (pogos_run adds its stages after)
SETUP_STAGE = ('Setup', 'pogos_setup')
# directory (inside the POGOS path) holding every all-demos run
RUN_DIR = 'run_demos'
# local folders that would shadow the installed packages (see pogos_setup)
SHADOW_DIRS = ('aperocore', 'pogos', 'sossisse')
# environment variables of the gui job / plot stream that must not leak
#   into the task processes (they would write into the wrong log / stream)
DROP_ENV = ['APEROCORE_GUI_JOB_LOG', 'APEROCORE_PLOT_STREAM_DIR',
            'POGOS_PROGRESS_FILE', 'POGOS_RUN_LOG']
# the run progress (pogos.core.progress) log / status file variables
ENV_RUN_LOG = 'POGOS_RUN_LOG'
ENV_PROGRESS_FILE = 'POGOS_PROGRESS_FILE'
# the matplotlib backend that streams figures to the gui (as gui runs)
STREAM_BACKEND = 'module://aperocore.gui.mpl_stream'
ENV_PLOT_STREAM = 'APEROCORE_PLOT_STREAM_DIR'
# download modes passed to pogos_setup
DOWNLOAD_MODES = ['now', 'run']
# ANSI colour codes (stripped from the error summaries)
ANSI_RE = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')
# lines of a log that look like an error
ERROR_RE = re.compile(r'(error|exception|traceback|failed)', re.IGNORECASE)
# the most error lines kept per task
MAX_ERROR_LINES = 25
# prefix of the --list --json output line (other output may come first)
JSON_PREFIX = 'POGOS_RUN_DEMOS: '
# final task states
DONE_STATES = ['complete', 'failed', 'stopped', 'skipped']


# =============================================================================
# Define helper functions
# =============================================================================
def fmt_time(seconds: Optional[float]) -> str:
    """
    Format a duration

    :param seconds: float or None, the duration

    :return: str, e.g. 1h02m03s / 2m03s / 3.1s ('-' for None)
    """
    if seconds is None:
        return '-'
    seconds = float(seconds)
    if seconds < 60:
        return '{0:.1f}s'.format(seconds)
    minutes, sec = divmod(int(round(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return '{0}h{1:02d}m{2:02d}s'.format(hours, minutes, sec)
    return '{0}m{1:02d}s'.format(minutes, sec)


def safe_name(text: str) -> str:
    """
    Make a string safe as a file name

    :param text: str, the text

    :return: str, only letters, digits and ._+- kept
    """
    return re.sub(r'[^\w.+-]', '_', text)


class Logger:
    """Print messages to stdout and to the tool's log file (thread safe)"""

    def __init__(self, path: str):
        self.path = path
        # re-entrant: the stop signal handler logs from the main thread
        self.lock = threading.RLock()

    def __call__(self, message: str = '') -> None:
        line = '{0} | {1}'.format(time.strftime('%H:%M:%S'), message)
        with self.lock:
            print(line, flush=True)
            try:
                with open(self.path, 'a') as logfile:
                    logfile.write(line + '\n')
            except OSError:
                pass


# =============================================================================
# Define task functions
# =============================================================================
def _own_input_problem(demo: Any, key: str) -> Optional[str]:
    """
    Check that a demo defines a usable main input itself

    Usable = downloadable (source mast / pogos) or local files given as
    existing absolute paths (a bare local name would have to be put into
    the new project by hand).

    :param demo: PogoDemo, the demo (its step methods already run)
    :param key: str, the main input key (file_download.MAIN_INPUTS)

    :return: str or None, why the input is missing (None = usable)
    """
    const = demo.cdict.storage.get(key)
    if const is None:
        return 'not defined by the demo'
    value = const.value
    if value is None or value == '' or value == []:
        return 'not set by the demo'
    try:
        fileobj = const.parse(value)
    except Exception as error:
        return 'cannot be read ({0})'.format(error)
    if fileobj is None:
        return 'not set by the demo'
    if fileobj.source in ['mast', 'pogos']:
        return None
    files = fileobj.filelist
    if isinstance(files, str):
        files = [files]
    files = [str(name) for name in (files or [])]
    if files and all(os.path.isabs(name) and os.path.exists(name)
                     for name in files):
        return None
    return 'only local file(s) {0} with no download source'.format(
        ', '.join(files) if files else '(none)')


def input_problems(demo_class: Any, steps: List[str]) -> List[str]:
    """
    Check that every selected step of a demo has input files

    A step's main input (pogos.core.file_download.MAIN_INPUTS) comes either
    from the step of the level just before it (e.g. SOSSISSE -> SORBET,
    TSOVORE -> SOSSISSE) when that level is selected too, or from the demo
    itself (see _own_input_problem). With a gap (e.g. TSOVORE + SORBET, no
    extraction) POGOS treats the input as chained, but the earlier step
    does not make it - so that is a problem as well.

    :param demo_class: type, the demo class
    :param steps: list of str, the selected "level:step" names

    :return: list of str, the problems (empty = the task can run)
    """
    from pogos.core import definitions
    from pogos.core import file_download
    # a fresh demo filled with the selected steps (as pogos_setup does)
    demo = demo_class()
    for step in steps:
        for method in demo.redsteps[step]:
            method()
    levels = [level.name for level in definitions.REDUCTION_LEVELS]
    selected = dict()
    for step in steps:
        level, name = step.split(':', 1)
        selected.setdefault(level, []).append(name)
    problems = []
    for step in steps:
        level, name = step.split(':', 1)
        index = levels.index(level)
        earlier = [lvl for lvl in levels[:index] if lvl in selected]
        for key, step_name in file_download.MAIN_INPUTS.items():
            if step_name != name:
                continue
            # fed by the step just before it
            if index > 0 and levels[index - 1] in selected:
                continue
            if earlier:
                problems.append(
                    '{0}: {1} would come from {2} which does not make it '
                    '(no {3} step selected)'.format(
                        name, key, '+'.join(selected[earlier[-1]]),
                        levels[index - 1]))
                continue
            problem = _own_input_problem(demo, key)
            if problem is not None:
                problems.append('{0}: {1} {2}'.format(name, key, problem))
    return problems


def external_fileobjs(demo_class: Any, steps: List[str]) -> List[Any]:
    """External files required by this demo and step selection."""
    from aperocore.constants import custom_const_classes
    from pogos.core import file_download
    demo = demo_class()
    for step in steps:
        for method in demo.redsteps[step]:
            method()
    selected_levels = {step.split(':', 1)[0] for step in steps}
    files = []
    for key, const in demo.cdict.storage.items():
        if not isinstance(const, custom_const_classes.FileObjectConst):
            continue
        fileobj = const.parse(const.value) if const.value is not None else None
        if fileobj is None or not fileobj.online:
            continue
        step = file_download.step_for_key(key)
        step_name = file_download.MAIN_INPUTS.get(key.upper())
        if step is not None and step_name == step.name:
            level_names = [level.name for level in
                           file_download.definitions.REDUCTION_LEVELS]
            level_index = level_names.index(step.level.name)
            if any(level in selected_levels for level in level_names[:level_index]):
                continue
        files.append(fileobj)
    return files


def find_tasks() -> List[Dict[str, Any]]:
    """
    Find every demo and every reduction step combination it supports

    :return: list of dict(name, instmode, demo, steps, selection, title,
             runnable, problems) - name is the demo id (unique per step
             combination), runnable is False when a step has no input
             files (problems says why, see input_problems)
    """
    # deferred imports (the POGOS constants are slow to load)
    from pogos import demos as demo_module
    from pogos.core import startup
    from pogos.gui import probe
    tasks: List[Dict[str, Any]] = []
    for instmode in demo_module.DEMOS:
        if not demo_module.DEMOS[instmode]:
            continue
        for steps in probe.step_selections(instmode):
            demo_dict = startup.get_demo_choices(demo_module, steps)
            for key, demo in demo_dict.get(instmode, dict()).items():
                # only demos that support every selected step (a demo
                #   offered for one of them only is another combination)
                if not all(step in demo.redsteps for step in steps):
                    continue
                selection: Dict[str, List[str]] = dict()
                for step in steps:
                    level, name = step.split(':', 1)
                    selection.setdefault(level, []).append(name)
                problems = input_problems(type(demo), steps)
                external = external_fileobjs(type(demo), steps)
                tasks.append(dict(name=str(demo.get_prop('id')),
                                  instmode=instmode, demo=key,
                                  steps=list(steps), selection=selection,
                                  title=str(demo.get_prop('title')),
                                  runnable=len(problems) == 0,
                                  problems=problems, external_fileobjs=external))
    # one task per demo id (never run the same project twice)
    seen = set()
    unique = []
    for task in tasks:
        if task['name'] in seen:
            continue
        seen.add(task['name'])
        unique.append(task)
    return unique


def filter_tasks(tasks: List[Dict[str, Any]], only: List[str],
                 exclude: List[str]) -> List[Dict[str, Any]]:
    """
    Keep the tasks matching --only (any) and not matching --exclude (any)

    Matches are case insensitive substrings of the demo id, the instrument
    mode, the demo key or the steps.

    :param tasks: list of dict, see find_tasks
    :param only: list of str, keep tasks matching any of these
    :param exclude: list of str, drop tasks matching any of these

    :return: list of dict, the kept tasks
    """
    def text(task: Dict[str, Any]) -> str:
        return ' '.join([task['name'], task['instmode'], task['demo']] +
                        task['steps']).lower()

    out = []
    for task in tasks:
        tstr = text(task)
        if only and not any(item.lower() in tstr for item in only):
            continue
        if any(item.lower() in tstr for item in exclude):
            continue
        out.append(task)
    return out


def split_items(values: List[str]) -> List[str]:
    """
    Flatten repeatable, comma separated arguments

    :param values: list of str, e.g. ['SOSSISSE,SORBET', 'TSOVORE']

    :return: list of str, e.g. ['SOSSISSE', 'SORBET', 'TSOVORE']
    """
    return [item.strip() for value in values for item in value.split(',')
            if item.strip()]


def step_matches(step: str, wanted: str) -> bool:
    """
    Whether a task step ("level:name") is one of the --steps

    :param step: str, the task step, e.g. "Post-extraction:SORBET.WLCA"
    :param wanted: str, a --steps item: the step name (SORBET.WLCA), its
                   family (SORBET matches SORBET.WLCA and SORBET.SLCA) or
                   "level:name" (case insensitive)

    :return: bool, True if it matches
    """
    wanted = wanted.lower()
    full = step.lower()
    name = full.split(':', 1)[-1]
    return wanted in (full, name) or name.startswith(wanted + '.')


def filter_steps(tasks: List[Dict[str, Any]],
                 steps: List[str]) -> List[Dict[str, Any]]:
    """
    Keep the tasks using only the --steps (every combination of them)

    :param tasks: list of dict, see find_tasks
    :param steps: list of str, the allowed steps (empty = all)

    :return: list of dict, the kept tasks
    """
    if not steps:
        return list(tasks)
    return [task for task in tasks
            if all(any(step_matches(step, item) for item in steps)
                   for step in task['steps'])]


def full_chains(tasks: List[Dict[str, Any]],
                include_all: bool) -> List[Dict[str, Any]]:
    """
    Keep only the full chains: for each demo (instrument mode + demo key)
    drop every task whose steps are part of a longer task of that demo
    that would run - e.g. SOSSISSE+SORBET is kept, SOSSISSE and SORBET on
    their own are dropped (a demo without SORBET still runs SOSSISSE)

    :param tasks: list of dict, see find_tasks
    :param include_all: bool, tasks without input files run too (--all)

    :return: list of dict, the kept tasks
    """
    runs = [task for task in tasks if include_all or task['runnable']]
    out = []
    for task in tasks:
        steps = set(task['steps'])
        longer = [other for other in runs if other is not task and
                  other['instmode'] == task['instmode'] and
                  other['demo'] == task['demo'] and
                  steps < set(other['steps'])]
        if not longer:
            out.append(task)
    return out


def error_lines(log_path: str, offset: int) -> List[str]:
    """
    The error lines of one stage of a task log

    :param log_path: str, the task log
    :param offset: int, where the stage starts in the log (bytes)

    :return: list of str, the last traceback (or error lines, or the last
             lines of the stage)
    """
    try:
        with open(log_path, 'rb') as logfile:
            logfile.seek(offset)
            text = logfile.read().decode('utf-8', errors='replace')
    except OSError:
        return []
    lines = [ANSI_RE.sub('', line).rstrip() for line in text.splitlines()]
    lines = [line for line in lines if line.strip()]
    # the last traceback
    for index in range(len(lines) - 1, -1, -1):
        if lines[index].startswith('Traceback'):
            return lines[index:][-MAX_ERROR_LINES:]
    # otherwise lines that look like errors (plus the last lines)
    errors = [line for line in lines if ERROR_RE.search(line)]
    tail = lines[-8:]
    out = errors[-(MAX_ERROR_LINES - len(tail)):] + \
        [line for line in tail if line not in errors]
    return out[-MAX_ERROR_LINES:]


# =============================================================================
# Define the status record
# =============================================================================
class StatusRecord:
    """
    The Status tab record of this tool: a run status file in the format of
    pogos.core.progress (read by pogos.gui.status) with one stage per task
    (level = instrument mode, flavour = demo id) and the steps Setup / Run
    - stages stay pending until their task starts
    """

    def __init__(self, path: Optional[str]):
        self.path = path
        self.lock = threading.Lock()
        if path is not None:
            os.makedirs(os.path.dirname(path), exist_ok=True)

    def write(self, event: str, **fields: Any) -> None:
        """Append one event (never raises)"""
        if self.path is None:
            return
        record = dict(event=event, time=time.time(), **fields)
        with self.lock:
            try:
                with open(self.path, 'a') as sfile:
                    sfile.write(json.dumps(record, default=str) + '\n')
            except OSError:
                return

    @staticmethod
    def stage(task: Dict[str, Any]) -> Dict[str, str]:
        """The stage (level / flavour) of a task"""
        return dict(level=task['instmode'], flavour=task['name'])

    def start(self, runner: 'DemoRunner') -> None:
        """Write run_start: every task is a (pending) stage"""
        plan = [dict(name='Setup', desc='pogos_setup: create the yaml and '
                                        'download the input files',
                     children=[]),
                dict(name='Run', desc='pogos_run of the yaml (the run has '
                                      'its own record in the Status tab)',
                     children=[])]
        steps = [[task['instmode'], task['name']] for task in runner.tasks]
        plans = [dict(self.stage(task), plan=plan) for task in runner.tasks]
        self.write('run_start', yaml=os.path.join(runner.out_dir,
                                                  'summary.txt'),
                   project='pogos_run_demos', kind=KIND,
                   instmode='all demos ({0} tasks, {1} cores)'.format(
                       len(runner.tasks), runner.args.cores),
                   steps=steps, plans=plans, pid=os.getpid(),
                   host=socket.gethostname(), log=runner.log.path,
                   argv=' '.join(sys.argv))

    def step(self, task: Dict[str, Any], event: str, name: str,
             **fields: Any) -> None:
        """Write a step event of a task (step_start / step_end / ...)"""
        self.write(event, path=[name], **dict(self.stage(task), **fields))


# =============================================================================
# Define the runner
# =============================================================================
class DemoRunner:
    """
    Set up and run every task: --cores workers each take the next pending
    task through pogos_setup + pogos_run, so --cores tasks always run (the
    next one starts as soon as one completes or fails). Two setups of the
    same demo never overlap (shared input files); runs are never held up.
    """

    def __init__(self, args: argparse.Namespace, tasks: List[Dict[str, Any]],
                 out_dir: str, log: Logger,
                 not_run: Optional[List[Dict[str, Any]]] = None):
        self.args = args
        # tasks left out because a step has no input files
        self.not_run = list(not_run or [])
        self.path = args.path
        self.tasks = tasks
        self.out_dir = out_dir
        self.log = log
        self.registry = args.registry
        # re-entrant: the stop signal handler runs in the main thread
        self.lock = threading.RLock()
        # one lock per demo: two setups of the same demo never run at once
        #   (they download the same input files); runs are never held up
        self.setup_locks: Dict[Any, threading.Lock] = dict()
        self.stopping = threading.Event()
        # running child processes (pid -> Popen)
        self.children: Dict[int, subprocess.Popen] = dict()
        self.started = time.time()
        self.finished: Optional[float] = None
        self.manager_id: Optional[str] = None
        # the Status tab record (run status directory of the gui / path)
        status_dir = args.status_dir or os.path.join(
            self.path, 'pogos_gui', 'run_status')
        self.status_dir = status_dir
        self.status = StatusRecord(os.path.join(
            status_dir, '{0}-pogos_run_demos-{1}.jsonl'.format(
                time.strftime('%Y%m%d-%H%M%S'), os.getpid())))
        # the environment of every task process
        env = dict(os.environ)
        for key in DROP_ENV:
            env.pop(key, None)
        env.update(PYTHONUNBUFFERED='1', MPLBACKEND='Agg')
        self.env = env

    # -------------------------------------------------------------------------
    # registry (one record: this tool)
    # -------------------------------------------------------------------------
    def register(self) -> None:
        """Record this tool in the process registry (not when the gui
        started it - the gui records it itself)"""
        if self.registry is None or self.args.gui:
            return
        os.makedirs(self.registry, exist_ok=True)
        label = 'pogos_run_demos: {0} tasks in {1} ({2} cores)'.format(
            len(self.tasks), self.path, self.args.cores)
        self.manager_id = gui_procs.register(
            self.registry, KIND, label, cmd=shlex.join(sys.argv),
            pid=os.getpid(), owner='cli', log_paths=[self.log.path])

    # -------------------------------------------------------------------------
    # commands
    # -------------------------------------------------------------------------
    def setup_cmd(self, task: Dict[str, Any]) -> Dict[str, Any]:
        """The pogos_setup command of a task (see pogos.gui.commands)"""
        from pogos.gui import commands
        form = dict(data_path=self.path, project_name=task['name'],
                    yaml_name=task['name'], instmode=task['instmode'],
                    steps=task['selection'], demo=task['demo'])
        if self.args.demolocal:
            form.update(download='local', demolocal=self.args.demolocal,
                        messlocal=True)
        else:
            form['download'] = self.args.download
        return commands.setup_command(self.path, form)

    def run_cmd(self, task: Dict[str, Any]) -> Dict[str, Any]:
        """The pogos_run command of a task (plots on only when they are
        streamed to the gui)"""
        from pogos.gui import commands
        return commands.run_command(task['yaml'],
                                    show_plots=bool(self.args.stream_dir))

    def stream_env(self, task: Dict[str, Any]) -> Dict[str, str]:
        """
        The plot environment of a run: figures streamed to the gui (Plots /
        Status tabs - one folder per run, as gui runs) with --stream_dir,
        else no plots at all (Agg)

        :param task: dict, the task

        :return: dict, the environment variables
        """
        if not self.args.stream_dir:
            return dict(MPLBACKEND='Agg')
        name = '{0}-{1}'.format(time.strftime('%Y%m%d-%H%M%S'),
                                gui_slurm.sanitize_template_name(
                                    task['name']))
        directory = os.path.join(self.args.stream_dir, name)
        os.makedirs(directory, exist_ok=True)
        meta = dict(yaml=task['yaml'], started=time.time(), kind=KIND)
        with open(os.path.join(directory, 'meta.json'), 'w') as mfile:
            json.dump(meta, mfile)
        task['plot_stream'] = directory
        return {'MPLBACKEND': STREAM_BACKEND, ENV_PLOT_STREAM: directory}

    def reset_cmd(self, task: Dict[str, Any]) -> Dict[str, Any]:
        """The pogos_reset command of a task"""
        from pogos.gui import commands
        return commands.reset_command(task['yaml'])

    # -------------------------------------------------------------------------
    # running
    # -------------------------------------------------------------------------
    def _execute(self, task: Dict[str, Any], stage: str,
                 built: Dict[str, Any], env: Optional[Dict[str, str]] = None,
                 stdin_text: Optional[str] = None) -> int:
        """
        Run one stage of a task (output appended to the task log)

        :return: int, the exit code (-15 if stopped, -9 on a timeout)
        """
        full_env = dict(self.env)
        full_env.update(built.get('env') or dict())
        full_env.update(env or dict())
        with open(task['log'], 'a') as logfile:
            logfile.write('\n{0}\n{1} [{2}] {3}\n{0}\n'.format(
                '=' * 78, time.strftime('%Y-%m-%d %H:%M:%S'), stage,
                built['display']))
            logfile.flush()
            task[stage + '_offset'] = logfile.tell()
            stdin = subprocess.PIPE if stdin_text else subprocess.DEVNULL
            # own session: a stop kills the whole command (and children)
            process = subprocess.Popen(built['cmd'], stdout=logfile,
                                       stderr=subprocess.STDOUT, stdin=stdin,
                                       cwd=self.path, env=full_env,
                                       start_new_session=True)
            with self.lock:
                self.children[process.pid] = process
            if self.stopping.is_set():
                self._kill(process)
            if stdin_text and process.stdin is not None:
                try:
                    process.stdin.write(stdin_text.encode())
                    process.stdin.close()
                except (BrokenPipeError, OSError):
                    pass
            timeout = self.args.timeout if self.args.timeout > 0 else None
            try:
                returncode = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                self._kill(process)
                returncode = process.wait()
                task['timeout'] = True
                logfile.write('\n[pogos_run_demos] {0} timed out after '
                              '{1}\n'.format(stage, fmt_time(timeout)))
            with self.lock:
                self.children.pop(process.pid, None)
        return returncode

    @staticmethod
    def _signal(process: subprocess.Popen, sig: int) -> None:
        """Signal the process group of a child (never raises)"""
        try:
            os.killpg(process.pid, sig)
        except (ProcessLookupError, PermissionError, OSError):
            pass

    def _kill(self, process: subprocess.Popen) -> None:
        """Stop a child process group (TERM, then KILL after 10 s)"""
        self._signal(process, signal.SIGTERM)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self._signal(process, signal.SIGKILL)

    def _fail(self, task: Dict[str, Any], stage: str, returncode: int,
              message: Optional[str] = None) -> None:
        """Record a failed (or stopped) stage of a task"""
        if self.stopping.is_set() and message is None:
            task['status'] = 'stopped'
            task['error'] = ['stopped during {0}'.format(stage)]
        else:
            task['status'] = 'failed'
            task['failed_stage'] = stage
            if message is not None:
                task['error'] = [message]
            else:
                reason = 'timed out' if task.get('timeout') else \
                    'exit code {0}'.format(returncode)
                task['error'] = ['{0} failed ({1})'.format(stage, reason)] + \
                    error_lines(task['log'], task.get(stage + '_offset', 0))
        task['returncode'] = returncode

    def _step_end(self, task: Dict[str, Any], name: str, ok: bool) -> None:
        """Close a Setup / Run step in the Status record"""
        if ok:
            self.status.step(task, 'step_end', name, status='complete')
        else:
            self.status.step(task, 'step_end', name, status=(
                'stopped' if task['status'] == 'stopped' else 'failed'),
                error=(task.get('error') or [''])[0])

    def _setup_lock(self, task: Dict[str, Any]) -> threading.Lock:
        """The setup lock of the demo of a task"""
        key = (task['instmode'], task['demo'])
        with self.lock:
            return self.setup_locks.setdefault(key, threading.Lock())

    def do_setup(self, task: Dict[str, Any]) -> bool:
        """Set up one task (holding its demo's setup lock). True if its
        run can start"""
        record = task['record']
        stage = dict(level=SETUP_STAGE[0], flavour=SETUP_STAGE[1])
        record.write('stage_start', **stage)
        lock = self._setup_lock(task)
        # another task of this demo is setting up (downloading): wait
        if not lock.acquire(blocking=False):
            self.log('[{0}/{1}] waiting  {2} (data of this demo is being '
                     'set up)'.format(task['index'], len(self.tasks),
                                      task['name']))
            record.write('step_start', path=['Wait for the demo data'],
                         **stage)
            while not lock.acquire(timeout=1):
                if self.stopping.is_set():
                    record.write('step_end', path=['Wait for the demo data'],
                                 status='stopped', **stage)
                    self._fail(task, 'setup', -15)
                    record.write('stage_end', status='stopped', **stage)
                    return False
            record.write('step_end', path=['Wait for the demo data'],
                         status='complete', **stage)
        try:
            ok = self._do_setup(task)
        finally:
            lock.release()
        record.write('stage_end', status='complete' if ok else (
            'stopped' if task['status'] == 'stopped' else 'failed'),
            error=None if ok else (task.get('error') or [None])[0],
            **stage)
        return ok

    def _do_setup(self, task: Dict[str, Any]) -> bool:
        """Run pogos_setup (+ pogos_reset) of one task"""
        start = time.time()
        self.log('[{0}/{1}] setup    {2}'.format(
            task['index'], len(self.tasks), task['name']))
        self.status.step(task, 'step_start', 'Setup')
        task['record'].write('step_start', path=['pogos_setup'],
                             level=SETUP_STAGE[0], flavour=SETUP_STAGE[1])
        ok = False
        try:
            built = self.setup_cmd(task)
            task['yaml'] = built['yaml_file']
            existed = os.path.exists(task['yaml'])
            returncode = self._execute(task, 'setup', built)
            if returncode != 0:
                self._fail(task, 'setup', returncode)
            elif not os.path.isfile(task['yaml']):
                self._fail(task, 'setup', 1, 'setup did not create '
                                             '{0}'.format(task['yaml']))
            elif self.args.reset and existed:
                # earlier outputs of this demo (pogos_reset asks Y/N)
                returncode = self._execute(task, 'reset',
                                           self.reset_cmd(task),
                                           stdin_text='Y\n')
                if returncode != 0:
                    self._fail(task, 'reset', returncode)
                else:
                    ok = True
            else:
                ok = True
        except Exception as error:
            self._fail(task, 'setup', 1,
                       'setup could not start: {0}'.format(error))
        task['setup_time'] = time.time() - start
        self._step_end(task, 'Setup', ok)
        task['record'].write('step_end', path=['pogos_setup'],
                             level=SETUP_STAGE[0], flavour=SETUP_STAGE[1],
                             status='complete' if ok else 'failed',
                             error=None if ok else
                             (task.get('error') or [None])[0])
        return ok

    def do_run(self, task: Dict[str, Any]) -> None:
        """Run one task (after its setup)"""
        start = time.time()
        self.log('[{0}/{1}] run      {2}'.format(
            task['index'], len(self.tasks), task['name']))
        # pogos_run continues the task's own Status record
        run_file = task['record'].path
        task['run_record'] = os.path.basename(run_file)[:-len('.jsonl')]
        self.status.step(task, 'step_start', 'Run')
        self.status.step(task, 'step_advance', 'Run',
                         detail='run record: ' + task['run_record'])
        ok = False
        try:
            env = {ENV_RUN_LOG: task['log'], ENV_PROGRESS_FILE: run_file}
            env.update(self.stream_env(task))
            returncode = self._execute(task, 'run', self.run_cmd(task),
                                       env=env)
            if returncode != 0:
                self._fail(task, 'run', returncode)
            else:
                ok = True
        except Exception as error:
            self._fail(task, 'run', 1,
                       'run could not start: {0}'.format(error))
        task['run_time'] = time.time() - start
        self._step_end(task, 'Run', ok)
        if ok:
            task['status'] = 'complete'
            task['returncode'] = 0

    def do_task(self, task: Dict[str, Any]) -> None:
        """Set up and run one task (worker thread, its demo is busy)"""
        task['start'] = time.time()
        task['wait_time'] = task['start'] - self.started
        self.status.write('stage_start', **self.status.stage(task))
        try:
            ok = self.do_setup(task)
            if ok and self.args.setup_only:
                task['status'] = 'complete'
            elif ok:
                task['status'] = 'running'
                self.do_run(task)
        finally:
            self.close_record(task)
        status = task['status']
        self.status.write('stage_end', status=status,
                          error=(task.get('error') or [None])[0],
                          **self.status.stage(task))

    def next_task(self) -> Optional[Dict[str, Any]]:
        """
        The next task to start: the first pending task whose demo is not
        being set up right now, else the first pending task (it waits for
        that setup - its data - before its own setup)

        :return: dict or None (nothing left / stopping)
        """
        with self.lock:
            if self.stopping.is_set():
                return None
            pending = [task for task in self.tasks
                       if task['status'] == 'pending']
            if not pending:
                return None
            task = pending[0]
            for candidate in pending:
                if not self._setup_lock(candidate).locked():
                    task = candidate
                    break
            task['status'] = 'setup'
            return task

    def open_records(self) -> None:
        """Write the Status record of every task (pending)"""
        stamp = time.strftime('%Y%m%d-%H%M%S')
        plan = [dict(level=SETUP_STAGE[0], flavour=SETUP_STAGE[1], plan=[
            dict(name='pogos_setup', desc='Create the yaml and download '
                                          'the input files', children=[])])]
        for task in self.tasks:
            record = StatusRecord(os.path.join(
                self.status_dir, '{0}-{1:02d}-{2}.jsonl'.format(
                    stamp, task['index'], safe_name(task['name']))))
            task['record'] = record
            yaml_file = os.path.join(self.path, 'yamls',
                                     task['name'] + '.yaml')
            record.write('run_start', yaml=yaml_file, project=task['name'],
                         instmode=task['instmode'], kind=TASK_KIND,
                         queued=True, steps=[list(SETUP_STAGE)],
                         plans=plan, pid=os.getpid(),
                         host=socket.gethostname(), log=task['log'],
                         controller=os.path.basename(self.status.path),
                         argv='pogos_run_demos task {0}/{1}'.format(
                             task['index'], len(self.tasks)))

    def close_record(self, task: Dict[str, Any]) -> None:
        """End the Status record of a task if its pogos_run did not"""
        record = task.get('record')
        if record is None:
            return
        last = None
        try:
            with open(record.path, 'rb') as rfile:
                rfile.seek(max(0, os.path.getsize(record.path) - 65536))
                lines = rfile.read().decode('utf-8', 'replace').splitlines()
            for line in reversed(lines):
                if line.strip():
                    last = json.loads(line).get('event')
                    break
        except (OSError, ValueError):
            last = None
        if last == 'run_end':
            return
        if task['status'] == 'complete':
            record.write('run_end', status='complete')
        elif task['status'] in ['stopped', 'skipped'] or \
                self.stopping.is_set():
            record.write('run_end', status='failed',
                         error='stopped (signal 15)')
        else:
            record.write('run_end', status='failed',
                         error=(task.get('error') or ['failed'])[0])

    def worker(self) -> None:
        """One of the --cores workers: run tasks until none are left"""
        while True:
            task = self.next_task()
            if task is None:
                return
            try:
                self.do_task(task)
            except Exception as error:
                task['status'] = 'failed'
                task['error'] = ['pogos_run_demos error: {0}'.format(error)]
            self.task_done(task)

    def task_done(self, task: Dict[str, Any]) -> None:
        """Report one finished task and update the summary"""
        task['end'] = time.time()
        task['total_time'] = task['end'] - task.get('start', task['end'])
        ndone = len([t for t in self.tasks if t.get('status') in
                     DONE_STATES])
        self.log('[{0}/{1}] {2:8s} {3} ({4}) - {5}/{1} done'.format(
            task['index'], len(self.tasks), task['status'], task['name'],
            fmt_time(task['total_time']), ndone))
        self.write_summary()

    def stop(self, signum: int = signal.SIGTERM, frame: Any = None) -> None:
        """Stop everything (signal handler): kill the running tasks"""
        _ = frame
        if self.stopping.is_set():
            return
        self.stopping.set()
        self.log('Stopping (signal {0}) - killing the running tasks'.format(
            signum))
        with self.lock:
            children = list(self.children.values())
        for process in children:
            self._signal(process, signal.SIGTERM)

        # anything still alive after 5 s is killed
        def _force() -> None:
            time.sleep(5)
            for child in children:
                if child.poll() is None:
                    self._signal(child, signal.SIGKILL)

        threading.Thread(target=_force, daemon=True).start()

    def run(self) -> int:
        """Set up and run every task. Returns the number of failures"""
        self.register()
        cores = max(1, int(self.args.cores))
        self.log('{0} tasks, {1} at a time, output: {2}'.format(
            len(self.tasks), cores, self.out_dir))
        self.log('Status record: {0}'.format(self.status.path))
        if self.not_run:
            self.log('{0} demo(s) not run - no input files: {1}'.format(
                len(self.not_run), ', '.join(task['name']
                                             for task in self.not_run)))
        self.status.start(self)
        self.open_records()
        self.write_summary()
        workers = [threading.Thread(target=self.worker, daemon=True,
                                    name='demo-{0}'.format(number))
                   for number in range(min(cores, len(self.tasks)))]
        for thread in workers:
            thread.start()
        # (join with a timeout so the stop signal handler can run)
        while any(thread.is_alive() for thread in workers):
            for thread in workers:
                thread.join(timeout=0.5)
        # tasks never started (stopped)
        for task in self.tasks:
            if task['status'] == 'pending':
                task['status'] = 'skipped'
                task['error'] = ['not started (stopped)']
                self.close_record(task)
        self.finished = time.time()
        self.write_summary()
        nfail = len([t for t in self.tasks if t['status'] != 'complete'])
        if self.stopping.is_set():
            self.status.write('run_end', status='failed',
                              error='stopped (signal 15)')
        elif nfail:
            self.status.write('run_end', status='failed',
                              error='{0} of {1} demos did not complete'
                              .format(nfail, len(self.tasks)))
        else:
            self.status.write('run_end', status='complete')
        if self.manager_id is not None:
            gui_procs.finish(self.registry, self.manager_id,
                             0 if nfail == 0 else 1,
                             stopped=self.stopping.is_set())
        return nfail

    # -------------------------------------------------------------------------
    # summary
    # -------------------------------------------------------------------------
    def summary_text(self) -> str:
        """The summary table and the errors (text)"""
        counts: Dict[str, int] = dict()
        for task in self.tasks:
            counts[task['status']] = counts.get(task['status'], 0) + 1
        end = self.finished or time.time()
        lines = ['POGOS all demos run ({0})'.format(
                     'finished' if self.finished else 'in progress'),
                 '=' * 78,
                 'path:      {0}'.format(self.path),
                 'output:    {0}'.format(self.out_dir),
                 'started:   {0}'.format(time.strftime(
                     '%Y-%m-%d %H:%M:%S', time.localtime(self.started))),
                 'wall time: {0}'.format(fmt_time(end - self.started)),
                 'cores:     {0}'.format(self.args.cores),
                 'tasks:     {0} ({1})'.format(len(self.tasks), ', '.join(
                     '{0} {1}'.format(value, key)
                     for key, value in sorted(counts.items()))),
                 'not run:   {0} (no input files, see below)'.format(
                     len(self.not_run)),
                 '']
        header = '{0:>3s}  {1:9s} {2:>9s} {3:>9s} {4:>9s} {5:>9s}  {6}'
        lines.append(header.format('#', 'status', 'setup', 'wait', 'run',
                                   'total', 'demo (instrument mode: steps)'))
        lines.append('-' * 110)
        for task in self.tasks:
            status = task['status']
            if status == 'failed':
                status = 'FAILED'
            lines.append(header.format(
                str(task['index']), status,
                fmt_time(task.get('setup_time')),
                fmt_time(task.get('wait_time')),
                fmt_time(task.get('run_time')),
                fmt_time(task.get('total_time')),
                '{0}  ({1}: {2})'.format(task['name'], task['instmode'],
                                         ' + '.join(task['steps']))))
        # tasks with a step without input files (tried with --all)
        flagged = [task for task in self.tasks if not task['runnable']]
        if flagged:
            lines += ['', 'Tried with --all although a step has no input '
                          'files: ' + ', '.join(str(task['index'])
                                                 for task in flagged)]
        if self.not_run:
            lines += ['', 'Not run - a step has no input files (--all '
                          'tries them)', '=' * 78]
            for task in self.not_run:
                lines.append('{0}  ({1}: {2})'.format(
                    task['name'], task['instmode'],
                    ' + '.join(task['steps'])))
                lines += ['    - ' + problem
                          for problem in task['problems']]
        problems = [task for task in self.tasks if task.get('error')]
        if problems:
            lines += ['', 'Errors', '=' * 78]
            for task in problems:
                lines.append('[{0}] {1} - {2}'.format(
                    task['index'], task['name'], task['status']))
                lines.append('    log: {0}'.format(task['log']))
                lines += ['    | ' + line for line in task['error']]
                lines.append('')
        return '\n'.join(lines) + '\n'

    def write_summary(self) -> None:
        """Write summary.txt and summary.json (after every task)"""
        with self.lock:
            text = self.summary_text()
            keys = ['index', 'name', 'instmode', 'demo', 'steps', 'title',
                    'status', 'failed_stage', 'returncode', 'yaml', 'log',
                    'setup_time', 'wait_time', 'run_time', 'total_time',
                    'start', 'end', 'error', 'runnable', 'problems',
                    'run_record']
            data = dict(path=self.path, out_dir=self.out_dir,
                        cores=self.args.cores, started=self.started,
                        finished=self.finished,
                        not_run=[{key: task.get(key) for key in
                                  ['name', 'instmode', 'demo', 'steps',
                                   'problems']}
                                 for task in self.not_run],
                        tasks=[{key: task.get(key) for key in keys}
                               for task in self.tasks])
            try:
                for name, content in [('summary.txt', text),
                                      ('summary.json',
                                       json.dumps(data, indent=1))]:
                    path = os.path.join(self.out_dir, name)
                    with open(path + '.tmp', 'w') as sfile:
                        sfile.write(content)
                    os.replace(path + '.tmp', path)
            except OSError as error:
                print('Could not write the summary: {0}'.format(error))


def select_tasks(tasks: List[Dict[str, Any]], only: List[str],
                 exclude: List[str], steps: List[str], full: bool,
                 include_all: bool) -> tuple:
    """
    Apply the selection options to the tasks found (find_tasks) - the
    same for the command line and the pogos_gui list

    :param tasks: list of dict, see find_tasks
    :param only: list of str, --only
    :param exclude: list of str, --exclude
    :param steps: list of str, --steps (comma separated items allowed)
    :param full: bool, --full_chains
    :param include_all: bool, --all

    :return: tuple (tasks, to_run, not_run) - the selected tasks, those
             that run and those not run (no input files, without --all)
    """
    tasks = filter_tasks(tasks, only, exclude)
    tasks = filter_steps(tasks, split_items(steps))
    if full:
        tasks = full_chains(tasks, include_all)
    # tasks without input files are not run (unless --all)
    not_run = [] if include_all else [task for task in tasks
                                      if not task['runnable']]
    to_run = [task for task in tasks if task not in not_run]
    return tasks, to_run, not_run


def list_json(tasks: List[Dict[str, Any]], to_run: List[Dict[str, Any]],
              path: str, include_all: bool, steps: List[str],
              full: bool) -> Dict[str, Any]:
    """
    The --list --json result

    :return: dict(path, include_all, nrun, steps, full_chains, tasks) -
             tasks keep the find_tasks keys (no runner state)
    """
    keys = ['name', 'instmode', 'demo', 'title', 'steps', 'selection',
            'runnable', 'problems']
    return dict(path=path, include_all=include_all, nrun=len(to_run),
                steps=split_items(steps), full_chains=full,
                tasks=[{key: task.get(key) for key in keys}
                       for task in tasks])


# =============================================================================
# Define main functions
# =============================================================================
def get_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse the command line"""
    parser = argparse.ArgumentParser(
        prog='pogos_run_demos',
        description='Set up and run every POGOS demo (every reduction step '
                    'combination of every demo) and write a summary of the '
                    'timings and errors.')
    parser.add_argument('path', help='The POGOS path (GLOBAL.DATA_PATH) the '
                                     'demos are set up in (created if '
                                     'needed)')
    parser.add_argument('--cores', type=int, default=1,
                        help='Number of tasks run at the same time '
                             '(default 1) - the next one starts when one '
                             'completes or fails')
    parser.add_argument('--only', action='append', default=[],
                        help='Only tasks matching this text (demo id, '
                             'instrument mode, demo key or step - case '
                             'insensitive, repeatable)')
    parser.add_argument('--exclude', action='append', default=[],
                        help='Skip tasks matching this text (repeatable)')
    parser.add_argument('--steps', action='append', default=[],
                        help='Only use these reduction steps (comma '
                             'separated, repeatable): every combination of '
                             'them is run, tasks with any other step are '
                             'skipped. A family matches all its steps '
                             '(SORBET = SORBET.WLCA + SORBET.SLCA). '
                             'Default: every step')
    parser.add_argument('--full_chains', action='store_true',
                        help='Only the full chains: per demo only the '
                             'longest step combination(s) (e.g. '
                             'SOSSISSE+SORBET, not SOSSISSE or SORBET on '
                             'their own)')
    parser.add_argument('--list', action='store_true',
                        help='List the tasks and exit')
    parser.add_argument('--all', action='store_true',
                        help='Also try the demos where a step has no input '
                             'files (by default they are only listed)')
    parser.add_argument('--json', action='store_true',
                        help='With --list: print the tasks as one json line '
                             '(prefixed with {0})'.format(JSON_PREFIX))
    parser.add_argument('--setup_only', action='store_true',
                        help='Only set up (and download the data of) every '
                             'demo, do not run them')
    parser.add_argument('--download', choices=DOWNLOAD_MODES, default='now',
                        help='Download the online inputs during setup '
                             '(now, default) or at the start of each run')
    parser.add_argument('--demolocal', default=None,
                        help='Recursively find required demo files anywhere '
                             'below this local directory and link them into '
                             'the shared downloads directory')
    parser.add_argument('--reset', action='store_true',
                        help='Reset (pogos_reset) the outputs of demos that '
                             'were already set up in this path before '
                             'running them again')
    parser.add_argument('--timeout', type=float, default=0,
                        help='Stop a setup / run after this many seconds '
                             '(0 = never, default)')
    parser.add_argument('--stream_dir', default=None,
                        help='Stream the plots of every run to pogos_gui: '
                             'one folder per run in this directory (the '
                             'gui uses {path}/pogos_gui/plot_stream). '
                             'Default: no plots')
    parser.add_argument('--registry', default=None,
                        help='Process registry directory this tool is '
                             'recorded in (default: {path}/pogos_gui/'
                             'gui_processes, so pogos_gui on this path '
                             'shows it)')
    parser.add_argument('--no_registry', action='store_true',
                        help='Do not record this tool in a process '
                             'registry')
    parser.add_argument('--status_dir', default=None,
                        help='Directory for the run progress files '
                             '(default: {path}/pogos_gui/run_status)')
    parser.add_argument('--gui', action='store_true',
                        help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    args.path = os.path.realpath(os.path.expanduser(args.path))
    if args.demolocal:
        args.demolocal = os.path.realpath(os.path.expanduser(args.demolocal))
    if args.no_registry:
        args.registry = None
    elif args.registry is None:
        args.registry = os.path.join(args.path, 'pogos_gui',
                                     gui_procs.PROC_DIR_NAME)
    return args


def main(argv: Optional[List[str]] = None) -> int:
    """
    Set up and run every demo

    :param argv: list of str or None, the arguments (None: sys.argv)

    :return: int, 0 if every task completed, 1 otherwise (2 on bad input)
    """
    args = get_args(argv)
    if args.cores < 1:
        print('--cores must be at least 1')
        return 2
    # setup runs in the POGOS path - it refuses package folders there
    shadow = [name for name in SHADOW_DIRS
              if os.path.exists(os.path.join(args.path, name))]
    if shadow:
        print('The POGOS path contains {0} (would shadow the installed '
              'packages) - choose another path'.format('/'.join(shadow)))
        return 2
    if args.demolocal and not os.path.isdir(args.demolocal):
        print('--demolocal does not exist: {0}'.format(args.demolocal))
        return 2
    print('Finding the demos ...', flush=True)
    tasks, to_run, not_run = select_tasks(
        find_tasks(), only=args.only, exclude=args.exclude, steps=args.steps,
        full=args.full_chains, include_all=args.all)
    nbad = len([task for task in tasks if not task['runnable']])
    if args.list and args.json:
        print(JSON_PREFIX + json.dumps(list_json(
            tasks, to_run, path=args.path, include_all=args.all,
            steps=args.steps, full=args.full_chains)))
        return 0
    if args.list:
        number = 0
        for task in tasks:
            if task in to_run:
                number += 1
                prefix = '{0:3d}'.format(number)
            else:
                prefix = '  -'
            flag = '' if task['runnable'] else '  [CANNOT RUN: no inputs]'
            print('{0}  {1}{2}\n     {3} [{4}]: {5}'.format(
                prefix, task['name'], flag, task['instmode'], task['demo'],
                ' + '.join(task['steps'])))
            for problem in task['problems']:
                print('       - {0}'.format(problem))
        print('{0} tasks to run ({1} found, {2} without input files{3})'
              .format(len(to_run), len(tasks), nbad,
                      ' - included by --all' if args.all and nbad else
                      ' - not run, use --all to try them' if nbad else ''))
        return 0
    tasks = to_run
    if len(tasks) == 0:
        print('No runnable demos match the selection')
        return 2
    if args.demolocal:
        from pogos.core import file_download
        external = []
        for task in tasks:
            for fileobj in task.get('external_fileobjs', []):
                if fileobj not in external:
                    external.append(fileobj)
        try:
            choices = file_download.resolve_messlocal_duplicates(
                args.demolocal, external)
        except file_download.file_sources.FileSourceError as error:
            print(str(error), flush=True)
            return 2
        os.environ[file_download.MESSLOCAL_CHOICES_ENV] = json.dumps(choices)
    # the output directory of this run
    os.makedirs(args.path, exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    out_dir = os.path.join(args.path, RUN_DIR, stamp)
    count = 1
    while os.path.exists(out_dir):
        count += 1
        out_dir = os.path.join(args.path, RUN_DIR,
                               '{0}-{1}'.format(stamp, count))
    os.makedirs(os.path.join(out_dir, 'logs'))
    log = Logger(os.path.join(out_dir, 'run_demos.log'))
    for index, task in enumerate(tasks, start=1):
        task.update(index=index, status='pending', error=None,
                    log=os.path.join(out_dir, 'logs', '{0:02d}_{1}.log'.format(
                        index, safe_name(task['name']))))
    runner = DemoRunner(args, tasks, out_dir, log, not_run=not_run)
    signal.signal(signal.SIGTERM, runner.stop)
    signal.signal(signal.SIGINT, runner.stop)
    log('pogos_run_demos: {0}'.format(shlex.join(sys.argv)))
    nfail = runner.run()
    print()
    print(runner.summary_text())
    log('Summary: {0}'.format(os.path.join(out_dir, 'summary.txt')))
    return 0 if nfail == 0 else 1


# =============================================================================
# Start of code
# =============================================================================
if __name__ == "__main__":
    sys.exit(main())

# =============================================================================
# End of code
# =============================================================================
