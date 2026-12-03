from importlib import import_module
from pathlib import Path

import pytest

from aperocore.constants.custom_const_classes import FileObject

from pogos.recipes import pogos_run
from pogos.recipes import pogos_setup
from pogos.core import definitions
from pogos.core import file_download


def _load_backends(names):
    return {name: import_module(f'pogos.{name}') for name in names}


def test_external_names_uses_mast_pid_observation_and_product():
    fileobj = FileObject(source='mast', pid=1366, obsnumber=3,
                         product='rateints', match=[])
    index = {
        'jw01366003001_04101_00001-seg001_nrs1_rateints.fits': ['rate'],
        'jw01366003001_04101_00001-seg001_nrs1_x1dints.fits': ['wave'],
        'jw01366002001_04101_00001-seg001_nrs1_rateints.fits': ['other'],
    }

    found = file_download._external_names(fileobj, index)

    assert found == ['jw01366003001_04101_00001-seg001_nrs1_rateints.fits']


def test_messlocal_duplicate_prompt_shows_file_details(tmp_path,
                                                      monkeypatch):
    first = tmp_path / 'old' / 'jw01366003001_seg001_nrs1_rateints.fits'
    second = tmp_path / 'new' / first.name
    unrelated = tmp_path / 'other' / 'duplicate.fits'
    first.parent.mkdir()
    second.parent.mkdir()
    unrelated.parent.mkdir()
    first.write_bytes(b'a')
    second.write_bytes(b'b' * 2048)
    unrelated.write_bytes(b'unrelated-one')
    copy_dir = tmp_path / 'other-copy'
    copy_dir.mkdir()
    (copy_dir / unrelated.name).write_bytes(b'unrelated-two')
    prompts = []

    def choose(prompt):
        prompts.append(prompt)
        return '2'

    monkeypatch.setattr('builtins.input', choose)
    fileobj = FileObject(source='mast', pid=1366, obsnumber=3,
                         product='rateints', match=[])

    choices = file_download.resolve_messlocal_duplicates(
        str(tmp_path), [fileobj])

    sorted_paths = sorted([str(first), str(second)])
    assert choices[first.name] == sorted_paths[1]
    assert str(first) in prompts[0]
    assert str(second) in prompts[0]
    assert 'duplicate.fits' not in prompts[0]
    assert 'modified' in prompts[0]
    assert '2.0 KB' in prompts[0]


class _FileInstance:
    dtype = list
    path_key = 'PATHS.RAWPATH'
    fullname = 'SOSSISSE.GENERAL.FILES'
    relname = fullname

    def wrap(self, fileobj):
        return fileobj

    def yaml_value(self, value):
        return value.to_dict()


class _FileParams(dict):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.instances = {'SOSSISSE.GENERAL.FILES': _FileInstance()}

    def rget(self, key, required=False):
        value = self.get(key)
        if required and value is None:
            raise KeyError(key)
        return value

    def set(self, key, value, source=None, instance=None):
        _ = source, instance
        self[key] = value


def test_stage_messy_local_stages_matches_and_leaves_misses_online(
        tmp_path, monkeypatch):
    external = tmp_path / 'external' / 'nested'
    external.mkdir(parents=True)
    rate_name = 'jw01366003001_04101_00001-seg001_nrs1_rateints.fits'
    wave_name = 'jw01366003001_04101_00001-seg001_nrs1_x1dints.fits'
    (external / rate_name).write_bytes(b'rate')
    (external / wave_name).write_bytes(b'wave')
    fileobj = FileObject(source='mast', pid=1366, obsnumber=3,
                         product='rateints', match=[])
    params = _FileParams({'GLOBAL.DATA_PATH': str(tmp_path / 'pogos'),
                          'SOSSISSE.GENERAL.FILES': fileobj})
    monkeypatch.setattr(file_download, 'enabled_file_keys',
                        lambda in_params: ['SOSSISSE.GENERAL.FILES'])
    monkeypatch.setattr(file_download, 'chained_keys',
                        lambda in_params: [])
    monkeypatch.setattr(file_download.custom_const_classes, 'get_fileobj',
                        lambda value: value)
    monkeypatch.setattr(file_download, 'WLOG', lambda *args: None)

    file_download.stage_messy_local(params, str(tmp_path / 'external'))

    assert params['SOSSISSE.GENERAL.FILES'].files == [rate_name]
    cache_dir = file_download.file_sources.cache_directory(
        str(tmp_path / 'pogos' / 'downloads'), fileobj)
    assert (Path(cache_dir) / rate_name).is_file()
    missing = FileObject(filelist=['missing_rateints.fits'], source='mast',
                         pid=1366, obsnumber=3, product='rateints', match=[])
    params['SOSSISSE.GENERAL.FILES'] = missing
    updates = file_download.stage_messy_local(
        params, str(tmp_path / 'external'))
    assert updates == dict()
    assert not (Path(cache_dir) / 'missing_rateints.fits').exists()


