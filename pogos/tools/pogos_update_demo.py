#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Analyze a POGOS yaml and update portable demo parameters.

The analyser compares yaml parameters with registered PogoDemo classes,
ignores local paths and file sources, and proposes one source-code change per
portable parameter. The command line prompts for a demo and every accepted
change. The pogos_gui uses the same analyse/apply functions.

Created on 2026-12-09

@author: cook
"""
import argparse
import ast
import copy
import difflib
import hashlib
import inspect
import json
import os
import pprint
import re
import stat
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Type

import yaml

from aperocore.constants import custom_const_classes

from pogos.core import definitions

# =============================================================================
# Define variables
# =============================================================================
__NAME__ = 'pogos.tools.pogos_update_demo'
JSON_PREFIX = 'POGOS_UPDATE_DEMO: '
PATH_LEAVES = {'PATH', 'SOSSIOPATH', 'MODEL_PATH'}
FILE_LEAVES = {'FILE', 'FILES', 'BKGFILE', 'FLATFILE', 'POS_FILE', 'WAVE_FILE'}


# =============================================================================
# Define functions
# =============================================================================
def load_yaml(yaml_file: str) -> Dict[str, Any]:
    """
    Load a POGOS yaml as ordinary Python values.

    :param yaml_file: str, path to the yaml file

    :return: dict, the yaml mapping
    """
    path = os.path.realpath(os.path.expanduser(yaml_file))
    if not os.path.isfile(path):
        raise ValueError('yaml file does not exist: {0}'.format(path))
    with open(path, encoding='utf-8') as yaml_stream:
        value = yaml.safe_load(yaml_stream) or dict()
    if not isinstance(value, dict):
        raise ValueError('yaml root must be a mapping: {0}'.format(path))
    return value


def flatten(value: Any, prefix: str = '') -> Dict[str, Any]:
    """
    Flatten nested yaml mappings into full dotted parameter keys.

    :param value: any, a yaml value
    :param prefix: str, the parent dotted key

    :return: dict, dotted key to leaf value
    """
    out: Dict[str, Any] = dict()
    if isinstance(value, dict):
        for key, child in value.items():
            name = str(key) if not prefix else prefix + '.' + str(key)
            out.update(flatten(child, name))
    elif prefix:
        out[prefix] = value
    return out


def enabled_steps(yaml_values: Dict[str, Any]) -> List[str]:
    """
    Return enabled reduction-step names from a yaml mapping.

    :param yaml_values: dict, the full dotted yaml mapping

    :return: list of str, enabled reduction steps
    """
    return [step.name for step in definitions.RED_STEPS
            if yaml_values.get(step.run_key) is True]


def _class_info(demo_key: str, instmode: str,
                demo_class: Type[Any]) -> Dict[str, Any]:
    """Describe one registered demo for candidate matching."""
    demo = demo_class()
    project_const = demo.cdict.storage.get('GLOBAL.PROJECT_NAME')
    project = None if project_const is None else project_const.value
    source_path = inspect.getsourcefile(demo_class) or ''
    return dict(key=demo_key, instmode=instmode, class_name=demo_class.__name__,
                title=demo.get_prop('title'), object=demo.get_prop('object'),
                project=project, steps=list(demo.redsteps),
                source=os.path.realpath(source_path))


def list_demo_candidates(yaml_file: str) -> List[Dict[str, Any]]:
    """
    Rank registered demos that could own a yaml configuration.

    :param yaml_file: str, path to the source yaml

    :return: list of dict, candidate demo metadata with scores and reasons
    """
    from pogos import demos as demo_module

    flat = flatten(load_yaml(yaml_file))
    instmode = flat.get('GLOBAL.INSTRUMENTMODE')
    project = str(flat.get('GLOBAL.PROJECT_NAME') or '')
    enabled = set(enabled_steps(flat))
    objects = {str(value).lower() for key, value in flat.items()
               if key.endswith('.OBJECTNAME') or key.endswith('.DESCRIPTION')}
    candidates = []
    for mode, classes in demo_module.DEMOS.items():
        for demo_key, demo_class in classes.items():
            item = _class_info(demo_key, mode, demo_class)
            score = 0
            reasons = []
            if instmode == mode:
                score += 80
                reasons.append('instrument mode')
            if project and project == item['project']:
                score += 100
                reasons.append('project name')
            demo_object = str(item['object'] or '').lower().replace(' ', '')
            if demo_object and any(demo_object in str(text).lower().replace(
                    ' ', '') for text in objects):
                score += 45
                reasons.append('object or description')
            supported = {step.split(':', 1)[1] for step in item['steps']}
            overlap = enabled & supported
            score += 12 * len(overlap)
            if overlap:
                reasons.append('enabled flavours: {0}'.format(
                    ', '.join(sorted(overlap))))
            item.update(score=score, reasons=reasons, enabled_steps=sorted(
                enabled))
            candidates.append(item)
    candidates.sort(key=lambda item: (-item['score'], item['instmode'],
                                     item['key']))
    return candidates


def _demo_class(demo_key: str, instmode: str = '') -> Tuple[str, Type[Any]]:
    """Resolve a registered demo key to its class and instrument mode."""
    from pogos import demos as demo_module

    found = []
    for mode, classes in demo_module.DEMOS.items():
        if demo_key in classes and (not instmode or mode == instmode):
            found.append((mode, classes[demo_key]))
    if len(found) != 1:
        raise ValueError('demo key is missing or ambiguous: {0}'.format(
            demo_key))
    return found[0]


def _step_name_for_key(key: str) -> Optional[str]:
    """Find the reduction step whose constants own a full yaml key."""
    matches = []
    for step in definitions.RED_STEPS:
        prefixes = list(step.sub_prefixes) or [step.parameter_prefix]
        prefixes += list(step.shared_prefixes)
        if any(key == prefix or key.startswith(prefix + '.')
               for prefix in prefixes):
            matches.append(step)
    specific = [step for step in matches if
                any(key == prefix or key.startswith(prefix + '.')
                    for prefix in (list(step.sub_prefixes) or
                                   [step.parameter_prefix]))]
    chosen = specific or matches
    return chosen[0].name if len(chosen) == 1 else None


def _fill_demo(demo_class: Type[Any], steps: Sequence[str]) -> Any:
    """Run each selected demo method once in reduction-step order."""
    demo = demo_class()
    called = set()
    for step_name in steps:
        redstep = next((name for name in demo.redsteps
                        if name.split(':', 1)[1] == step_name), None)
        if redstep is None:
            continue
        for method in demo.redsteps[redstep]:
            if method.__func__ not in called:
                method()
                called.add(method.__func__)
    return demo


def _normalize_value(value: Any, const: Any) -> Any:
    """Normalize yaml spellings into values comparable with demo constants."""
    current = getattr(const, 'value', None)
    if current is None and isinstance(value, str):
        if value.strip().lower() in {'none', 'null'}:
            return None
    return copy.deepcopy(value)


def _portable(key: str, const: Any) -> bool:
    """Return whether a constant is safe to copy into demo source."""
    if key.startswith('GLOBAL.') or key.startswith('RUN.'):
        return False
    if isinstance(const, custom_const_classes.FileObjectConst):
        return False
    leaf = key.rsplit('.', 1)[-1]
    if leaf in FILE_LEAVES or leaf.endswith('_PATH'):
        return False
    if leaf in PATH_LEAVES:
        return False
    if not bool(getattr(const, 'user', False)):
        return False
    return True


def _method_set_targets(class_node: ast.ClassDef, source: str
                        ) -> Dict[str, str]:
    """Map full constant keys to methods that assign them in class source."""
    targets: Dict[str, str] = dict()
    for node in class_node.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        group = ''
        names: Dict[str, ast.AST] = dict()
        for statement in ast.walk(node):
            if not isinstance(statement, ast.Call):
                continue
            func = statement.func
            if not (isinstance(func, ast.Attribute) and func.attr == 'set'):
                continue
            key_node = statement.args[0] if statement.args else None
            if not isinstance(key_node, ast.Constant) or not isinstance(
                    key_node.value, str):
                continue
            group_node = next((kw.value for kw in statement.keywords
                               if kw.arg == 'group'), None)
            full_group = group
            if isinstance(group_node, ast.Constant) and isinstance(
                    group_node.value, str):
                full_group = group_node.value
            elif isinstance(group_node, ast.Name):
                full_group = _assigned_string(node, group_node.id,
                                               statement.lineno, group)
            if full_group:
                targets[full_group + '.' + key_node.value] = node.name
            else:
                targets[key_node.value] = node.name
    return targets


def _assigned_string(method: ast.AST, name: str, before_line: int,
                     default: str = '') -> str:
    """Resolve the latest simple string assignment before a source line."""
    value = default
    for node in ast.walk(method):
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        if node.lineno >= before_line:
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        if not any(isinstance(target, ast.Name) and target.id == name
                   for target in targets):
            continue
        rhs = node.value
        if isinstance(rhs, ast.Constant) and isinstance(rhs.value, str):
            value = rhs.value
    return value


def _class_node(source: str, class_name: str) -> ast.ClassDef:
    """Parse one class definition from Python source."""
    module = ast.parse(source)
    for node in module.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            return node
    raise ValueError('demo class not found in source: {0}'.format(class_name))


def _owner_method(key: str, step_name: str, targets: Dict[str, str],
                  demo: Any) -> Optional[str]:
    """Choose the flavour method that owns a portable parameter."""
    if key in targets:
        return targets[key]
    redstep = next((name for name in demo.redsteps
                    if name.split(':', 1)[1] == step_name), None)
    if redstep is None:
        return None
    return demo.redsteps[redstep][-1].__name__


def analyze(yaml_file: str, demo_key: str = '', instmode: str = ''
            ) -> Dict[str, Any]:
    """
    Analyze one yaml and return candidate demos and portable proposals.

    :param yaml_file: str, source yaml path
    :param demo_key: str, registered demo key (optional)
    :param instmode: str, registered instrument mode (optional)

    :return: dict, candidate metadata and proposed source changes
    """
    yaml_file = os.path.realpath(os.path.expanduser(yaml_file))
    flat = flatten(load_yaml(yaml_file))
    candidates = list_demo_candidates(yaml_file)
    if not demo_key:
        return dict(yaml=yaml_file, candidates=candidates, selected=None,
                    proposals=[])
    mode, demo_class = _demo_class(demo_key, instmode)
    info = _class_info(demo_key, mode, demo_class)
    steps = [step for step in enabled_steps(flat)
             if any(name.split(':', 1)[1] == step
                    for name in demo_class().redsteps)]
    demo = _fill_demo(demo_class, steps)
    source = Path(info['source']).read_text(encoding='utf-8')
    class_node = _class_node(source, info['class_name'])
    targets = _method_set_targets(class_node, source)
    proposals = []
    for key, yaml_value in flat.items():
        const = demo.cdict.storage.get(key)
        if const is None or not _portable(key, const):
            continue
        step_name = _step_name_for_key(key)
        if step_name not in steps or step_name is None:
            continue
        new_value = _normalize_value(yaml_value, const)
        old_value = copy.deepcopy(const.value)
        if old_value == new_value:
            continue
        method = _owner_method(key, step_name, targets, demo)
        if method is None:
            continue
        identity = '{0}|{1}|{2}'.format(demo_key, key, method)
        change_id = hashlib.sha1(identity.encode('utf-8')).hexdigest()[:12]
        proposals.append(dict(
            id=change_id, key=key, method=method, step=step_name,
            old=copy.deepcopy(old_value), new=copy.deepcopy(new_value),
            existing=key in targets,
            description=str(getattr(const, 'description', '') or '')))
    proposals.sort(key=lambda item: (item['step'], item['method'], item['key']))
    return dict(yaml=yaml_file, candidates=candidates, selected=info,
                proposals=proposals)


def _find_set_call(class_node: ast.ClassDef, method_name: str, key: str
                   ) -> Optional[Tuple[ast.Call, ast.AST]]:
    """Find a constant set call and the syntax node holding its value."""
    method = next((node for node in class_node.body
                   if isinstance(node, ast.FunctionDef) and
                   node.name == method_name), None)
    if method is None:
        return None
    for call in ast.walk(method):
        if not isinstance(call, ast.Call) or not isinstance(call.func,
                                                             ast.Attribute):
            continue
        if call.func.attr != 'set':
            continue
        first = call.args[0] if call.args else None
        if not isinstance(first, ast.Constant) or first.value != key.rsplit(
                '.', 1)[-1]:
            continue
        group = ''
        group_node = next((kw.value for kw in call.keywords
                           if kw.arg == 'group'), None)
        if isinstance(group_node, ast.Constant) and isinstance(
                group_node.value, str):
            group = group_node.value
        elif isinstance(group_node, ast.Name):
            group = _assigned_string(method, group_node.id, call.lineno)
        if group and group + '.' + first.value != key:
            continue
        value_node = next((kw.value for kw in call.keywords
                           if kw.arg == 'value'), None)
        if value_node is None and len(call.args) > 1:
            value_node = call.args[1]
        if value_node is None:
            continue
        if isinstance(value_node, ast.Name):
            assigned = []
            for child in ast.walk(method):
                if isinstance(child, ast.Assign) and child.lineno < call.lineno:
                    if any(isinstance(target, ast.Name) and
                           target.id == value_node.id
                           for target in child.targets):
                        assigned.append(child)
            if assigned:
                target_assignment = max(assigned, key=lambda node: node.lineno)
                return call, target_assignment.value
        return call, value_node
    return None


def _line_offsets(source: str) -> List[int]:
    """Return character offsets for each one-based source line."""
    offsets = [0]
    for match in re.finditer('\n', source):
        offsets.append(match.end())
    return offsets


def _span(source: str, node: ast.AST) -> Tuple[int, int]:
    """Convert an AST node's line/column range to source offsets."""
    offsets = _line_offsets(source)
    start = offsets[node.lineno - 1] + node.col_offset
    end = offsets[node.end_lineno - 1] + node.end_col_offset
    return start, end


