#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
The POGOS browser gui (pogos_gui)

A POGOS specific application on top of the generic aperocore.gui
framework. The page has one "POGOS path" (GLOBAL.DATA_PATH) at the top -
the whole page is locked until it is set - and these tabs:

    Info       what each tab does
    Setup      pogos_setup from a form (path, project, instrument / mode,
               reduction steps, demo, data download)
    Edit       load any yaml (from {path}/yamls or anywhere on disk), edit
               it as a form or as raw text, review the diff and save;
               create a new project from it (pogos_edit)
    Run        pogos_run on this machine (single process) or as a Slurm
               batch script; edit the batch templates
    Actions    pogos_config (check / fix with a diff of the changes),
               pogos_reset (preview + typed RESET confirmation), a side
               by side diff of any two files and (Developer) set up and
               run every demo (pogos_run_demos, typed "alldemos")
    Processes  every process started from the gui (logs, stop)
    Plots      the plot images of every project (tree + gallery)
    Files      project organiser / file browser (view FITS headers,
               images and tables, delete files and projects)

Every action runs the real POGOS recipe (interactive prompts are answered
in the browser console) so the gui never duplicates POGOS logic.

Created on 2026-11-26

@author: cook
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional

from aperocore.gui import files as gui_files
from aperocore.gui import procs as gui_procs
from aperocore.gui import slurm as gui_slurm
from aperocore.gui import webapp
from aperocore.gui import yaml_outline

from pogos.core import base as pogos_base
from pogos.core import definitions
from pogos.core import progress as pogos_progress
from pogos.gui import commands
from pogos.gui import downloads as gui_downloads
from pogos.gui import layout
from pogos.gui import probe
from pogos.gui import rerun as gui_rerun
from pogos.gui import status as run_status

# =============================================================================
# Define variables
# =============================================================================
__NAME__ = 'pogos.gui.app.py'
__version__ = pogos_base.__version__
# the directory with the pogos gui page / assets
STATIC_DIR = os.path.join(os.path.dirname(__file__), 'static')
# the page template and the info markdown
TEMPLATE_PATH = os.path.join(STATIC_DIR, 'pogos_gui.html')
INFO_PATH = os.path.join(STATIC_DIR, 'pogos_info.md')
# environment variable for the supervised worker port
WORKER_ENV = 'POGOS_GUI_WORKER_PORT'
# the default port of the pogos gui
DEFAULT_PORT = 8097
# the activity log / console channels (one per page)
CHANNELS = ['setup', 'edit', 'run', 'actions', 'developer', 'processes',
            'files', 'main']
# the all-demos developer tool (Actions tab: Developer)
ALLDEMOS_MODULE = 'pogos.tools.pogos_run_demos'
# the word the user types to confirm an all-demos run (any case)
ALLDEMOS_WORD = 'alldemos'
# default batch template values for pogos_run jobs
POGOS_BATCH_DEFAULTS = dict(gui_slurm.BATCH_DEFAULTS, job_name='pogos_run',
                            time='24:00:00', cpus_per_task=8, mem='64G')
# seconds a probe may run
PROBE_TIMEOUT = 300
# the run states "Reset run records" can remove (never running ones)
RESET_STATES = ['complete', 'failed', 'stopped', 'lost']
# the run states "Retry all failed" runs again
RETRY_STATES = ['failed', 'stopped', 'lost']
# the matplotlib backend that streams figures to the Plots tab (run jobs)
STREAM_BACKEND = 'module://aperocore.gui.mpl_stream'
STREAM_ENV = 'APEROCORE_PLOT_STREAM_DIR'
# directory (inside the gui state directory) of streamed figures
STREAM_DIR = 'plot_stream'
# valid stream folder names
STREAM_RE = re.compile(r'^[\w.+-]+$')


# =============================================================================
# Define classes
# =============================================================================
def file_status(entry: Dict[str, Any]) -> Dict[str, Any]:
    """
    Check one input file parameter on disk (see probe.probe_yaml_files)

    status: ok (all files on disk), cached (in the download cache - linked
    at the run start), download (fetched at the run start), pending (online,
    nothing listed yet - fetched at the run start), missing (local files
    not on disk), chained (made by an earlier step of the run), unset (no
    file given) or error

    :param entry: dict, one probed file parameter

    :return: dict, the entry with status and files = list of dict(name,
             path, exists, link, cached)
    """
    out = dict(entry)
    directory = entry.get('directory')
    cache_dir = entry.get('cache_dir')
    files = []
    for name in entry.get('files') or []:
        path = name if os.path.isabs(name) or not directory else \
            os.path.join(directory, name)
        cpath = (os.path.join(cache_dir, os.path.basename(name))
                 if cache_dir and not os.path.isabs(name) else None)
        files.append(dict(name=name, path=path,
                          exists=os.path.exists(path),
                          link=os.path.islink(path),
                          cached=bool(cpath and os.path.exists(cpath))))
    out['files'] = files
    online = entry.get('source') in ('mast', 'pogos')
    nmiss = len([item for item in files if not item['exists']])
    if entry.get('error'):
        status = 'error'
    elif entry.get('chained'):
        status = 'chained'
    elif not entry.get('set'):
        status = 'unset'
    elif online and (len(files) == 0 or entry.get('always_download')):
        status = 'pending'
    elif nmiss == 0:
        status = 'ok'
    elif online and all(item['exists'] or item['cached'] for item in files):
        status = 'cached'
    elif online:
        status = 'download'
    else:
        status = 'missing'
    out['status'] = status
    out['nmissing'] = nmiss
    return out