def test_setup_downloads_missing_demolocal_falls_back_online(tmp_path,
                                                            monkeypatch):
    external = tmp_path / 'external'
    external.mkdir()
    fileobj = FileObject(filelist='flat.fits', source='pogos',
                         url='https://example.test/pogos/soss/',
                         flavour='soss')
    params = _FileParams({
        'GLOBAL.DATA_PATH': str(tmp_path / 'pogos'),
        'GLOBAL.LOCAL_DOWNLOAD_DATA': str(external),
        'GLOBAL.DEMO_SCAN_LOCAL_DATA': True,
        'GLOBAL.DEMO_SYMLINK_DATA': False,
        'GLOBAL.YAML_FILE': None,
        'SOSSISSE.GENERAL.FILES': fileobj,
    })
    calls = []

    def download(url, localpath):
        calls.append(url)
        Path(localpath).write_bytes(b'flat')

    monkeypatch.setattr(file_download, 'enabled_file_keys',
                        lambda in_params: ['SOSSISSE.GENERAL.FILES'])
    monkeypatch.setattr(file_download, 'chained_keys', lambda in_params: [])
    monkeypatch.setattr(file_download, 'module_directory',
                        lambda *args: str(tmp_path / 'project'))
    monkeypatch.setattr(file_download.custom_const_classes, 'get_fileobj',
                        lambda value: value)
    monkeypatch.setattr(file_download.file_sources, 'download_url', download)
    monkeypatch.setattr(file_download, 'WLOG', lambda *args, **kwargs: None)

    file_download.setup_downloads(params, ask=False)

    assert calls == ['https://example.test/pogos/soss/flat.fits']
    cached = tmp_path / 'pogos' / 'downloads' / 'pogos' / 'soss'
    assert (cached / 'flat.fits').read_bytes() == b'flat'


def test_setup_downloads_missing_demolocal_falls_back_to_mast(tmp_path,
                                                              monkeypatch):
    external = tmp_path / 'external'
    external.mkdir()
    filename = 'jw01366003001_nrs1_rateints.fits'
    fileobj = FileObject(filelist=filename, source='mast', pid=1366,
                         obsnumber=3, product='rateints', match=[])
    params = _FileParams({
        'GLOBAL.DATA_PATH': str(tmp_path / 'pogos'),
        'GLOBAL.LOCAL_DOWNLOAD_DATA': str(external),
        'GLOBAL.DEMO_SCAN_LOCAL_DATA': True,
        'GLOBAL.DEMO_SYMLINK_DATA': False,
        'GLOBAL.YAML_FILE': None,
        'SOSSISSE.GENERAL.FILES': fileobj,
    })
    calls = []

    def fetch(params, fileobj, directory, cache_dir=None,
              download_dir=None):
        calls.append((fileobj.pid, fileobj.obsnumber))
        Path(cache_dir).mkdir(parents=True, exist_ok=True)
        (Path(cache_dir) / filename).write_bytes(b'mast')
        file_download.file_sources.link_file(
            params, str(Path(cache_dir) / filename),
            str(Path(directory) / filename))
        return [filename]

    monkeypatch.setattr(file_download, 'enabled_file_keys',
                        lambda in_params: ['SOSSISSE.GENERAL.FILES'])
    monkeypatch.setattr(file_download, 'chained_keys', lambda in_params: [])
    monkeypatch.setattr(file_download, 'module_directory',
                        lambda *args: str(tmp_path / 'project'))
    monkeypatch.setattr(file_download.custom_const_classes, 'get_fileobj',
                        lambda value: value)
    monkeypatch.setattr(file_download.file_sources, 'fetch_mast', fetch)
    monkeypatch.setattr(file_download, 'WLOG', lambda *args, **kwargs: None)

    file_download.setup_downloads(params, ask=False)

    assert calls == [(1366, 3)]
    cached = tmp_path / 'pogos' / 'downloads' / 'mast' / '01366003'
    assert (cached / filename).read_bytes() == b'mast'