def _render_value(value: Any, indent: str = '') -> str:
    """Render a Python literal compactly without trailing continuations."""
    rendered = pprint.pformat(value, sort_dicts=False, width=72)
    lines = rendered.splitlines()
    return ('\n' + indent).join(lines)


def preview_apply(analysis: Dict[str, Any], change_ids: Sequence[str]
                  ) -> Dict[str, Any]:
    """Build source text and a unified diff for selected proposals."""
    selected = analysis.get('selected')
    if selected is None:
        raise ValueError('select a demo before applying changes')
    source_path = str(selected['source'])
    before = Path(source_path).read_text(encoding='utf-8')
    class_node = _class_node(before, selected['class_name'])
    accepted = set(change_ids)
    proposals = [item for item in analysis.get('proposals', [])
                 if item['id'] in accepted]
    unknown = accepted - {item['id'] for item in proposals}
    if unknown:
        raise ValueError('unknown change id(s): {0}'.format(
            ', '.join(sorted(unknown))))
    replacements: List[Tuple[int, int, str]] = []
    insertions: Dict[str, List[Dict[str, Any]]] = dict()
    for item in proposals:
        found = _find_set_call(class_node, item['method'], item['key'])
        if found is not None:
            _, value_node = found
            start, end = _span(before, value_node)
            indentation = before.splitlines()[value_node.lineno - 1][:
                value_node.col_offset]
            replacements.append((start, end,
                                 _render_value(item['new'], indentation)))
        else:
            insertions.setdefault(item['method'], []).append(item)
    updated = before
    for start, end, replacement in sorted(replacements, reverse=True):
        updated = updated[:start] + replacement + updated[end:]
    if insertions:
        updated = _insert_proposals(updated, selected['class_name'], insertions)
    compile(updated, source_path, 'exec')
    diff = ''.join(difflib.unified_diff(before.splitlines(True),
                                       updated.splitlines(True),
                                       fromfile=source_path,
                                       tofile=source_path))
    return dict(source=source_path, before=before, after=updated, diff=diff,
                proposals=proposals)