class PogosGuiApp(webapp.GuiApp):
    """
    The POGOS gui application (see module doc string)
    """
    name = 'POGOS'
    template_path = TEMPLATE_PATH
    app_static_dir = STATIC_DIR
    # the icon in the top right corner (and the browser tab)
    icon_name = 'pogos_icon.ico'
    worker_env = WORKER_ENV
    channels = CHANNELS
    batch_defaults = POGOS_BATCH_DEFAULTS

    def __init__(self, path: Optional[str] = None) -> None:
        """
        Initialise the POGOS gui

        :param path: str or None, the initial POGOS path (--path)

        :return: None
        """
        # the POGOS path (None until set from the command line or browser)
        self.path: Optional[str] = None
        # cache of demo probes: (mode, steps) -> result
        self.demo_cache: Dict[str, Any] = dict()
        self.demo_lock = threading.Lock()
        # cache of the constant descriptions (tool tips) - loaded once
        self.param_info: Optional[Dict[str, Any]] = None
        self.param_lock = threading.Lock()
        # runs waiting to be retried on this machine (one at a time)
        self.retry_queue: List[Dict[str, Any]] = []
        self.retry_lock = threading.Lock()
        # the algorithm steps of every reduction step (docs page, cached)
        self.algorithm_info: Optional[Dict[str, Any]] = None
        self.algorithm_lock = threading.Lock()
        # the demo counts of every instrument mode (setup mode cards) - the
        #   probe starts with the gui so they are ready when Setup opens
        self.demo_counts: Optional[Dict[str, Any]] = None
        self.demo_counts_lock = threading.Lock()
        # one user-facing row per registered demo (Docs tab), shared with
        # the preload process so it is ready with the setup demo lists
        self.demo_catalog: Optional[Dict[str, Any]] = None
        # every demo list of every step selection (setup section 5) and
        #   the demo counts: one probe started with the gui (its modes run
        #   in parallel); once demo_ready is set a selection missing from
        #   demo_preload (of a mode in demo_loaded) has no demos
        self.demo_preload: Dict[str, Any] = dict()
        self.demo_loaded: set = set()
        self.demo_ready = threading.Event()
        # yaml input file probes (Run tab): path -> dict(stamp, result, lock)
        self.yaml_files_cache: Dict[str, Any] = dict()
        self.yaml_files_lock = threading.Lock()
        # every task pogos_run_demos finds (Run all demos page, cached -
        #   finding them takes ~20 s, the selection is applied per request)
        self._alldemos_cache: Optional[List[Dict[str, Any]]] = None
        self._alldemos_lock = threading.Lock()
        super().__init__()
        if path:
            result = self.set_path(path, create=False)
            if not result['success']:
                self.state.add_message(result['message'])
        threading.Thread(target=self.preload_demos, daemon=True,
                         name='demo-preload').start()

    def preload_demos(self) -> None:
        """
        Probe the demo counts and every demo list of every mode and cache
        them (on failure the routes fall back to probing on demand)

        :return: None
        """
        try:
            result = self._run_probe(['demos-all'])
            if 'error' in result:
                self.state.add_message('demo preload failed: ' +
                                       str(result['error'])[:300])
                return
            with self.demo_lock:
                self.demo_preload.update(result['demos'])
                self.demo_loaded.update(result['instmodes'])
            with self.demo_counts_lock:
                if self.demo_counts is None:
                    self.demo_counts = dict(counts=result['counts'])
                if self.demo_catalog is None:
                    self.demo_catalog = result.get('catalog')
        finally:
            self.demo_ready.set()

    def get_demo_counts(self) -> Dict[str, Any]:
        """
        Get the demo counts (probed once, then cached; not path dependent)

        :return: dict, see probe.probe_demo_counts (dict(error) on failure)
        """
        self.demo_ready.wait(PROBE_TIMEOUT)
        with self.demo_counts_lock:
            if self.demo_counts is None:
                result = self._run_probe(['demo-counts'])
                if 'error' in result:
                    return result
                self.demo_counts = result
            return self.demo_counts

    # -------------------------------------------------------------------------
    # framework overrides
    # -------------------------------------------------------------------------
    def state_dir(self) -> Optional[str]:
        """
        Get the gui state directory ({path}/pogos_gui)

        :return: str or None, None until the POGOS path is set
        """
        if self.path is None:
            return None
        return layout.state_dir(self.path)

    def file_roots(self) -> List[str]:
        """
        Get the directories the gui may read / delete in: the POGOS path
        (plus the data paths of its yaml files if they differ)

        :return: list of str, the roots
        """
        if self.path is None:
            return []
        roots = [self.path]
        for ypath in layout.list_yaml_files(self.path):
            data_path = layout.yaml_summary(ypath).get('data_path')
            if data_path and os.path.isdir(str(data_path)):
                real = os.path.realpath(str(data_path))
                if real not in roots:
                    roots.append(real)
        return roots

    def figure_roots(self) -> List[str]:
        """
        Get the folders interactive figures may be loaded from: only the
        plot streams this gui creates (pickles run code when loaded)

        :return: list of str, [{path}/pogos_gui/plot_stream] (empty
                 without a POGOS path)
        """
        if self.path is None:
            return []
        return [self._stream_root()]

    def artifact_roots(self) -> List[str]:
        """
        Get the directories of gui owned files (deleted with processes)

        :return: list of str, the batch script directory
        """
        if self.path is None:
            return []
        return [layout.batch_dir(self.path)]

    def page_tokens(self) -> Dict[str, str]:
        """
        Get the page template tokens

        :return: dict, token -> text
        """
        return dict(VERSION=__version__,
                    INFO=webapp.render_markdown_file(INFO_PATH),
                    PATH=json.dumps(self.path or ''))

    def state_extra(self) -> Dict[str, Any]:
        """
        Add the POGOS path to /api/state

        :return: dict, extra state values
        """
        return dict(path=self.path)

    def get_runtime_info(self) -> Dict[str, Any]:
        """
        Add the POGOS version to the runtime information

        :return: dict, the runtime information
        """
        info = super().get_runtime_info()
        info['pogos_version'] = __version__
        info['pogos_source'] = os.path.dirname(os.path.dirname(__file__))
        return info

    # -------------------------------------------------------------------------
    # routes
    # -------------------------------------------------------------------------
    def add_routes(self) -> None:
        """
        Register the POGOS routes

        :return: None
        """
        get, post = self.add_get, self.add_post
        get('/api/pogos/path', self.api_path)
        post('/api/pogos/path', self.api_set_path)
        post('/api/pogos/check_path', self.api_check_path)
        get('/api/pogos/yamls', self.api_yamls)
        get('/api/pogos/setup_choices',
            lambda req: webapp.Response.json(commands.setup_choices()))
        get('/api/pogos/demos', self.api_demos)
        get('/api/pogos/demo_catalog', self.api_demo_catalog)
        get('/api/pogos/demo_counts', self.api_demo_counts)
        get('/api/pogos/yaml_files', self.api_yaml_files)
        get('/api/pogos/param_info', self.api_param_info)
        post('/api/pogos/validate_param', self.api_validate_param)
        post('/api/pogos/yaml_order', self.api_yaml_order)
        get('/api/pogos/algorithms', self.api_algorithms)
        post('/api/pogos/project_name', self.api_project_name)
        post('/api/pogos/preview', self.api_preview)
        post('/api/pogos/setup', self.api_setup)
        get('/api/pogos/yaml', self.api_yaml_load)
        post('/api/pogos/yaml_save', self.api_yaml_save)
        get('/api/pogos/backups', self.api_backups)
        post('/api/pogos/edit', self.api_edit)
        post('/api/pogos/run', self.api_run)
        post('/api/pogos/batch', self.api_batch)
        post('/api/pogos/config', self.api_config)
        post('/api/pogos/reset_preview', self.api_reset_preview)
        post('/api/pogos/reset', self.api_reset)
        get('/api/pogos/plots', self.api_plots)
        get('/api/pogos/projects', self.api_projects)
        get('/api/pogos/project_stats', self.api_project_stats)
        post('/api/pogos/project_delete', self.api_project_delete)
        # the shared download cache (Files tab: Downloaded source data)
        get('/api/pogos/downloads', self.api_downloads)
        post('/api/pogos/downloads_delete', self.api_downloads_delete)
        post('/api/pogos/downloads_reset', self.api_downloads_reset)
        get('/api/pogos/runs', self.api_runs)
        get('/api/pogos/run', self.api_run_detail)
        get('/api/pogos/run_log', self.api_run_log)
        post('/api/pogos/run_action', self.api_run_action)
        post('/api/pogos/run_remove', self.api_run_remove)
        # run actions (Actions tab): reset records / stop all / retry
        post('/api/pogos/runs_reset', self.api_runs_reset)
        post('/api/pogos/stop_all', self.api_stop_all)
        post('/api/pogos/retry_failed', self.api_retry_failed)
        # developer actions (Actions tab): run demos and update demo code
        post('/api/pogos/alldemos_list', self.api_alldemos_list)
        post('/api/pogos/alldemos', self.api_alldemos)
        post('/api/pogos/update_demo_analyse',
             self.api_update_demo_analyse)
        post('/api/pogos/update_demo_apply', self.api_update_demo_apply)
        post('/api/pogos/gui_reset', self.api_gui_reset)
        get('/api/pogos/streams', self.api_streams)
        get('/api/pogos/stream', self.api_stream)
        post('/api/pogos/stream_remove', self.api_stream_remove)

    # -------------------------------------------------------------------------
    # helpers
    # -------------------------------------------------------------------------
    def set_path(self, path: str, create: bool = False) -> Dict[str, Any]:
        """
        Set the POGOS path

        :param path: str, the POGOS path
        :param create: bool, create it (and yamls / projects) if needed

        :return: dict(success, message, info)
        """
        info = layout.check_pogos_path(path)
        if not info['is_dir']:
            if info['exists']:
                return dict(success=False, info=info,
                            message='not a directory: ' + info['path'])
            if not create:
                return dict(success=False, info=info, missing=True,
                            message='does not exist: ' + info['path'])
            layout.make_pogos_path(info['path'])
            info = layout.check_pogos_path(info['path'])
        if not info['writable']:
            return dict(success=False, info=info,
                        message='not writable: ' + info['path'])
        self.path = info['path']
        self.demo_cache.clear()
        # pre-check the input files of every yaml (Run tab summaries)
        threading.Thread(target=self.preload_yaml_files, args=(self.path,),
                         daemon=True, name='yaml-files').start()
        message = 'POGOS path set to {0}'.format(self.path)
        self.state.add_message(message)
        self.state.bump()
        return dict(success=True, info=info, message=message)

    def _need_path(self) -> Optional[webapp.Response]:
        """
        Refuse requests while no POGOS path is set

        :return: Response or None, an error response if no path is set
        """
        if self.path is None:
            return webapp.Response.error('set the POGOS path first')
        return None

    def _start(self, channel: str, kind: str, built: Dict[str, Any],
               interactive: bool = True, stdin_text: Optional[str] = None,
               cwd: Optional[str] = None, on_done: Any = None
               ) -> webapp.Response:
        """
        Start a built command as the job of a channel

        :param channel: str, the console channel
        :param kind: str, the process kind
        :param built: dict(cmd, display, env), see commands
        :param interactive: bool, keep stdin open for browser answers
        :param stdin_text: str or None, answers written at start
        :param cwd: str or None, working directory (default POGOS path)
        :param on_done: callable or None, called with the return code

        :return: Response, json dict(started, message, display)
        """
        # gui jobs never open plot windows (run jobs stream them instead)
        env = dict(MPLBACKEND='Agg')
        env.update(built.get('env') or dict())
        jkwargs = dict(label=built['display'], cwd=cwd or self.path,
                       env=env, interactive=interactive,
                       stdin_text=stdin_text, on_done=on_done)
        result = self.jobs.start(channel, kind, built['cmd'], **jkwargs)
        result['display'] = built['display']
        return webapp.Response.json(result)

    def _run_probe(self, args: List[str]) -> Dict[str, Any]:
        """
        Run a pogos.gui.probe sub process and decode its result

        :param args: list of str, the probe arguments

        :return: dict, the probe result (dict(error) on failure)
        """
        cmd = [sys.executable, '-m', 'pogos.gui.probe'] + args
        env = dict(os.environ, PYTHONUNBUFFERED='1')
        try:
            output = subprocess.run(cmd, capture_output=True, text=True,
                                    timeout=PROBE_TIMEOUT, cwd=self.path,
                                    stdin=subprocess.DEVNULL, env=env)
        except (OSError, subprocess.SubprocessError) as error:
            return dict(error=str(error))
        for line in reversed(output.stdout.splitlines()):
            if line.startswith(probe.RESULT_PREFIX):
                return json.loads(line[len(probe.RESULT_PREFIX):])
        tail = (output.stdout + output.stderr).strip().splitlines()[-8:]
        return dict(error='probe failed:\n' + '\n'.join(tail))

    def stream_env(self, yaml_path: str, kind: str) -> Dict[str, str]:
        """
        Create the plot stream folder of a new run and the environment
        that makes its figures stream there (instead of plot windows)

        :param yaml_path: str, the yaml file being run
        :param kind: str, local or batch

        :return: dict, the environment variables
        """
        name = '{0}-{1}'.format(time.strftime('%Y%m%d-%H%M%S'),
                                gui_slurm.sanitize_template_name(
                                    os.path.splitext(
                                        os.path.basename(yaml_path))[0]))
        directory = os.path.join(layout.state_dir(self.path), STREAM_DIR,
                                 name)
        os.makedirs(directory, exist_ok=True)
        # the project of the run (the Plots tab groups streams by project)
        project = layout.yaml_summary(yaml_path).get('project')
        meta = dict(yaml=yaml_path, started=time.time(), kind=kind,
                    project=str(project) if project else None)
        with open(os.path.join(directory, 'meta.json'), 'w') as mfile:
            json.dump(meta, mfile)
        return {'MPLBACKEND': STREAM_BACKEND, STREAM_ENV: directory}

    def _stream_root(self) -> str:
        """
        Get the folder holding every plot stream

        :return: str, {path}/pogos_gui/plot_stream
        """
        return os.path.join(layout.state_dir(self.path), STREAM_DIR)

    # -------------------------------------------------------------------------
    # status routes
    # -------------------------------------------------------------------------
    def api_runs(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/runs: the recorded pogos_run runs (newest first)

        :param request: Request, the request

        :return: Response, json dict(runs)
        """
        _ = request
        missing = self._need_path()
        if missing is not None:
            return missing
        path = str(self.path)
        runs = run_status.list_runs(path)
        for run in runs:
            record = self._run_process(run)
            run['controllable'] = record is not None
            run['process_id'] = record.get('id') if record else None
        return webapp.Response.json(dict(runs=runs))

    def api_run_detail(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/run?id=: one run with its stages and sub steps

        :param request: Request, the request

        :return: Response, json run (see status.parse_run)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        run = run_status.get_run(self.path, str(request.arg('id', '')))
        if run is None:
            return webapp.Response.error('unknown run', 404)
        return webapp.Response.json(run)

    def api_run_log(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/run_log?id=&offset=: (part of) the log of a run

        :param request: Request, the request

        :return: Response, json log response (see webapp.read_log)
        """
        run_id = str(request.arg('id', ''))
        out = webapp.empty_log('run:' + run_id)
        missing = self._need_path()
        if missing is not None:
            return missing
        run = run_status.get_run(self.path, run_id)
        if run is None:
            out['error'] = 'unknown run'
            return webapp.Response.json(out)
        growing = run['status'] in ['running', 'unknown']
        out['state'] = 'running' if growing else (
            'complete' if run['status'] == 'complete' else 'failed')
        if not run.get('log'):
            out['error'] = ('no log recorded for this run (it was started '
                            'outside the gui)')
            return webapp.Response.json(out)
        rargs = [out, str(run['log']), request.int_arg('offset', -1),
                 growing]
        return webapp.Response.json(webapp.read_log(*rargs))

    def api_runs_reset(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/runs_reset {state, dry_run}: remove the finished
        run records (Status tab) and gui process records (Processes tab)
        of a state - running runs are never removed

        :param request: Request, the request

        :return: Response, json dict(success, message, runs, processes)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        state = str(request.arg('state', 'all') or 'all')
        dry_run = bool(request.arg('dry_run', False))
        states = RESET_STATES if state == 'all' else [state]
        if state != 'all' and state not in RESET_STATES:
            return webapp.Response.error('unknown state: ' + state)
        # the Status records
        run_ids = [run['id'] for run in run_status.list_runs(self.path)
                   if run['status'] in states]
        # the Processes records ("finished" = a Slurm job that ended)
        proc_dir = self.proc_dir()
        proc_ids = []
        if proc_dir is not None:
            data = webapp.get_process_data(proc_dir)
            proc_ids = [row['id'] for row in data['processes']
                        if row['status'] in states
                        or (state == 'all' and row['status'] == 'finished')]
        if dry_run:
            message = ('Reset dry run ({0}): would remove {1} run record(s) '
                       'and {2} process record(s)')
            message = message.format(state, len(run_ids), len(proc_ids))
            return webapp.Response.json(dict(success=True, message=message,
                                             runs=len(run_ids),
                                             processes=len(proc_ids)))
        nruns = run_status.remove_runs(self.path, run_ids)
        nprocs = 0
        if proc_dir is not None and proc_ids:
            nprocs = gui_procs.remove(proc_dir, proc_ids,
                                      artifact_roots=self.artifact_roots())
        message = ('Reset ({0}): removed {1} run record(s) and {2} process '
                   'record(s)').format(state, nruns, nprocs)
        self.state.add_message(message, 'actions')
        self.state.bump()
        return webapp.Response.json(dict(success=True, message=message,
                                         runs=nruns, processes=nprocs))

    def api_stop_all(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/stop_all {dry_run}: stop every running process the
        gui started (local runs and Slurm jobs) - their runs are recorded
        as stopped; queued retries are dropped

        :param request: Request, the request

        :return: Response, json dict(success, message, stopped)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        proc_dir = self.proc_dir()
        if proc_dir is None:
            return webapp.Response.error('no working directory set')
        data = webapp.get_process_data(proc_dir)
        ids = [row['id'] for row in data['processes']
               if row['status'] in ['running', 'pending']]
        path = str(self.path)
        stopped_runs = []
        for run in run_status.list_runs(path):
            if run['status'] not in ['running', 'pending', 'unknown']:
                continue
            record = self._run_process(run)
            if record is not None and record.get('id') in ids:
                stopped_runs.append(run)
        if request.arg('dry_run', False):
            message = 'Stop all dry run: would stop {0} process(es)'.format(
                len(ids))
            return webapp.Response.json(dict(success=True, message=message,
                                             stopped=len(ids)))
        # nothing queued may start after a stop
        with self.retry_lock:
            dropped = len(self.retry_queue)
            del self.retry_queue[:]
        result = webapp.action_process(proc_dir, 'stop', ids,
                                       artifact_roots=self.artifact_roots())
        if result['success']:
            for run in stopped_runs:
                run_status.mark_stopped(path, run['id'])
        message = result['message'] + (' ({0} queued retry(s) dropped)'
                                       .format(dropped) if dropped else '')
        self.state.add_message(message, 'actions')
        self.state.bump()
        return webapp.Response.json(dict(result, message=message,
                                         stopped=len(ids)))

    def retry_candidates(self) -> List[Dict[str, Any]]:
        """
        Get the runs "Retry all failed" would run again: per yaml file the
        newest run, if it failed / was stopped / was lost and no run of that
        yaml is running now

        :return: list of dict(yaml, accept_old, slurm_job, status, batch)
                 where batch is the process record of a Slurm run (None for
                 a run on this machine)
        """
        runs = run_status.list_runs(self.path)
        newest: Dict[str, Dict[str, Any]] = dict()
        active = set()
        for run in runs:
            yaml_path = run.get('yaml')
            # only pogos_run records (not e.g. the pogos_run_demos one)
            if not yaml_path or run.get('kind'):
                continue
            if run['status'] in ['running', 'pending', 'unknown']:
                active.add(yaml_path)
            # runs are newest first
            newest.setdefault(yaml_path, run)
        # the Slurm job of each batch run (its template / options)
        batch_records: Dict[str, Dict[str, Any]] = dict()
        proc_dir = self.proc_dir()
        if proc_dir is not None:
            for record in gui_procs.load_all(proc_dir):
                for job in record.get('slurm_jobs') or []:
                    batch_records[str(job)] = record
        out = []
        for yaml_path, run in newest.items():
            if run['status'] not in RETRY_STATES or yaml_path in active:
                continue
            if not os.path.isfile(yaml_path):
                continue
            record = batch_records.get(str(run.get('slurm_job')))
            out.append(dict(yaml=yaml_path, status=run['status'],
                            slurm_job=run.get('slurm_job'),
                            accept_old=bool(run.get('accept_old')),
                            batch=record if run.get('slurm_job') else None))
        return out

    def api_retry_failed(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/retry_failed {dry_run}: run every failed / stopped /
        lost run again the way it ran - Slurm runs are submitted again
        (same batch template), runs on this machine run one after another
        in the Run console

        :param request: Request, the request

        :return: Response, json dict(success, message, batch, local, runs)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        candidates = self.retry_candidates()
        batch_only = bool(request.arg('batch_only', False))
        batch = candidates if batch_only else [
            item for item in candidates if item['batch'] is not None
            or item['slurm_job']]
        local = [] if batch_only else [
            item for item in candidates if item not in batch]
        names = [os.path.basename(item['yaml']) for item in candidates]
        if request.arg('dry_run', False):
            message = ('Retry dry run: would submit {0} Slurm job(s) and run '
                       '{1} run(s) on this machine').format(len(batch),
                                                           len(local))
            return webapp.Response.json(dict(success=True, message=message,
                                             batch=len(batch),
                                             local=len(local), runs=names))
        if not candidates:
            return webapp.Response.json(dict(success=True, runs=[],
                                             message='No failed runs to '
                                                     'retry'))
        messages = []
        # Slurm runs: a new script with the same template / options
        for item in batch:
            record = item['batch'] or dict()
            out = self.batch_job(dict(
                yaml=item['yaml'], submit=True,
                template=record.get('template') or 'default',
                accept_old=record.get('accept_old', item['accept_old'])))
            messages.append(out.get('message', ''))
        # runs on this machine: one after another in the Run console
        if local:
            if self.jobs.running('run'):
                messages.append('{0} run(s) on this machine not retried: a '
                                'run is already in the Run console'
                                ''.format(len(local)))
            else:
                with self.retry_lock:
                    self.retry_queue.extend(local)
                self._retry_next()
                messages.append('{0} run(s) on this machine retried one '
                                'after another in the Run console'
                                ''.format(len(local)))
        message = 'Retry all failed: ' + '; '.join(m for m in messages if m)
        self.state.add_message(message, 'actions')
        self.state.bump()
        return webapp.Response.json(dict(success=True, message=message,
                                         batch=len(batch), local=len(local),
                                         runs=names))

    def _retry_next(self, returncode: Optional[int] = None) -> None:
        """
        Start the next queued local retry (called again when it finishes)

        :param returncode: int or None, the return code of the previous
                           retry (unused - every queued run is retried)

        :return: None
        """
        _ = returncode
        with self.retry_lock:
            if not self.retry_queue:
                return
            item = self.retry_queue.pop(0)
        form = dict(yaml=item['yaml'], accept_old=item['accept_old'])
        try:
            built = self._build('run', form)
        except commands.CommandError as error:
            self.state.add_message('Retry of {0} not started: {1}'.format(
                os.path.basename(item['yaml']), error), 'actions')
            self._retry_next()
            return
        stream_yaml = item.get('source_yaml') or item['yaml']
        built['env'] = dict(built['env'], **self.stream_env(stream_yaml,
                                                             'local'))
        if item.get('status_file'):
            built['env'][pogos_progress.ENV_FILE] = item['status_file']
            built['env'][pogos_progress.ENV_SOURCE_YAML] = stream_yaml
        self._start('run', 'run', built, on_done=self._retry_next)

    def _run_process(self, run: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Find the gui process record that owns one status run

        :param run: dict, a parsed POGOS run status

        :return: dict or None, the matching process registry record
        """
        proc_dir = self.proc_dir()
        if proc_dir is None:
            return None
        run_job = str(run.get('slurm_job') or '')
        run_pid = run.get('pid')
        for record in gui_procs.load_all(proc_dir):
            jobs = [str(job) for job in record.get('slurm_jobs') or []]
            if run_job and run_job in jobs:
                return record
            if (run_pid is not None and record.get('pid') == run_pid and
                    record.get('host') == run.get('host')):
                return record
        return None

    def _queue_local_run(self, item: Dict[str, Any]) -> None:
        """Queue one local restart until the Run console is available."""
        with self.retry_lock:
            self.retry_queue.append(item)

        def start_when_idle() -> None:
            # The stop call waits for the child to exit, but the worker that
            # owns the Run console can take a moment to update its state.
            for _ in range(100):
                if not self.jobs.running('run'):
                    self._retry_next()
                    return
                time.sleep(0.1)
            self.state.add_message('Restart queued: the Run console is '
                                   'still busy', 'run')
            self.state.bump()

        threading.Thread(target=start_when_idle, daemon=True,
                         name='pogos-run-restart').start()

    def api_run_action(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/run_action {id, action, batch_only}: stop,
        restart or remove one Status record

        Restart always runs only the selected yaml. By default a local
        restart runs in the Run console; batch_only submits a fresh single
        Slurm job with the selected run's template when one is known.

        :param request: Request, the request

        :return: Response, json dict(success, message)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        path = str(self.path)
        run = run_status.get_run(path, str(request.arg('id', '')))
        if run is None:
            return webapp.Response.error('unknown run', 404)
        action = str(request.arg('action', ''))
        active = run['status'] in ['running', 'pending', 'unknown']
        if action in ['rerun', 'rerun_from']:
            if active:
                return webapp.Response.error('Finish or stop the active run '
                                             'before rerunning a flavour.')
            level = str(request.arg('level', ''))
            flavour = str(request.arg('flavour', ''))
            stage = next((item for item in run.get('steps') or []
                          if item.get('level') == level
                          and item.get('flavour') == flavour), None)
            if stage is None:
                return webapp.Response.error('Unknown flavour stage: {0} / '
                                             '{1}'.format(level, flavour))
            rerun = stage.get('rerun') or dict()
            if not rerun.get('available', False):
                return webapp.Response.error(rerun.get(
                    'reason', 'This flavour is not available for rerun.'))
            yaml_path = run.get('source_yaml') or run.get('yaml')
            if not yaml_path or not os.path.isfile(str(yaml_path)):
                return webapp.Response.error('The source yaml no longer '
                                             'exists; cannot rerun.')
            try:
                temporary = gui_rerun.create_yaml(
                    str(yaml_path), run.get('steps') or [], level, flavour,
                    action == 'rerun_from')
            except (OSError, ValueError) as error:
                return webapp.Response.error(str(error))
            source_yaml = run.get('yaml')
            form = dict(yaml=temporary, source_yaml=source_yaml,
                        status_file=run_status.run_path(path, run['id']),
                        accept_old=bool(run.get('accept_old')),
                        stream_plots=True)
            mode = (f'from {flavour} onward' if action == 'rerun_from'
                    else flavour)
            if bool(request.arg('batch_only', False)):
                form.update(submit=True,
                            template=(self._run_process(run) or {}).get(
                                'template') or 'default')
                result = self.batch_job(form)
                if not result.get('success'):
                    shutil.rmtree(os.path.dirname(temporary),
                                  ignore_errors=True)
                    return webapp.Response.error(result.get(
                        'message', 'Flavour rerun failed'))
                message = ('Submitted flavour rerun ({0}) via batch: {1}'
                           .format(mode, run.get('yaml_name')))
            else:
                self._queue_local_run(form)
                message = 'Queued flavour rerun ({0}): {1}'.format(
                    mode, run.get('yaml_name'))
            self.state.add_message(message, 'run')
            self.state.bump()
            return webapp.Response.json(dict(success=True, message=message))
        if action == 'remove':
            removed = run_status.remove_runs(path, [run['id']])
            if not removed:
                return webapp.Response.error('stop a running run before '
                                             'removing it')
            message = 'Removed run record: {0}'.format(run['yaml_name'])
            self.state.add_message(message, 'processes')
            self.state.bump()
            return webapp.Response.json(dict(success=True, message=message,
                                             removed=removed))
        if action not in ['stop', 'restart']:
            return webapp.Response.error('unknown run action: ' + action)
        if active and run.get('kind'):
            return webapp.Response.error('An active task of a larger run '
                                         'must be controlled from Processes')
        record = self._run_process(run)
        if active and record is None:
            return webapp.Response.error('This run was not started by this '
                                         'gui, so it cannot be controlled')
        if active:
            if record is None:
                return webapp.Response.error('No controllable process was '
                                             'found for this run')
            proc_dir = self.proc_dir()
            if proc_dir is None:
                return webapp.Response.error('no process directory set')
            result = webapp.action_process(proc_dir, 'stop', [record['id']],
                                           self.artifact_roots())
            if not result['success']:
                return webapp.Response.error(result['message'])
            run_status.mark_stopped(path, run['id'])
            if action == 'stop':
                self.state.add_message(result['message'], 'actions')
                self.state.bump()
                return webapp.Response.json(result)
        elif action == 'stop':
            return webapp.Response.error('run is not active')
        yaml_path = run.get('yaml')
        if not yaml_path:
            return webapp.Response.error('This run does not contain a '
                                         'single restartable yaml')
        if not os.path.isfile(str(yaml_path)):
            return webapp.Response.error('yaml file no longer exists: {0}'
                                         .format(yaml_path))
        form = dict(yaml=yaml_path, accept_old=bool(run.get('accept_old')),
                    stream_plots=True)
        if bool(request.arg('batch_only', False)):
            form.update(submit=True,
                        template=(record or {}).get('template') or 'default')
            result = self.batch_job(form)
            if not result.get('success'):
                return webapp.Response.error(result.get('message',
                                                        'restart failed'))
            return webapp.Response.json(dict(result, success=True,
                                             message='Restarted once via '
                                                     'batch: ' +
                                                     run['yaml_name']))
        self._queue_local_run(form)
        message = 'Restarted once on this machine: {0}'.format(
            run['yaml_name'])
        self.state.add_message(message, 'run')
        self.state.bump()
        return webapp.Response.json(dict(success=True, message=message))

    def api_run_remove(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/run_remove {ids}: remove finished run records

        :param request: Request, the request

        :return: Response, json dict(removed, message)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        ids = request.arg('ids', []) or []
        removed = run_status.remove_runs(self.path, [str(i) for i in ids])
        message = 'Removed {0} run record(s)'.format(removed)
        self.state.add_message(message, 'processes')
        return webapp.Response.json(dict(removed=removed, message=message))

    # -------------------------------------------------------------------------
    # plot stream routes
    # -------------------------------------------------------------------------
    def api_streams(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/streams: the plot streams (one per run, newest
        first)

        :param request: Request, the request

        :return: Response, json dict(streams)
        """
        _ = request
        missing = self._need_path()
        if missing is not None:
            return missing
        root = self._stream_root()
        streams = []
        if os.path.isdir(root):
            for name in sorted(os.listdir(root), reverse=True):
                folder = os.path.join(root, name)
                if not os.path.isdir(folder):
                    continue
                meta = dict()
                try:
                    with open(os.path.join(folder, 'meta.json')) as mfile:
                        meta = json.load(mfile)
                except (OSError, ValueError):
                    meta = dict()
                index = os.path.join(folder, 'index.jsonl')
                count, newest, flavours = 0, None, set()
                if os.path.exists(index):
                    with open(index) as ifile:
                        for line in ifile:
                            count += 1
                            try:
                                entry = json.loads(line)
                            except (TypeError, ValueError):
                                continue
                            step = entry.get('step')
                            flavour = step.get('flavour') if isinstance(
                                step, dict) else None
                            if flavour:
                                flavours.add(str(flavour))
                    newest = os.path.getmtime(index)
                # older streams did not record their project: ask the yaml
                project = meta.get('project')
                if not project and meta.get('yaml'):
                    project = layout.yaml_summary(
                        str(meta['yaml'])).get('project')
                streams.append(dict(name=name, count=count, newest=newest,
                                    yaml=meta.get('yaml'),
                                    started=meta.get('started'),
                                    kind=meta.get('kind'), flavours=sorted(flavours),
                                    project=str(project) if project
                                    else None))
        return webapp.Response.json(dict(streams=streams))

    def api_stream(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/stream?name=&since=: the figures of one stream
        (since = the number of figures the browser already has)

        :param request: Request, the request

        :return: Response, json dict(name, figures, total)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        name = str(request.arg('name', ''))
        if not STREAM_RE.match(name):
            return webapp.Response.error('invalid stream')
        folder = os.path.join(self._stream_root(), name)
        index = os.path.join(folder, 'index.jsonl')
        figures = []
        if os.path.exists(index):
            with open(index) as ifile:
                for line in ifile:
                    try:
                        entry = json.loads(line)
                    except ValueError:
                        continue
                    if entry.get('file'):
                        entry['path'] = os.path.join(folder, entry['file'])
                    # the pickled figure (interactive zoom / pan)
                    if entry.get('figure'):
                        entry['figure_path'] = os.path.join(
                            folder, entry['figure'])
                    figures.append(entry)
        since = max(0, request.int_arg('since', 0))
        return webapp.Response.json(dict(name=name, total=len(figures),
                                         figures=figures[since:]))

    def api_stream_remove(self, request: webapp.Request
                          ) -> webapp.Response:
        """
        POST /api/pogos/stream_remove {names}: delete plot streams

        :param request: Request, the request

        :return: Response, json dict(success, message)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        names = [str(name) for name in request.arg('names', []) or []
                 if STREAM_RE.match(str(name))]
        paths = [os.path.join(self._stream_root(), name) for name in names]
        result = gui_files.delete_paths(paths, [self._stream_root()])
        return webapp.Response.json(result)

    # -------------------------------------------------------------------------
    # gui reset
    # -------------------------------------------------------------------------
    def busy_processes(self) -> List[str]:
        """
        Get what the gui still runs (gui jobs and registered processes that
        are running / pending) - a gui reset waits for them

        :return: list of str, labels of the busy jobs / processes
        """
        busy = [str(job.get('label') or channel)
                for channel, job in list(self.jobs.jobs.items())
                if job.get('running')]
        proc_dir = self.proc_dir()
        records = gui_procs.load_all(proc_dir) if proc_dir else []
        jobs = [job for record in records
                for job in record.get('slurm_jobs') or []]
        slurm = gui_procs.slurm_states(jobs) if jobs else None
        for record in records:
            if gui_procs.proc_status(record, slurm) in ['running',
                                                         'pending']:
                busy.append(str(record.get('label') or record.get('id')))
        return busy

    def api_gui_reset(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/gui_reset {confirm}: forget everything the gui
        made - delete {path}/pogos_gui (logs, run records, plot streams,
        batch scripts, yaml backups, process registry) and clear the
        in-memory activity / jobs / caches. The projects, downloads and
        yaml files are kept. Refused while something is running.

        :param request: Request, the request

        :return: Response, json dict(success, message)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        if str(request.arg('confirm', '')).strip().lower() != 'reset':
            return webapp.Response.error('type RESET to confirm')
        busy = self.busy_processes()
        if busy:
            return webapp.Response.error(
                'still running (stop or wait for them first): ' +
                ', '.join(busy[:10]) + (' ...' if len(busy) > 10 else ''))
        state = layout.state_dir(self.path)
        result = dict(success=True, message='nothing to delete')
        if os.path.exists(state):
            result = gui_files.delete_paths([state], [self.path])
            if not result['success']:
                return webapp.Response.json(result)
        # the in-memory state (as if the gui was just started)
        with self.jobs.lock:
            self.jobs.jobs.clear()
            self.jobs.processes.clear()
        with self.state.lock:
            self.state.messages.clear()
            for history in self.state.activity_messages.values():
                history.clear()
        with self.retry_lock:
            self.retry_queue.clear()
        with self.yaml_files_lock:
            self.yaml_files_cache.clear()
        self.demo_cache.clear()
        self.state.add_message('GUI reset: deleted ' + state, 'actions')
        self.state.bump()
        return webapp.Response.json(dict(
            success=True, message='GUI reset - deleted ' + state +
            ' (projects, downloads and yaml files kept)'))

    # -------------------------------------------------------------------------
    # path routes
    # -------------------------------------------------------------------------
    def api_path(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/path: the current POGOS path and its layout

        :param request: Request, the request

        :return: Response, json dict(path, info)
        """
        _ = request
        info = None if self.path is None else (
            layout.check_pogos_path(self.path))
        return webapp.Response.json(dict(path=self.path, info=info))

    def api_check_path(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/check_path {path}: describe a candidate path

        :param request: Request, the request

        :return: Response, json (see layout.check_pogos_path)
        """
        path = str(request.arg('path', '') or '').strip()
        if path == '':
            return webapp.Response.error('enter a path')
        return webapp.Response.json(layout.check_pogos_path(path))

    def api_set_path(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/path {path, create}: set the POGOS path

        :param request: Request, the request

        :return: Response, json dict(success, message, info)
        """
        path = str(request.arg('path', '') or '').strip()
        if path == '':
            return webapp.Response.error('enter a path')
        create = bool(request.arg('create', False))
        return webapp.Response.json(self.set_path(path, create=create))

    # -------------------------------------------------------------------------
    # yaml routes
    # -------------------------------------------------------------------------
    def api_yamls(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/yamls: the yaml files in {path}/yamls (summaries)

        :param request: Request, the request

        :return: Response, json dict(yamls, directory)
        """
        _ = request
        missing = self._need_path()
        if missing is not None:
            return missing
        yamls = [layout.yaml_summary(ypath)
                 for ypath in layout.list_yaml_files(self.path)]
        return webapp.Response.json(dict(yamls=yamls,
                                         directory=layout.yaml_dir(
                                             self.path)))

    def api_yaml_load(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/yaml?path=: load a yaml file (any path on disk)

        :param request: Request, the request

        :return: Response, json dict(path, text, mtime, summary, error)
        """
        path = str(request.arg('path', '') or '')
        try:
            data = gui_files.read_text(path, None)
        except gui_files.FileAccessError as error:
            return webapp.Response.error(str(error))
        if data.get('error'):
            return webapp.Response.error(data['error'])
        data['summary'] = layout.yaml_summary(data['path'])
        return webapp.Response.json(data)

    def api_yaml_save(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/yaml_save {path, text, mtime, force}: save a yaml
        file (a backup of the previous version is kept); refuses if the
        file changed on disk since it was loaded (mtime) unless forced

        :param request: Request, the request

        :return: Response, json dict(success, message, path, backup, mtime)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        path = os.path.realpath(os.path.expanduser(
            str(request.arg('path', '') or '')))
        text = str(request.arg('text', ''))
        if not any(path.endswith(ext) for ext in layout.YAML_EXTS):
            return webapp.Response.error('only .yaml / .yml files can be '
                                         'saved here')
        loaded = request.arg('mtime', None)
        if (os.path.exists(path) and loaded is not None
                and not request.arg('force', False)):
            if abs(os.path.getmtime(path) - float(loaded)) > 1e-3:
                return webapp.Response.json(dict(
                    success=False, conflict=True,
                    message='the file changed on disk since it was loaded '
                            '- reload it (or save anyway)'))
        wkwargs = dict(backup_dir=layout.backup_dir(self.path))
        result = gui_files.write_text(path, text, None, **wkwargs)
        message = 'Saved {0}'.format(path)
        if result['backup']:
            message += ' (backup: {0})'.format(
                os.path.basename(result['backup']))
        self.state.add_message(message, 'edit')
        self.state.bump()
        return webapp.Response.json(dict(success=True, message=message,
                                         path=path, backup=result['backup'],
                                         mtime=os.path.getmtime(path)))

    def api_backups(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/backups?path=: the gui backups of a yaml file

        :param request: Request, the request

        :return: Response, json dict(backups)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        path = str(request.arg('path', '') or '')
        return webapp.Response.json(dict(
            backups=layout.list_backups(self.path, path)))

    # -------------------------------------------------------------------------
    # setup routes
    # -------------------------------------------------------------------------
    def api_demos(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/demos?instmode=&steps=: the demos pogos_setup offers
        (steps: json dict level -> list of step names)

        :param request: Request, the request

        :return: Response, json (see probe.probe_demos)
        """
        instmode = str(request.arg('instmode', '') or '')
        try:
            selection = json.loads(str(request.arg('steps', '{}') or '{}'))
            modes = commands.demo_modes(instmode, selection)
        except (ValueError, commands.CommandError) as error:
            return webapp.Response.error(str(error))
        key = '{0}|{1}'.format(instmode, ','.join(modes))
        # the start up preload (wait for it if it is still running)
        self.demo_ready.wait(PROBE_TIMEOUT)
        with self.demo_lock:
            if key in self.demo_preload:
                return webapp.Response.json(self.demo_preload[key])
            if instmode in self.demo_loaded:
                return webapp.Response.json(dict(instmode=instmode,
                                                 steps=modes, demos=[]))
            if key not in self.demo_cache:
                pargs = ['demos', '--instmode=' + instmode,
                         '--steps=' + ','.join(modes)]
                result = self._run_probe(pargs)
                if 'error' in result:
                    return webapp.Response.error(result['error'])
                self.demo_cache[key] = result
            return webapp.Response.json(self.demo_cache[key])

    def api_demo_catalog(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/demo_catalog: every registered demo for the Docs tab

        :param request: Request, the request

        :return: Response, json (see probe.probe_demo_catalog)
        """
        refresh = str(request.arg('refresh', '') or '').lower() in (
            '1', 'true', 'yes')
        self.demo_ready.wait(PROBE_TIMEOUT)
        with self.demo_counts_lock:
            if refresh:
                self.demo_catalog = None
                self.demo_counts = None
                with self.demo_lock:
                    self.demo_preload.clear()
                    self.demo_loaded.clear()
                    self.demo_cache.clear()
            if self.demo_catalog is None:
                result = self._run_probe(['demo-catalog'])
                if 'error' in result:
                    return webapp.Response.error(result['error'])
                self.demo_catalog = result
            return webapp.Response.json(self.demo_catalog)

    def api_demo_counts(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/demo_counts: the number of demos (object x flavour
        combination) of every instrument mode, for the setup mode cards

        :param request: Request, the request

        :return: Response, json (see probe.probe_demo_counts)
        """
        _ = request
        result = self.get_demo_counts()
        if 'error' in result:
            return webapp.Response.error(result['error'])
        return webapp.Response.json(result)

    def demo_for_project(self, project: Any) -> Optional[Dict[str, Any]]:
        """
        Find the preloaded demo a project name comes from (if any)

        :param project: str or None, the yaml project name

        :return: dict or None, the demo (see probe.probe_demos)
        """
        if not project:
            return None
        # the demo lists load with the gui (a few seconds)
        self.demo_ready.wait(PROBE_TIMEOUT)
        with self.demo_lock:
            for result in self.demo_preload.values():
                for demo in result['demos']:
                    if demo.get('project') == project:
                        return dict(demo, instmode=result['instmode'])
        return None

    def yaml_files_probe(self, yaml_path: str) -> Dict[str, Any]:
        """
        The (cached) input file probe of one yaml (see probe_yaml_files)

        :param yaml_path: str, the absolute yaml path

        :return: dict, the probe result (dict(error) on failure)
        """
        try:
            info = os.stat(yaml_path)
        except OSError as error:
            return dict(error=str(error))
        stamp = (info.st_mtime, info.st_size)
        with self.yaml_files_lock:
            entry = self.yaml_files_cache.get(yaml_path)
            if entry is None:
                entry = self.yaml_files_cache[yaml_path] = dict(
                    stamp=None, result=None, lock=threading.Lock())
        # one probe per yaml at a time (others wait for its result)
        with entry['lock']:
            if entry['stamp'] != stamp:
                result = self._run_probe(['yaml-files',
                                          '--yamlfile=' + yaml_path])
                if 'error' in result:
                    return result
                entry['stamp'], entry['result'] = stamp, result
            return entry['result']

    def preload_yaml_files(self, path: str) -> None:
        """
        Probe the input files of every yaml of a POGOS path (two at a time)
        so the Run tab summaries are ready when a yaml is chosen

        :param path: str, the POGOS path

        :return: None
        """
        yamls = [os.path.realpath(ypath)
                 for ypath in layout.list_yaml_files(path)]
        lock = threading.Lock()

        def _worker() -> None:
            while self.path == path:
                with lock:
                    if not yamls:
                        return
                    ypath = yamls.pop(0)
                self.yaml_files_probe(ypath)

        workers = [threading.Thread(target=_worker, daemon=True)
                   for _ in range(2)]
        for worker in workers:
            worker.start()

    def api_yaml_files(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/yaml_files?yaml=: the Run tab summary of a yaml - its
        summary, the demo it comes from (if known) and the status of every
        input file of its enabled steps (probed once per yaml version, the
        disk is checked on every call)

        :param request: Request, the request

        :return: Response, json dict(summary, demo, version_ok,
                 download_dir, files, counts)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        try:
            yaml_path = commands._check_yaml(request.arg('yaml', ''))
        except commands.CommandError as error:
            return webapp.Response.error(str(error))
        result = self.yaml_files_probe(yaml_path)
        if 'error' in result:
            return webapp.Response.error(result['error'])
        files = [file_status(entry) for entry in result['files']]
        counts: Dict[str, int] = dict()
        for entry in files:
            counts[entry['status']] = counts.get(entry['status'], 0) + 1
        summary = layout.yaml_summary(yaml_path)
        return webapp.Response.json(dict(
            summary=summary, demo=self.demo_for_project(summary['project']),
            version_ok=result['version_ok'],
            download_dir=result['download_dir'], files=files, counts=counts))

    def api_param_info(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/param_info: the description / type / default /
        options of every POGOS constant (the gui shows them as tool tips
        on setup fields and edit parameters) - probed once and cached

        :param request: Request, the request

        :return: Response, json dict(params=key -> info)
        """
        _ = request
        with self.param_lock:
            if self.param_info is None:
                result = self._run_probe(['params'])
                if 'error' in result:
                    return webapp.Response.error(result['error'])
                self.param_info = result
            return webapp.Response.json(self.param_info)

    def api_validate_param(self, request: webapp.Request) -> webapp.Response:
        """POST a form value and validate it with its CDict constant."""
        key = str(request.arg('key', '') or '')
        kind = str(request.arg('kind', 'scalar') or 'scalar')
        result = probe.validate_param(key, request.arg('value', None), kind)
        return webapp.Response.json(result)

    def api_yaml_order(self, request: webapp.Request) -> webapp.Response:
        """Order top-level YAML sections to the POGOS reduction workflow."""
        text = str(request.arg('text', '') or '')
        keys = ['GLOBAL', 'RUN'] + list(definitions.parameter_namespaces())
        ordered = yaml_outline.order_top_level(text, keys)
        return webapp.Response.json(dict(text=ordered))

    def api_algorithms(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/algorithms: the algorithm steps (progress plans) of
        every reduction step for the docs page - probed once and cached
        (it loads the reduction backends: a few seconds)

        :param request: Request, the request

        :return: Response, json (see probe.probe_algorithms)
        """
        _ = request
        with self.algorithm_lock:
            if self.algorithm_info is None:
                result = self._run_probe(['algorithms'])
                if 'error' in result:
                    return webapp.Response.error(result['error'])
                self.algorithm_info = result
            return webapp.Response.json(self.algorithm_info)

    def api_project_name(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/project_name {name}: validate a project name

        :param request: Request, the request

        :return: Response, json dict(valid, error, exists)
        """
        name = str(request.arg('name', '') or '')
        error = commands.validate_project_name(name)
        exists = False
        if error is None and self.path is not None:
            exists = os.path.isdir(layout.project_dir(self.path, name))
        return webapp.Response.json(dict(valid=error is None, error=error,
                                         exists=exists))

    def _build(self, action: str, form: Dict[str, Any]) -> Dict[str, Any]:
        """
        Build the command of one gui action from its form

        :param action: str, setup / edit / run / config_check / config_fix
                       / reset / batch
        :param form: dict, the form values

        :raises CommandError: for invalid forms

        :return: dict(cmd, display, env, ...) see commands
        """
        yaml_path = form.get('yaml')
        accept_old = bool(form.get('accept_old'))
        # runs from the gui show (stream) their plots unless unticked
        stream = stream_plots(form)
        if action == 'setup':
            return commands.setup_command(self.path, form)
        if action == 'edit':
            answers = form if form.get('interactive') is False else None
            return commands.edit_command(yaml_path, answers)
        if action == 'run':
            return commands.run_command(yaml_path, accept_old, stream)
        if action in ['config_check', 'config_fix']:
            return commands.config_command(yaml_path,
                                           action == 'config_check')
        if action == 'reset':
            return commands.reset_command(yaml_path, accept_old)
        if action == 'batch':
            built = commands.batch_lines(yaml_path, accept_old, self.path,
                                         stream)
            built['display'] = 'sbatch <script running: {0}>'.format(
                built['display'])
            return built
        raise commands.CommandError('unknown action: ' + str(action))

    def api_preview(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/preview {action, form}: the cli equivalent of an
        action (or why the form is not valid yet - errors lists every
        problem)

        :param request: Request, the request

        :return: Response, json dict(display, error)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        form = request.arg('form', dict()) or dict()
        try:
            built = self._build(str(request.arg('action', '')), form)
        except commands.CommandError as error:
            # every problem on its own line (setup lists them all)
            errors = [line for line in str(error).splitlines() if line]
            return webapp.Response.json(dict(display='', error=str(error),
                                             errors=errors))
        return webapp.Response.json(dict(display=built['display'],
                                         error=None, errors=[],
                                         yaml_file=built.get('yaml_file')))

    def api_setup(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/setup {form}: run pogos_setup (interactive console)

        :param request: Request, the request

        :return: Response, json dict(started, message, display)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        try:
            built = self._build('setup', request.arg('form', dict()) or {})
        except commands.CommandError as error:
            return webapp.Response.error(str(error))
        os.makedirs(built['cwd'], exist_ok=True)
        return self._start('setup', 'setup', built, cwd=built['cwd'])

    def api_edit(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/edit {yaml}: new project from a yaml (pogos_edit)

        :param request: Request, the request

        :return: Response, json dict(started, message, display)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        body = dict(request.body or {})
        temporary_yaml = None
        try:
            if 'text' in body:
                text = body.pop('text')
                if not isinstance(text, str):
                    raise commands.CommandError('Edited YAML must be text')
                yaml_dir = os.path.join(str(self.path), 'yamls')
                os.makedirs(yaml_dir, exist_ok=True)
                handle = tempfile.NamedTemporaryFile(
                    mode='w', encoding='utf-8', suffix='.yaml',
                    prefix='.pogos-edit-', dir=yaml_dir, delete=False)
                with handle:
                    handle.write(text)
                temporary_yaml = handle.name
                body['yaml'] = temporary_yaml
            built = self._build('edit', body)
        except commands.CommandError as error:
            if temporary_yaml is not None:
                os.unlink(temporary_yaml)
            return webapp.Response.error(str(error))
        on_done = (lambda _code: os.path.exists(temporary_yaml) and
                   os.unlink(temporary_yaml)) if temporary_yaml else None
        return self._start('edit', 'edit', built, interactive=False,
                           on_done=on_done)

    # -------------------------------------------------------------------------
    # run routes
    # -------------------------------------------------------------------------
    def api_run(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/run {yaml, accept_old}: run pogos_run on this
        machine (interactive console)

        :param request: Request, the request

        :return: Response, json dict(started, message, display)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        try:
            built = self._build('run', request.body)
        except commands.CommandError as error:
            return webapp.Response.error(str(error))
        # stream the figures of this run to the Plots / Status tabs
        if stream_plots(request.body):
            built['env'] = dict(built['env'], **self.stream_env(
                str(request.arg('yaml')), 'local'))
        return self._start('run', 'run', built)

    def api_batch(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/batch {yaml, template, submit, accept_old, preview}:
        write a pogos_run sbatch script (and submit it) - preview only
        returns the script text

        :param request: Request, the request

        :return: Response, json dict(success, message, script, text,
                 job_id)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        out = self.batch_job(request.body if isinstance(request.body, dict)
                             else dict())
        if out.get('success') is False and 'script' not in out:
            return webapp.Response.error(out['message'])
        return webapp.Response.json(out)

    def batch_job(self, form: Dict[str, Any]) -> Dict[str, Any]:
        """
        Write a pogos_run sbatch script (and submit it) - used by the Run
        tab and by "Retry all failed"

        :param form: dict(yaml, template, submit, accept_old, preview)

        :return: dict(success, message, script, text, job_id)
        """
        try:
            built = self._build('batch', form)
        except commands.CommandError as error:
            return dict(success=False, message=str(error))
        template_name = gui_slurm.sanitize_template_name(
            form.get('template', None))
        template = gui_slurm.load_template(self.template_dir(),
                                           template_name,
                                           self.batch_defaults)
        # script / log names from the yaml name and a time stamp
        yaml_name = os.path.splitext(os.path.basename(
            str(form.get('yaml'))))[0]
        stem = '{0}-{1}'.format(gui_slurm.sanitize_template_name(yaml_name),
                                time.strftime('%Y%m%d-%H%M%S'))
        directory = layout.batch_dir(self.path)
        script = os.path.join(directory, stem + '.sbatch')
        log_path = os.path.join(directory, stem + '.out')
        job_name = '{0}_{1}'.format(template.get('job_name', 'pogos_run'),
                                    yaml_name)[:120]
        # the job records its log and streams its figures (Status / Plots)
        lines = list(built['lines'])
        if not stream_plots(form):
            # never open plot windows on a compute node
            env = dict(MPLBACKEND='Agg')
        elif not form.get('preview', False):
            stream_yaml = str(form.get('source_yaml') or form.get('yaml'))
            env = self.stream_env(stream_yaml, 'batch')
        else:
            env = {STREAM_ENV: '<stream folder>', 'MPLBACKEND':
                   STREAM_BACKEND}
        env['POGOS_RUN_LOG'] = log_path
        if form.get('status_file'):
            env[pogos_progress.ENV_FILE] = str(form['status_file'])
            env[pogos_progress.ENV_SOURCE_YAML] = str(
                form.get('source_yaml') or form.get('yaml'))
        exports = ['export {0}={1}'.format(key, shlex.quote(value))
                   for key, value in env.items()]
        lines = exports + lines
        text = gui_slurm.build_script(template, job_name, lines, log_path)
        # preview only: show the script without writing it
        if form.get('preview', False):
            return dict(success=True, text=text, script=script,
                        preview=True)
        gui_slurm.write_script(script, text)
        out = dict(success=True, script=script, text=text, job_id=None,
                   log=log_path)
        if not form.get('submit', False):
            out['message'] = 'Batch script written: {0}'.format(script)
            self.state.add_message(out['message'], 'run')
            return out
        success, job_id, output = gui_slurm.submit(script)
        if not success:
            out.update(success=False, message='sbatch failed: ' + output)
            self.state.add_message(out['message'], 'run')
            return out
        # record the job (log viewer + stop from the processes page)
        rkwargs = dict(cmd='sbatch ' + script, owner='gui',
                       log_paths=[log_path], slurm_jobs=[job_id],
                       artifact_paths=[script])
        label = '{0} [slurm {1}]'.format(built['display'], job_id)
        proc_id = gui_procs.register(self.proc_dir(), 'batch', label,
                                     **rkwargs)
        # what "Retry all failed" needs to submit this run again
        gui_procs.update(
            self.proc_dir(), proc_id,
            yaml=str(form.get('source_yaml') or form.get('yaml')),
            template=template_name,
            accept_old=bool(form.get('accept_old', False)))
        out.update(job_id=job_id,
                   message='Submitted Slurm job {0} ({1})'.format(
                       job_id, os.path.basename(script)))
        self.state.add_message(out['message'], 'run')
        self.state.bump()
        return out

    # -------------------------------------------------------------------------
    # action routes
    # -------------------------------------------------------------------------
    def api_config(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/config {yaml, fix}: run pogos_config - check only
        (nothing saved) or interactive fix (a snapshot of the yaml is taken
        first so the gui can show the changes)

        :param request: Request, the request

        :return: Response, json dict(started, message, display, snapshot)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        fix = bool(request.arg('fix', False))
        try:
            built = self._build('config_fix' if fix else 'config_check',
                                request.body)
        except commands.CommandError as error:
            return webapp.Response.error(str(error))
        snapshot = None
        if fix:
            snapshot = layout.snapshot_yaml(self.path,
                                            str(request.arg('yaml')))
        response = self._start('actions', 'config', built, interactive=fix)
        data = json.loads(response.body)
        data['snapshot'] = snapshot
        return webapp.Response.json(data)

    def api_reset_preview(self, request: webapp.Request
                          ) -> webapp.Response:
        """
        POST /api/pogos/reset_preview {yaml}: what pogos_reset would delete

        :param request: Request, the request

        :return: Response, json (see probe.probe_reset)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        yaml_path = str(request.arg('yaml', '') or '')
        if not os.path.isfile(yaml_path):
            return webapp.Response.error('choose a yaml file first')
        result = self._run_probe(['reset-preview',
                                  '--yamlfile=' + yaml_path])
        if 'error' in result:
            return webapp.Response.error(result['error'])
        return webapp.Response.json(result)

    def api_reset(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/reset {yaml, confirm, accept_old}: run pogos_reset
        (only after the user typed RESET - the gui answers its prompt)

        :param request: Request, the request

        :return: Response, json dict(started, message, display)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        if str(request.arg('confirm', '')) != 'RESET':
            return webapp.Response.error('type RESET to confirm')
        try:
            built = self._build('reset', request.body)
        except commands.CommandError as error:
            return webapp.Response.error(str(error))
        return self._start('actions', 'reset', built, interactive=False,
                           stdin_text='Y\n')

    # -------------------------------------------------------------------------
    # developer routes (all demos)
    # -------------------------------------------------------------------------
    def _alldemos_args(self, form: Dict[str, Any]) -> List[str]:
        """
        The pogos_run_demos arguments of the Developer form

        :param form: dict(path, cores, only, exclude, steps, full_chains,
                     setup_only, reset, all)
                     - path defaults to the gui POGOS path, only / exclude
                     are comma separated, steps is a list of step names
                     (empty = every step)

        :raises CommandError: for an invalid form

        :return: list of str, the arguments
        """
        path = str(form.get('path') or '').strip() or str(self.path)
        path = os.path.realpath(os.path.expanduser(path))
        if os.path.exists(path) and not os.path.isdir(path):
            raise commands.CommandError('not a directory: ' + path)
        try:
            cores = int(form.get('cores') or 1)
        except (TypeError, ValueError):
            raise commands.CommandError('cores must be a whole number')
        if cores < 1:
            raise commands.CommandError('cores must be at least 1')
        args = [path, '--cores={0}'.format(cores)]
        for key in ['only', 'exclude']:
            for item in str(form.get(key) or '').split(','):
                if item.strip():
                    args.append('--{0}={1}'.format(key, item.strip()))
        steps = [str(step).strip() for step in (form.get('steps') or [])
                 if str(step).strip()]
        if steps:
            args.append('--steps={0}'.format(','.join(steps)))
        if form.get('full_chains'):
            args.append('--full_chains')
        if form.get('setup_only'):
            args.append('--setup_only')
        if form.get('reset'):
            args.append('--reset')
        if form.get('all'):
            args.append('--all')
        if form.get('messlocal'):
            external = str(form.get('external_data') or '').strip()
            if not external:
                raise commands.CommandError('Enter the external data '
                                            'directory')
            external = os.path.realpath(os.path.expanduser(external))
            if not os.path.isdir(external):
                raise commands.CommandError('The external data directory '
                                            'does not exist: ' + external)
            args.append('--demolocal={0}'.format(external))
        return args

    def _alldemos_stream_args(self, form: Dict[str, Any]) -> List[str]:
        """
        The plot streaming argument of an all-demos run (on unless the
        Developer "stream plots" box is unticked)

        :param form: dict, the Developer form

        :return: list of str, [--stream_dir=...] or []
        """
        if not stream_plots(form):
            return []
        return ['--stream_dir={0}'.format(self._stream_root())]

    def _alldemos_found(self, refresh: bool = False) -> List[Dict[str, Any]]:
        """
        Every demo task pogos_run_demos finds (no selection applied) -
        found once (a slow subprocess, ~20 s) and cached until refresh

        :param refresh: bool, find them again

        :raises CommandError: if the listing fails

        :return: list of dict, the tasks (see pogos_run_demos.find_tasks)
        """
        with self._alldemos_lock:
            if self._alldemos_cache is not None and not refresh:
                return self._alldemos_cache
            cmd = [sys.executable, '-m', ALLDEMOS_MODULE, str(self.path),
                   '--list', '--json', '--all']
            env = dict(os.environ, PYTHONUNBUFFERED='1')
            try:
                output = subprocess.run(cmd, capture_output=True, text=True,
                                        timeout=PROBE_TIMEOUT,
                                        cwd=self.path,
                                        stdin=subprocess.DEVNULL, env=env)
            except (OSError, subprocess.SubprocessError) as error:
                raise commands.CommandError(str(error))
            prefix = 'POGOS_RUN_DEMOS: '
            for line in reversed(output.stdout.splitlines()):
                if line.startswith(prefix):
                    tasks = json.loads(line[len(prefix):])['tasks']
                    self._alldemos_cache = tasks
                    return tasks
            tail = (output.stdout + output.stderr).strip().splitlines()[-8:]
            raise commands.CommandError('\n'.join(tail) or 'listing failed')

    def api_alldemos_list(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/alldemos_list {form, refresh}: the tasks an
        all-demos run would try (as pogos_run_demos --list) - the demos
        are found once (cached, refresh=true finds them again), the
        selection of the form is applied with pogos_run_demos.select_tasks

        :param request: Request, the request

        :return: Response, json dict(path, include_all, nrun, steps,
                 full_chains, tasks, display)
        """
        # deferred: only needed here (light, no POGOS constants)
        from pogos.tools import pogos_run_demos as run_demos
        missing = self._need_path()
        if missing is not None:
            return missing
        form = request.arg('form', dict()) or {}
        try:
            args = self._alldemos_args(form)
            found = self._alldemos_found(bool(request.arg('refresh', False)))
        except commands.CommandError as error:
            return webapp.Response.error(str(error))
        found = [dict(task) for task in found]

        def items(key: str) -> List[str]:
            return run_demos.split_items([str(form.get(key) or '')])

        steps = [str(step) for step in (form.get('steps') or [])]
        tasks, to_run, _ = run_demos.select_tasks(
            found, only=items('only'), exclude=items('exclude'), steps=steps,
            full=bool(form.get('full_chains')),
            include_all=bool(form.get('all')))
        result = run_demos.list_json(tasks, to_run, path=args[0],
                                     include_all=bool(form.get('all')),
                                     steps=steps,
                                     full=bool(form.get('full_chains')))
        result['display'] = shlex.join(['pogos_run_demos'] + args)
        return webapp.Response.json(result)

    def api_alldemos(self, request: webapp.Request) -> webapp.Response:
        """
        POST /api/pogos/alldemos {form, confirm}: set up and run every demo
        (pogos_run_demos) - only after the user typed "alldemos". The
        controller is the one process (kind alldemo); its tasks are
        stages of its Status record (pending until they start).

        :param request: Request, the request

        :return: Response, json dict(started, message, display)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        confirm = str(request.arg('confirm', '')).strip().lower()
        if confirm != ALLDEMOS_WORD:
            return webapp.Response.error('type {0} to confirm'.format(
                ALLDEMOS_WORD))
        try:
            args = self._alldemos_args(request.arg('form', dict()) or {})
        except commands.CommandError as error:
            return webapp.Response.error(str(error))
        # tasks go into this gui's process registry and Run tab
        form = request.arg('form', dict()) or {}
        gui_args = ['--gui', '--registry={0}'.format(self.proc_dir()),
                    '--status_dir={0}'.format(run_status.run_dir(self.path))]
        # plots streamed to this gui's Plots / Status tabs (as gui runs)
        gui_args += self._alldemos_stream_args(form)
        built = dict(cmd=[sys.executable, '-m', ALLDEMOS_MODULE] + args +
                     gui_args,
                     display=shlex.join(['pogos_run_demos'] + args),
                     env=dict())
        return self._start('developer', 'alldemo', built, interactive=True)

    def api_update_demo_analyse(self, request: webapp.Request
                                ) -> webapp.Response:
        """
        Analyze a yaml against registered demos using pogos_update_demo.

        :param request: Request, yaml and optional demo / instmode fields

        :return: Response, json with candidates and portable proposals
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        yaml_path = os.path.realpath(os.path.expanduser(
            str(request.arg('yaml', '') or '')))
        if not os.path.isfile(yaml_path):
            return webapp.Response.error('choose a yaml file first')
        args = ['update-demo-analyse', '--yamlfile=' + yaml_path]
        demo = str(request.arg('demo', '') or '').strip()
        instmode = str(request.arg('instmode', '') or '').strip()
        if demo:
            args.append('--demo=' + demo)
        if instmode:
            args.append('--instmode=' + instmode)
        result = self._run_probe(args)
        if 'error' in result:
            return webapp.Response.error(result['error'])
        return webapp.Response.json(result)

    def api_update_demo_apply(self, request: webapp.Request) -> webapp.Response:
        """
        Apply checked portable demo proposals from the GUI.

        :param request: Request, yaml, demo, instmode and change id list

        :return: Response, json with the apply outcome
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        yaml_path = os.path.realpath(os.path.expanduser(
            str(request.arg('yaml', '') or '')))
        if not os.path.isfile(yaml_path):
            return webapp.Response.error('choose a yaml file first')
        demo = str(request.arg('demo', '') or '').strip()
        if not demo:
            return webapp.Response.error('choose a demo first')
        changes = [str(item).strip() for item in
                   (request.arg('changes', []) or []) if str(item).strip()]
        if not changes:
            return webapp.Response.error('select at least one change')
        args = ['update-demo-apply', '--yamlfile=' + yaml_path,
                '--demo=' + demo, '--changes=' + ','.join(changes)]
        instmode = str(request.arg('instmode', '') or '').strip()
        if instmode:
            args.append('--instmode=' + instmode)
        result = self._run_probe(args)
        if 'error' in result:
            return webapp.Response.error(result['error'])
        return webapp.Response.json(result)

    # -------------------------------------------------------------------------
    # plots / projects routes
    # -------------------------------------------------------------------------
    def api_plots(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/plots: the plot images organised by project / module
        / directory

        :param request: Request, the request

        :return: Response, json (see layout.collect_plots)
        """
        _ = request
        missing = self._need_path()
        if missing is not None:
            return missing
        return webapp.Response.json(layout.collect_plots(self.path))

    def api_projects(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/projects: the projects (and yaml files) of the path

        :param request: Request, the request

        :return: Response, json dict(projects, yamls, path)
        """
        _ = request
        missing = self._need_path()
        if missing is not None:
            return missing
        yamls = [layout.yaml_summary(ypath)
                 for ypath in layout.list_yaml_files(self.path)]
        return webapp.Response.json(dict(
            projects=layout.list_projects(self.path), yamls=yamls,
            path=self.path, projects_dir=layout.project_dir(self.path),
            yaml_dir=layout.yaml_dir(self.path),
            state_dir=layout.state_dir(self.path),
            download_dir=gui_downloads.download_dir(self.path)))

    def api_project_stats(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/project_stats?name=: file counts / sizes of one
        project

        :param request: Request, the request

        :return: Response, json (see layout.project_stats)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        name = os.path.basename(str(request.arg('name', '') or ''))
        return webapp.Response.json(layout.project_stats(self.path, name))

    def api_project_delete(self, request: webapp.Request
                           ) -> webapp.Response:
        """
        POST /api/pogos/project_delete {name, confirm, yamls}: delete a
        project directory (confirm must repeat the project name) and
        optionally the yaml files using it

        :param request: Request, the request

        :return: Response, json dict(success, message)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        name = str(request.arg('name', '') or '')
        if name in ['', '.', '..'] or os.sep in name:
            return webapp.Response.error('invalid project name')
        # the typed confirmation ignores case
        if str(request.arg('confirm', '')).strip().lower() != name.lower():
            return webapp.Response.error('type the project name to confirm')
        paths = [layout.project_dir(self.path, name)]
        # optionally also the yaml files that use this project
        if request.arg('yamls', False):
            for project in layout.list_projects(self.path):
                if project['name'] == name:
                    paths += project['yamls']
        result = gui_files.delete_paths(paths, [self.path])
        self.state.add_message('Project {0}: {1}'.format(name,
                                                          result['message']),
                               'files')
        self.state.bump()
        return webapp.Response.json(result)

    def api_downloads(self, request: webapp.Request) -> webapp.Response:
        """
        GET /api/pogos/downloads: the cached downloads with the projects /
        parameters linking to each

        :param request: Request, the request

        :return: Response, json (see downloads.list_downloads)
        """
        _ = request
        missing = self._need_path()
        if missing is not None:
            return missing
        return webapp.Response.json(gui_downloads.list_downloads(self.path))

    def api_downloads_delete(self, request: webapp.Request
                             ) -> webapp.Response:
        """
        POST /api/pogos/downloads_delete {files, confirm}: delete cached
        files (confirm must be true - the gui listed the links that break)

        :param request: Request, the request

        :return: Response, json (see downloads.delete_downloads)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        if not request.arg('confirm', False):
            return webapp.Response.error('deleting needs confirmation')
        files = request.arg('files', []) or []
        if not isinstance(files, list) or len(files) == 0:
            return webapp.Response.error('choose downloaded files first')
        result = gui_downloads.delete_downloads(self.path,
                                                [str(f) for f in files])
        self.state.add_message(result['message'], 'files')
        self.state.bump()
        return webapp.Response.json(result)

    def api_downloads_reset(self, request: webapp.Request
                            ) -> webapp.Response:
        """
        POST /api/pogos/downloads_reset {confirm}: delete all downloaded
        data (only after the user typed RESET)

        :param request: Request, the request

        :return: Response, json (see downloads.reset_downloads)
        """
        missing = self._need_path()
        if missing is not None:
            return missing
        if str(request.arg('confirm', '')) != 'RESET':
            return webapp.Response.error('type RESET to confirm')
        result = gui_downloads.reset_downloads(self.path)
        self.state.add_message(result['message'], 'files')
        self.state.bump()
        return webapp.Response.json(result)


# =============================================================================
# Define functions
# =============================================================================
def stream_plots(form: Any) -> bool:
    """
    Whether a run from the gui shows its plots (streamed to the Plots /
    Status tabs) - the Run tab tick box "stream_plots", on unless unticked

    :param form: dict or None, the form values

    :return: bool, True to stream the plots
    """
    if not isinstance(form, dict):
        return True
    value = form.get('stream_plots', True)
    if isinstance(value, str):
        return value.strip().lower() not in ['0', 'false', 'no', 'off']
    return bool(value)


def main(path: Optional[str] = None, host: str = webapp.DEFAULT_HOST,
         port: int = DEFAULT_PORT, headless: bool = False) -> None:
    """
    Start the POGOS gui (blocks until stopped)

    :param path: str or None, the initial POGOS path
    :param host: str, the host to listen on (default localhost only)
    :param port: int, the first port to try
    :param headless: bool, if True do not open a browser

    :return: None
    """
    skwargs = dict(host=host, port=port, headless=headless,
                   worker_env=WORKER_ENV, title='POGOS GUI')
    webapp.serve(lambda: PogosGuiApp(path), **skwargs)


# =============================================================================
# End of code
# =============================================================================