def test_pogos_setup_main_orchestrates_setup_steps(monkeypatch):
    calls = []
    params = {
        "GLOBAL.LOCAL_DOWNLOAD_DATA": "/tmp/demo",
        "GLOBAL.DEMO_SYMLINK_DATA": True,
        "GLOBAL.YAML_FILE": "/tmp/pogos.yaml",
    }
    params.update({step.run_key: False for step in definitions.RED_STEPS})
    params[definitions.SOSSISSE.run_key] = True
    backends = _load_backends(
        ['tsovore', 'eureka_wrap', 'jwst_wrap', 'nameless_wrap',
         'sossisse_wrap', 'miriam', 'sorbet'])
    tsovore = backends['tsovore']
    eureka_wrap = backends['eureka_wrap']
    sossisse_wrap = backends['sossisse_wrap']
    miriam = backends['miriam']
    sorbet = backends['sorbet']
    loaded = []
    monkeypatch.setattr(
        pogos_setup.recipe_helpers, 'load_module',
        lambda in_params, name, logger: loaded.append(name) or backends[name])

    monkeypatch.setattr(pogos_setup.general, "start_splash", lambda name: calls.append(("start", name)))
    monkeypatch.setattr(pogos_setup.general, "end_splash", lambda: calls.append(("end", None)))
    monkeypatch.setattr(pogos_setup.startup, "initial_setup", lambda: {"external": True})
    monkeypatch.setattr(
        pogos_setup.load_functions,
        "get_all_params",
        lambda **kwargs: calls.append(("get_all_params", kwargs["kwargs"])) or params,
    )
    monkeypatch.setattr(
        pogos_setup.startup,
        "setup",
        lambda in_params: calls.append(("setup", in_params is params)) or "CDICT",
    )
    monkeypatch.setattr(
        tsovore,
        "setup_tsovore_module",
        lambda in_params: calls.append(("tsovore", in_params is params)) or in_params,
    )
    monkeypatch.setattr(
        eureka_wrap,
        "setup_eureka_pre_extract",
        lambda in_params: calls.append(("pre_eureka", in_params is params)) or in_params,
    )
    monkeypatch.setattr(
        sossisse_wrap,
        "setup_sossisse_module",
        lambda in_params, cdict: calls.append(("sossisse", in_params is params, cdict == "CDICT")),
    )
    monkeypatch.setattr(
        miriam,
        "setup_miriam_module",
        lambda in_params: calls.append(("miriam", in_params is params)) or in_params,
    )
    monkeypatch.setattr(
        eureka_wrap,
        "setup_eureka_extract",
        lambda in_params: calls.append(("ext_eureka", in_params is params)) or in_params,
    )
    monkeypatch.setattr(
        sorbet,
        "setup_sorbet_module",
        lambda in_params: calls.append(("sorbet", in_params is params)) or in_params,
    )
    monkeypatch.setattr(
        eureka_wrap,
        "setup_eureka_post_extract",
        lambda in_params: calls.append(("post_eureka", in_params is params)) or in_params,
    )
    monkeypatch.setattr(
        pogos_setup.file_download,
        "setup_downloads",
        lambda in_params: calls.append(
            ("download", in_params is params,
             in_params["GLOBAL.LOCAL_DOWNLOAD_DATA"],
             in_params["GLOBAL.DEMO_SYMLINK_DATA"])
        ),
    )
    monkeypatch.setattr(
        pogos_setup.startup,
        "check_crds",
        lambda in_params: calls.append(("check_crds", in_params is params)),
    )

    pogos_setup.main(
        yamlfile="/tmp/pogos.yaml",
        instrument_select=1,
        instrument_mode=1,
        preextract_step=1,
        extract_step=1,
        postextract_step="1",
    )

    assert ("start", "POGOS Setup") in calls
    assert ("get_all_params", {"yamlfile": "/tmp/pogos.yaml", "instrument_select": 1, "instrument_mode": 1, "preextract_step": 1, "extract_step": 1, "postextract_step": "1"}) in calls
    assert ("sossisse", True, True) in calls
    assert loaded == ['sossisse_wrap']
    assert ("download", True, "/tmp/demo", True) in calls
    assert ("check_crds", True) in calls
    assert ("end", None) in calls