def _insert_proposals(source: str, class_name: str,
                      insertions: Dict[str, List[Dict[str, Any]]]) -> str:
    """Insert missing constants at the end of their owning methods."""
    class_node = _class_node(source, class_name)
    offsets = _line_offsets(source)
    edits: List[Tuple[int, int, str]] = []
    for method_name, items in insertions.items():
        method = next((node for node in class_node.body
                       if isinstance(node, ast.FunctionDef) and
                       node.name == method_name), None)
        if method is None or not method.end_lineno:
            raise ValueError('method not found: {0}'.format(method_name))
        insert_at = offsets[method.end_lineno - 1] + len(
            source.splitlines(True)[method.end_lineno - 1])
        lines = ['', '        # =====================================================================']
        current_group = None
        for item in items:
            group = item['key'].rsplit('.', 1)[0]
            if group != current_group:
                if current_group is not None:
                    lines.append('')
                lines.append('        # Portable yaml parameters: {0}'.format(
                    group))
                lines.append('        # =====================================================================')
                current_group = group
            leaf = item['key'].rsplit('.', 1)[-1]
            rendered = _render_value(item['new'], ' ' * 23)
            lines.append("        self.cdict.set('{0}', group='{1}', "
                         "source=__NAME__,".format(leaf, group))
            lines.append('                       value={0})'.format(rendered))
        lines.append('')
        edits.append((insert_at, insert_at, '\n'.join(lines)))
    updated = source
    for start, end, text in sorted(edits, reverse=True):
        updated = updated[:start] + text + updated[end:]
    return updated