def test_pogos_run_main_routes_instances_between_steps(monkeypatch):
    tsovore_inst = {"name": "tsovore-inst"}
    params = {
        "GLOBAL.YAML_FILE": "/tmp/pogos.yaml",
        "RUN.TSOVORE": True,
        "RUN.PRE_EUREKA": False,
        "RUN.PRE_JWST": False,
        "RUN.PRE_NAMELESS": False,
        "RUN.EXT_BOX": False,
        "RUN.EXT_EUREKA": False,
        "RUN.EXT_JWST": False,
        "RUN.EXT_NAMELESS": False,
        "RUN.SOSSISSE": True,
        "RUN.MIRIAM": False,
        "RUN.POST_EUREKA": False,
        "RUN.POST_JWST": False,
        "RUN.SORBET.WLCA": False,
        "RUN.SORBET.SLCA": False,
    }
    backends = _load_backends(['tsovore', 'sossisse_wrap'])
    tsovore = backends['tsovore']
    sossisse_wrap = backends['sossisse_wrap']
    loaded = []
    monkeypatch.setattr(
        pogos_run.recipe_helpers, 'load_module',
        lambda in_params, name, logger: loaded.append(name) or backends[name])

    calls = []
    monkeypatch.setattr(pogos_run.general, "start_splash", lambda name: calls.append(("start", name)))
    monkeypatch.setattr(pogos_run.general, "end_splash", lambda: calls.append(("end", None)))
    monkeypatch.setattr(pogos_run.startup, "quick_args", lambda argv: False)
    monkeypatch.setattr(pogos_run.startup, "initial_setup", lambda: {"external": True})
    monkeypatch.setattr(pogos_run.load_functions, "get_all_params", lambda **kwargs: params)
    monkeypatch.setattr(pogos_run.startup, "check_crds", lambda in_params: calls.append(("check_crds", in_params is params)))
    monkeypatch.setattr(pogos_run.startup, "check_red_steps", lambda in_params: calls.append(("check_red_steps", in_params is params)))
    monkeypatch.setattr(pogos_run.startup, "check_instrument_modes", lambda in_params: calls.append(("check_instrument_modes", in_params is params)))
    monkeypatch.setattr(
        tsovore,
        "run_tsovore",
        lambda in_params: calls.append(("run_tsovore", in_params is params)) or tsovore_inst,
    )
    monkeypatch.setattr(
        sossisse_wrap,
        "run_sossisse",
        lambda in_params, pre_inst: calls.append(
            ("run_sossisse", in_params is params, pre_inst.get("tsovore") is tsovore_inst)
        ) or {"name": "sossisse-inst"},
    )

    pogos_run.main(yamlfile="/tmp/pogos.yaml")

    assert loaded == ['tsovore', 'sossisse_wrap']
    assert ("start", "POGOS") in calls
    assert ("run_tsovore", True) in calls
    assert ("run_sossisse", True, True) in calls
    assert ("check_crds", True) in calls
    assert ("check_red_steps", True) in calls
    assert ("check_instrument_modes", True) in calls
    assert ("end", None) in calls


def test_pogos_help_main_prints_beginner_friendly_command_guide(monkeypatch):
    from pogos.recipes import pogos_help

    calls = []

    monkeypatch.setattr(pogos_help.general, "start_splash",
                        lambda name: calls.append(("start", name)))
    monkeypatch.setattr(pogos_help.general, "end_splash",
                        lambda: calls.append(("end", None)))
    monkeypatch.setattr(pogos_help.startup, "quick_args", lambda argv: False)
    monkeypatch.setattr(
        pogos_help.help_text,
        "WLOG",
        lambda params, level, message, **kwargs: calls.append(
            ("log", level, message)
        ),
    )

    pogos_help.main()

    messages = [entry[2] for entry in calls if entry[0] == "log"]
    assert ("start", "POGOS Help") in calls
    assert ("end", None) in calls
    assert "POGOS command guide" in messages
    assert "Recommended first steps" in messages
    assert "pogos_setup" in messages
    assert "pogos_edit" in messages
    assert "pogos_config" in messages
    assert "pogos_run" in messages
    assert "Available reduction stages" in messages