def apply(analysis: Dict[str, Any], change_ids: Sequence[str]) -> Dict[str, Any]:
    """Apply selected proposals atomically to the demo source file."""
    preview = preview_apply(analysis, change_ids)
    if not preview['diff']:
        return dict(source=preview['source'], changed=False,
                    applied=len(preview['proposals']), diff='')
    target = Path(preview['source'])
    mode = stat.S_IMODE(target.stat().st_mode)
    descriptor, temp_name = tempfile.mkstemp(prefix=target.name + '.',
                                             dir=str(target.parent), text=True)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            stream.write(preview['after'])
        os.chmod(temp_name, mode)
        os.replace(temp_name, target)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise
    return dict(source=preview['source'], changed=True,
                applied=len(preview['proposals']), diff=preview['diff'])


def print_analysis(result: Dict[str, Any], json_output: bool = False) -> None:
    """Print an analysis result for a human or JSON consumer."""
    if json_output:
        print(JSON_PREFIX + json.dumps(result, default=str))
        return
    print('Yaml: {0}'.format(result['yaml']))
    if result.get('selected') is None:
        print('\nMatching demos:')
        for index, candidate in enumerate(result.get('candidates', []), start=1):
            reasons = ', '.join(candidate.get('reasons') or []) or 'registered'
            print('{0}. {1} ({2}) score={3}: {4}'.format(
                index, candidate['key'], candidate['instmode'],
                candidate['score'], reasons))
        return
    selected = result['selected']
    print('Demo: {0} ({1})'.format(selected['key'], selected['instmode']))
    proposals = result.get('proposals', [])
    print('Portable changes: {0}'.format(len(proposals)))
    for index, proposal in enumerate(proposals, start=1):
        print('{0}. [{1}] {2}: {3!r} -> {4!r}'.format(
            index, proposal['method'], proposal['key'], proposal['old'],
            proposal['new']))


def _select_demo(result: Dict[str, Any]) -> str:
    """Prompt for a demo candidate and return its registered key."""
    candidates = result.get('candidates') or []
    if not candidates:
        raise ValueError('no registered demos found')
    if len(candidates) == 1:
        return candidates[0]['key']
    print_analysis(result)
    default = 1 if candidates[0].get('score', 0) > 0 else ''
    prompt = '\nSelect demo [{0}]: '.format(default) if default else '\nSelect demo: '
    answer = input(prompt).strip() or str(default)
    try:
        index = int(answer)
    except ValueError as error:
        raise ValueError('selection must be a candidate number') from error
    if index < 1 or index > len(candidates):
        raise ValueError('selection is outside the candidate list')
    return candidates[index - 1]['key']


def _prompt_changes(result: Dict[str, Any]) -> List[str]:
    """Prompt once for every portable proposal."""
    accepted = []
    for proposal in result.get('proposals', []):
        print('\n{0} [{1}]'.format(proposal['key'], proposal['method']))
        print('  old: {0!r}'.format(proposal['old']))
        print('  new: {0!r}'.format(proposal['new']))
        answer = input('Apply this change? [y/N]: ').strip().lower()
        if answer in {'y', 'yes'}:
            accepted.append(proposal['id'])
    return accepted


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the yaml-to-demo updater command line."""
    if argv is None:
        argv = sys.argv[1:]
    parser = argparse.ArgumentParser(
        description='Analyze a POGOS yaml and update a registered demo')
    parser.add_argument('yaml_file', help='source POGOS yaml file')
    parser.add_argument('--demo', default='', help='registered demo key')
    parser.add_argument('--instmode', default='', help='instrument mode')
    parser.add_argument('--analyse', action='store_true',
                        help='analyze and print proposals without changing files')
    parser.add_argument('--json', action='store_true', help='emit JSON result')
    parser.add_argument('--yes', action='store_true',
                        help='accept every proposed change without prompting')
    args = parser.parse_args(list(argv))
    try:
        initial = analyze(args.yaml_file, args.demo, args.instmode)
        demo_key = args.demo or ('' if args.analyse else _select_demo(initial))
        if not demo_key:
            print_analysis(initial, args.json)
            return 0
        result = analyze(args.yaml_file, demo_key, args.instmode)
        if args.analyse:
            print_analysis(result, args.json)
            return 0
        proposed_ids = [item['id'] for item in result.get('proposals', [])]
        accepted = proposed_ids if args.yes else _prompt_changes(result)
        if not accepted:
            print('No changes selected.')
            return 0
        preview = preview_apply(result, accepted)
        print(preview['diff'], end='')
        if not args.yes:
            confirm = input('\nWrite selected changes to {0}? [y/N]: '.format(
                preview['source'])).strip().lower()
            if confirm not in {'y', 'yes'}:
                print('No files changed.')
                return 0
        outcome = apply(result, accepted)
        print('Applied {0} change(s) to {1}'.format(outcome['applied'],
                                                   outcome['source']))
        return 0
    except (OSError, SyntaxError, ValueError) as error:
        if args.json:
            print(JSON_PREFIX + json.dumps(dict(error=str(error))))
        else:
            parser.error(str(error))
        return 2


# =============================================================================
# Start of code
# =============================================================================
if __name__ == '__main__':
    raise SystemExit(main())

# =============================================================================
# End of code
# =============================================================================
