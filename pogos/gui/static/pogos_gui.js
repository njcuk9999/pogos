/* ==========================================================================
   POGOS gui - page logic (namespace P)

   Built on the shared aperocore gui scripts (GUI namespace). Sections:
     P          path bar (page lock), yaml lists, parameter tool tips
     P.setup    Setup tab (pogos_setup form)
     P.edit     Edit tab (yaml form / raw editor, review + save,
                pogos_edit)
     P.run      Run tab (pogos_run single process / batch script)
     P.tpl      batch templates
     P.act      Actions tab (pogos_config, pogos_reset, diffs)
     P.plots    Plots tab (tree + gallery)
     P.files    Files tab (project organiser)
   ========================================================================== */
GUI.config.storagePrefix = 'pogos-gui';
var P = {path: null, yamls: [], params: {}, extraYamls: []};

/* ---- helpers ------------------------------------------------------------ */
P.$ = function (id) { return document.getElementById(id); };

P.levelKind = function (level) {
    // CSS colour name shared with the Demos catalog
    if (level === 'Pre-extraction') { return 'pre'; }
    if (level === 'Extraction') { return 'extract'; }
    if (level === 'Post-extraction') { return 'post'; }
    return '';
};

P.flavourLevel = function (name) {
    // flavour metadata is loaded with the parameter descriptions
    var flavours = (P.docs && P.docs.flavours) || [];
    for (var fi = 0; fi < flavours.length; fi++) {
        if (flavours[fi].name === name) { return flavours[fi].level; }
    }
    // setup choices are useful while the slower parameter probe is loading
    var instruments = (P.setup && P.setup.choices || {}).instruments || [];
    for (var ii = 0; ii < instruments.length; ii++) {
        var modes = instruments[ii].modes || [];
        for (var mi = 0; mi < modes.length; mi++) {
            var levels = modes[mi].levels || [];
            for (var li = 0; li < levels.length; li++) {
                var steps = levels[li].steps || [];
                for (var si = 0; si < steps.length; si++) {
                    if (steps[si].name === name) { return levels[li].name; }
                }
            }
        }
    }
    return '';
};

P.levelPill = function (level, label) {
    var kind = P.levelKind(level);
    var classes = kind ? ' pill demo-level-pill demo-level-' + kind :
        ' pill ok';
    return '<span class="' + classes.trim() + '">' + GUI.esc(label) +
        '</span>';
};

P.cycleTableSort = function (sort, key) {
    if (sort.key !== key) { return {key: key, asc: true}; }
    return sort.asc ? {key: key, asc: false} : {key: null, asc: true};
};

P.updateSortHeads = function (selector, sort) {
    document.querySelectorAll(selector).forEach(function (button) {
        var active = button.getAttribute('data-sort-key') === sort.key;
        var mark = button.querySelector('.pm-sort-mark');
        button.parentNode.setAttribute('aria-sort', active ?
            (sort.asc ? 'ascending' : 'descending') : 'none');
        button.title = active ? (sort.asc ? 'Sort descending; third click ' +
            'removes sorting' : 'Remove sorting') : 'Sort ascending';
        if (mark) { mark.innerHTML = active ? (sort.asc ? '&uarr;' :
            '&darr;') : ''; }
    });
};

P.fillSelectFilter = function (select, values, selected) {
    var unique = [];
    values.forEach(function (value) {
        if (value && unique.indexOf(value) < 0) { unique.push(value); }
    });
    unique.sort(function (a, b) { return a.localeCompare(b); });
    select.innerHTML = '<option value="">All</option>' + unique.map(
        function (value) {
            return '<option value="' + GUI.esc(value) + '">' +
                GUI.esc(value) + '</option>';
        }).join('');
    select.value = unique.indexOf(selected) >= 0 ? selected : '';
};

P.filteredTableRows = function (rows, filters, valueFor) {
    return rows.filter(function (row) {
        return Object.keys(filters).every(function (key) {
            var wanted = String(filters[key] || '').trim().toLowerCase();
            if (!wanted) { return true; }
            var values = valueFor(row, key);
            if (!Array.isArray(values)) { values = [values]; }
            return values.some(function (value) {
                return String(value || '').toLowerCase().indexOf(wanted) >= 0;
            });
        });
    });
};

P.sortTableRows = function (rows, sort, valueFor) {
    if (!sort.key) { return rows; }
    return rows.slice().sort(function (left, right) {
        var avalue = valueFor(left, sort.key);
        var bvalue = valueFor(right, sort.key);
        var order;
        if (typeof avalue === 'number' || typeof bvalue === 'number') {
            order = Number(avalue || 0) - Number(bvalue || 0);
        } else {
            order = String(avalue || '').localeCompare(String(bvalue || ''),
                                                       undefined,
                                                       {numeric: true});
        }
        return sort.asc ? order : -order;
    });
};

P.refreshSummaryPills = function () {
    var summaries = [
        ['edit-summary', P.edit && P.edit.path],
        ['run-summary', P.$('run-select') && P.$('run-select').value],
        ['act-summary', P.$('act-select') && P.$('act-select').value]
    ];
    summaries.forEach(function (item) {
        var holder = P.$(item[0]);
        if (holder && item[1]) { holder.innerHTML = P.pills(P.summaryOf(item[1])); }
    });
};

P.debounce = function (fn, ms) {
    // call fn once, ms after the last call
    var timer = null;
    return function () {
        var args = arguments;
        clearTimeout(timer);
        timer = setTimeout(function () { fn.apply(null, args); }, ms);
    };
};

P.pills = function (summary) {
    // html summary of a yaml (path, mode, project, steps, version)
    if (!summary) { return ''; }
    var html = '<span class="path">' + GUI.esc(summary.path) + '</span>';
    if (summary.error) {
        return html + ' <span class="pill bad">' + GUI.esc(summary.error) +
            '</span>';
    }
    if (summary.instmode) { html += ' <span class="pill run">' +
        GUI.esc(summary.instmode) + '</span>'; }
    if (summary.project) { html += ' <span class="pill">project: ' +
        GUI.esc(summary.project) + '</span>'; }
    (summary.steps || []).forEach(function (step) {
        html += ' ' + P.levelPill(P.flavourLevel(step), step);
    });
    if (summary.version) { html += ' <span class="pill">v' +
        GUI.esc(summary.version) + '</span>'; }
    if (!summary.pogos) { html += ' <span class="pill warn">not a POGOS ' +
        'yaml?</span>'; }
    if (summary.mtime) { html += ' <span class="muted">modified ' +
        GUI.fmtAge(summary.mtime) + '</span>'; }
    return html;
};

/* ---- POGOS path (the page is locked until it is set) -------------------- */
P.setLocked = function (locked) {
    P.$('main-wrap').classList.toggle('locked', locked);
    P.$('pogos-path').classList.toggle('unset', locked);
    document.querySelectorAll('#tabbar button').forEach(function (btn) {
        if (btn.id !== 'tab-btn-info') { btn.disabled = locked; }
    });
    if (locked && GUI.currentTab !== 'info') { GUI.setTab('info'); }
};

P.pathOpened = function (path, info) {
    // the server accepted a POGOS path
    var first = P.path !== path;
    P.path = path;
    P.$('pogos-path').value = path;
    GUI.store('path', path);
    var status = P.$('path-status');
    status.className = 'path-status ok';
    status.textContent = info ? info.nyamls + ' yaml(s), ' + info.nprojects +
        ' project(s)' : '';
    P.setLocked(false);
    if (first) { P.refreshAll(); }
};

P.applyPath = function () {
    var path = P.$('pogos-path').value.trim();
    var status = P.$('path-status');
    if (!path) { GUI.toast('Enter the POGOS path', 'bad'); return; }
    GUI.post('api/pogos/path', {path: path}).then(function (res) {
        if (res.success) { P.pathOpened(res.info.path, res.info); return; }
        if (res.missing) {
            return GUI.confirm('Create POGOS path', '<code>' +
                GUI.esc(res.info.path) + '</code> does not exist. Create it ' +
                '(with <code>yamls/</code> and <code>projects/</code>)?',
                'Create').then(function (ok) {
                    if (!ok) { return; }
                    return GUI.post('api/pogos/path', {path: path,
                                                       create: true})
                        .then(function (res2) {
                            if (res2.success) {
                                P.pathOpened(res2.info.path, res2.info);
                            } else { GUI.toast(res2.message, 'bad'); }
                        });
                });
        }
        status.className = 'path-status bad';
        status.textContent = res.message;
    }).catch(GUI.fail);
};

P.autoOpenPath = function (path) {
    // open a remembered path without asking (only if it is valid - nothing
    //   is created; otherwise the page stays locked with the reason shown)
    if (!path) { return; }
    GUI.post('api/pogos/path', {path: path}).then(function (res) {
        if (res.success) { P.pathOpened(res.info.path, res.info); return; }
        var status = P.$('path-status');
        status.className = 'path-status bad';
        status.textContent = res.message || 'not a valid POGOS path';
    }).catch(function () { return null; });
};

P.browsePath = function () {
    GUI.pickFile({title: 'Choose the POGOS path', any: true, dirs: true,
                  start: P.$('pogos-path').value || ''})
        .then(function (path) {
            if (path) { P.$('pogos-path').value = path; P.applyPath(); }
        });
};

P.refreshAll = function () {
    // reload everything that depends on the POGOS path
    if (!P.path) { return; }
    P.loadYamls();
    P.tpl.refreshNames();
    if (GUI.currentTab === 'plots') { P.plots.refresh(); }
    if (GUI.currentTab === 'files') { P.files.refresh(); }
};

/* ---- yaml lists (Edit / Run / Actions selects) -------------------------- */
P.yamlFilter = {instrument: '', mode: '', object: '', query: ''};

P.loadYamls = function () {
    return GUI.get('api/pogos/yamls').then(function (data) {
        P.yamls = data.yamls;
        ['edit-select', 'run-select', 'act-select'].forEach(P.fillYamlSelect);
        P.run.selected();
        P.act.selected();
    }).catch(GUI.fail);
};

P.summaryOf = function (path) {
    var all = P.yamls.concat(P.extraYamls);
    for (var it = 0; it < all.length; it++) {
        if (all[it].path === path) { return all[it]; }
    }
    return null;
};

P.yamlModeInfo = function (summary) {
    var instmode = summary.instmode || '';
    var instruments = (P.setup.choices || {}).instruments || [];
    for (var ii = 0; ii < instruments.length; ii++) {
        var instrument = instruments[ii];
        for (var mi = 0; mi < instrument.modes.length; mi++) {
            var mode = instrument.modes[mi];
            if (mode.name === instmode) {
                return {instrument: instrument.name, mode: mode.label,
                        value: mode.name};
            }
        }
    }
    var parts = instmode.split('.');
    return {instrument: parts.slice(0, 2).join('.'),
            mode: parts.slice(2).join('.'), value: instmode};
};

P.yamlFilterActive = function () {
    return ['instrument', 'mode', 'object', 'query'].some(function (key) {
        return !!P.yamlFilter[key];
    });
};

P.yamlMatchesFilter = function (summary) {
    var filters = P.yamlFilter;
    var modeInfo = P.yamlModeInfo(summary);
    var haystack = [summary.name, summary.path, summary.instmode,
                    summary.project, summary.object,
                    (summary.steps || []).join(' ')].join(' ').toLowerCase();
    var objectName = String(summary.object || summary.project || '')
        .toLowerCase();
    return (!filters.instrument ||
            modeInfo.instrument === filters.instrument) &&
        (!filters.mode || modeInfo.value === filters.mode) &&
        (!filters.object || objectName.indexOf(
            filters.object.toLowerCase()) >= 0) &&
        (!filters.query || haystack.indexOf(filters.query.toLowerCase()) >= 0);
};

P.filteredYamls = function (items) {
    return items.filter(P.yamlMatchesFilter);
};

P.updateYamlFilterButtons = function () {
    var total = P.yamls.length + P.extraYamls.length;
    var shown = P.filteredYamls(P.yamls.concat(P.extraYamls)).length;
    var active = P.yamlFilterActive();
    document.querySelectorAll('[data-yaml-filter]').forEach(function (button) {
        button.classList.toggle('active', active);
        button.textContent = active ? 'Filter yaml files (' + shown + '/' +
            total + ')' : 'Filter yaml files';
    });
};

P.fillYamlSelect = function (id) {
    var select = P.$(id);
    var current = select.value || GUI.recall('yaml-' + id, '');
    var yamls = P.filteredYamls(P.yamls);
    var extra = P.filteredYamls(P.extraYamls);
    var count = P.yamlFilterActive() ? yamls.length + ' of ' +
        P.yamls.length + ' match' : P.yamls.length + ' in yamls/';
    var html = '<option value="">-- choose a yaml (' + count +
        ') --</option>';
    yamls.forEach(function (y) {
        html += '<option value="' + GUI.esc(y.path) + '">' + GUI.esc(y.name) +
            (y.instmode ? '  [' + GUI.esc(y.instmode) + ']' : '') +
            (y.object ? '  ' + GUI.esc(y.object) :
                (y.project ? '  ' + GUI.esc(y.project) : '')) + '</option>';
    });
    if (extra.length) {
        html += '<optgroup label="Other files">';
        extra.forEach(function (y) {
            html += '<option value="' + GUI.esc(y.path) + '">' +
                GUI.esc(y.path) + '</option>';
        });
        html += '</optgroup>';
    }
    select.innerHTML = html;
    var summary = current ? P.summaryOf(current) : null;
    if (summary && P.yamlMatchesFilter(summary)) { select.value = current; }
    P.updateYamlFilterButtons();
};

P.yamlFilter.unique = function (items) {
    return items.filter(function (value, index, values) {
        return value && values.indexOf(value) === index;
    }).sort();
};

P.yamlFilter.renderControls = function () {
    var all = P.yamls.concat(P.extraYamls);
    var instruments = P.yamlFilter.unique(all.map(function (summary) {
        return P.yamlModeInfo(summary).instrument;
    }));
    var modeItems = all.map(function (summary) {
        return P.yamlModeInfo(summary);
    }).filter(function (item) {
        return item.value && (!P.yamlFilter.instrument ||
            item.instrument === P.yamlFilter.instrument);
    });
    var modes = P.yamlFilter.unique(modeItems.map(function (item) {
        return item.value;
    }));
    P.$('yaml-filter-instrument').innerHTML =
        '<option value="">All instruments</option>' +
        instruments.map(function (value) {
            return '<option value="' + GUI.esc(value) + '">' +
                GUI.esc(value) + '</option>';
        }).join('');
    P.$('yaml-filter-instrument').value = P.yamlFilter.instrument;
    P.$('yaml-filter-mode').innerHTML = '<option value="">All modes</option>' +
        modes.map(function (value) {
            var info = modeItems.filter(function (item) {
                return item.value === value;
            })[0];
            return '<option value="' + GUI.esc(value) + '">' +
                GUI.esc(info.mode) + '</option>';
        }).join('');
    if (modes.indexOf(P.yamlFilter.mode) < 0) { P.yamlFilter.mode = ''; }
    P.$('yaml-filter-mode').value = P.yamlFilter.mode;
    var objects = P.yamlFilter.unique(all.map(function (summary) {
        return summary.object;
    }));
    P.$('yaml-filter-objects').innerHTML = objects.map(function (value) {
        return '<option value="' + GUI.esc(value) + '"></option>';
    }).join('');
};

P.yamlFilter.renderCount = function () {
    var all = P.yamls.concat(P.extraYamls);
    var count = P.filteredYamls(all).length;
    P.$('yaml-filter-count').textContent = count + ' of ' + all.length +
        ' yaml file(s) match';
};

P.yamlFilter.apply = function () {
    P.yamlFilter.instrument = P.$('yaml-filter-instrument').value;
    P.yamlFilter.mode = P.$('yaml-filter-mode').value;
    P.yamlFilter.object = P.$('yaml-filter-object').value.trim();
    P.yamlFilter.query = P.$('yaml-filter-query').value.trim();
    ['edit-select', 'run-select', 'act-select'].forEach(P.fillYamlSelect);
    P.yamlFilter.renderCount();
};

P.yamlFilter.clear = function () {
    P.yamlFilter.instrument = '';
    P.yamlFilter.mode = '';
    P.yamlFilter.object = '';
    P.yamlFilter.query = '';
    P.$('yaml-filter-object').value = '';
    P.$('yaml-filter-query').value = '';
    P.yamlFilter.renderControls();
    P.yamlFilter.apply();
};

P.yamlFilter.open = function () {
    var body = '<div class="yaml-filter-grid">' +
        '<div class="field"><label class="field-label" ' +
        'for="yaml-filter-instrument">Instrument</label>' +
        '<select id="yaml-filter-instrument"></select></div>' +
        '<div class="field"><label class="field-label" ' +
        'for="yaml-filter-mode">Mode</label>' +
        '<select id="yaml-filter-mode"></select></div>' +
        '<div class="field wide"><label class="field-label" ' +
        'for="yaml-filter-object">Object</label>' +
        '<input id="yaml-filter-object" type="search" ' +
        'list="yaml-filter-objects" placeholder="Search or choose an ' +
        'object"><datalist id="yaml-filter-objects"></datalist></div>' +
        '<div class="field wide"><label class="field-label" ' +
        'for="yaml-filter-query">Search</label>' +
        '<input id="yaml-filter-query" type="search" placeholder="File ' +
        'name, project, description, step..."></div></div>' +
        '<div id="yaml-filter-count" class="yaml-filter-count muted ' +
        'small"></div>';
    GUI.dialog({id: 'yaml-filter-dialog', title: 'Filter yaml files',
                narrow: true, body: body,
                buttons: [{label: 'Clear filters',
                           onclick: P.yamlFilter.clear},
                          {label: 'Done', cls: 'primary'}]});
    P.yamlFilter.renderControls();
    P.$('yaml-filter-object').value = P.yamlFilter.object;
    P.$('yaml-filter-query').value = P.yamlFilter.query;
    P.$('yaml-filter-instrument').onchange = function () {
        P.yamlFilter.instrument = this.value;
        P.yamlFilter.mode = '';
        P.yamlFilter.renderControls();
        P.yamlFilter.apply();
    };
    P.$('yaml-filter-mode').onchange = P.yamlFilter.apply;
    P.$('yaml-filter-object').oninput = P.debounce(P.yamlFilter.apply, 120);
    P.$('yaml-filter-query').oninput = P.debounce(P.yamlFilter.apply, 120);
    P.yamlFilter.renderCount();
};

P.browseYaml = function (selectId) {
    // pick a yaml anywhere on disk and add it to the selects
    return GUI.pickFile({title: 'Open a yaml file', any: true,
                         ext: ['.yaml', '.yml'],
                         start: P.path ? P.path + '/yamls' : ''})
        .then(function (path) {
            if (!path) { return null; }
            return GUI.get('api/pogos/yaml', {path: path}).then(function (d) {
                if (!P.summaryOf(d.path)) { P.extraYamls.push(d.summary); }
                ['edit-select', 'run-select', 'act-select']
                    .forEach(P.fillYamlSelect);
                P.$(selectId).value = d.path;
                return d.path;
            });
        }).catch(GUI.fail);
};

P.selectYaml = function (selectId, path) {
    // choose a yaml in a select (adding it if needed)
    if (!P.summaryOf(path)) {
        P.extraYamls.push({path: path, name: GUI.basename(path)});
        ['edit-select', 'run-select', 'act-select'].forEach(P.fillYamlSelect);
    }
    P.$(selectId).value = path;
    GUI.store('yaml-' + selectId, path);
};

/* ---- parameter descriptions (hover tool tips) --------------------------- */
P.loadParams = function () {
    // descriptions of every POGOS constant (probed once by the server)
    return GUI.get('api/pogos/param_info').then(function (data) {
        P.params = data.params || {};
        P.docs.flavours = data.flavours || [];
        P.copyRequirements = data.copy_requirements || [];
        P.refreshSummaryPills();
        if (P.run.info) { P.run.renderInfo(); }
        if (P.edit.outline) { P.edit.renderForm(); }
        if (GUI.currentTab === 'docs') { P.docs.renderList(); }
    }).catch(function (err) { console.log('param info: ' + err.message); });
};

P.paramMeta = function (info) {
    // "type: str | default: None | options: a, b" line of a constant
    if (!info) { return ''; }
    var parts = [];
    if (info.dtype) {
        var dtype = info.dtype;
        if (info.dtypei) { dtype += '[' + info.dtypei + ']'; }
        parts.push('type: ' + dtype);
    }
    if (info.length !== null && info.length !== undefined) {
        parts.push('length: ' + info.length);
    }
    if (info.minimum !== null && info.minimum !== undefined) {
        parts.push('min: ' + info.minimum);
    }
    if (info.maximum !== null && info.maximum !== undefined) {
        parts.push('max: ' + info.maximum);
    }
    parts.push('default: ' + (info.default === null ? 'None' :
        (typeof info.default === 'object' ? JSON.stringify(info.default) :
         String(info.default))));
    if (info.options && info.options.length) {
        parts.push('options: ' + info.options.join(', '));
    }
    return parts.join('  |  ');
};

P.paramDescription = function (info, full) {
    if (!info) { return ''; }
    if (full) { return info.long_description || info.description || ''; }
    return info.description || info.short || '';
};

P.tipEl = null;
// tool tips show at most this many characters of a description
P.TIP_MAX = 420;

P.showTip = function (el, ev) {
    var key = el.getAttribute('data-param');
    var info = P.params[key];
    var extra = el.getAttribute('data-tip') || '';
    if (!info && !extra) { return; }
    if (!P.tipEl) {
        P.tipEl = document.createElement('div');
        P.tipEl.className = 'param-tip';
        document.body.appendChild(P.tipEl);
    }
    // expanded descriptions are cut: the full text is on the Docs tab
    var text = P.paramDescription(info, true);
    var cut = text.length > P.TIP_MAX || (info && info.long_description &&
                             info.long_description !== info.description);
    if (text.length > P.TIP_MAX) {
        text = text.slice(0, P.TIP_MAX).replace(/\s+\S*$/, '') + ' ...';
    } else if (cut) { text += ' ...'; }
    P.tipEl.innerHTML = '<span class="pt-key">' + GUI.esc(key) + '</span>' +
        GUI.esc(text) + (cut ? '<span class="pt-meta">Click the parameter ' +
        'name for the full description (Docs tab)</span>' : '') +
        (extra ? (info ? '\n\n' : '') + GUI.esc(extra) : '') +
        (info ? '<span class="pt-meta">' + GUI.esc(P.paramMeta(info)) +
         '</span>' : '');
    P.tipEl.style.display = 'block';
    P.moveTip(ev);
};

P.moveTip = function (ev) {
    if (!P.tipEl || P.tipEl.style.display !== 'block') { return; }
    var x = ev.clientX + 14;
    var y = ev.clientY + 16;
    var w = P.tipEl.offsetWidth;
    var h = P.tipEl.offsetHeight;
    if (x + w > window.innerWidth - 8) { x = window.innerWidth - w - 8; }
    if (y + h > window.innerHeight - 8) { y = ev.clientY - h - 12; }
    P.tipEl.style.left = Math.max(4, x) + 'px';
    P.tipEl.style.top = Math.max(4, y) + 'px';
};

P.hideTip = function () {
    if (P.tipEl) { P.tipEl.style.display = 'none'; }
};

document.addEventListener('mouseover', function (ev) {
    var el = ev.target.closest ? ev.target.closest('[data-param]') : null;
    if (el) { P.showTip(el, ev); } else { P.hideTip(); }
});
document.addEventListener('mousemove', P.moveTip);
document.addEventListener('click', function (ev) {
    // parameter names (and "more in Docs" links) show the full
    //   description over the page (the Docs tab is one click further)
    var el = ev.target.closest ? ev.target.closest('[data-doc]') : null;
    if (el && P.docs) {
        ev.preventDefault();
        P.hideTip();
        P.docs.popup(el.getAttribute('data-doc'));
    }
});
document.addEventListener('scroll', P.hideTip, true);

/* ==========================================================================
   Setup
   ========================================================================== */
P.setup = {choices: null, demos: [], demoKey: '', autoProject: null,
           demoCounts: null};

P.setup.init = function () {
    GUI.get('api/pogos/setup_choices').then(function (data) {
        P.setup.choices = data;
        P.refreshSummaryPills();
        // restore the last instrument / mode (if any)
        var wanted = GUI.recall('setup-mode', null);
        var inst = null;
        data.instruments.forEach(function (i) {
            i.modes.forEach(function (m) { if (m.name === wanted) {
                inst = i.number; } });
        });
        P.setup.renderInstruments(inst);
        P.setup.renderModes(inst ? wanted : null);
        // the demo counts of the mode cards (a slower probe)
        GUI.get('api/pogos/demo_counts').then(function (res) {
            P.setup.demoCounts = res.counts || {};
            P.setup.fillModeCounts();
        }).catch(function () {
            P.setup.demoCounts = false;
            P.setup.fillModeCounts();
        });
    }).catch(GUI.fail);
    ['setup-data-path', 'setup-yaml', 'setup-local']
        .forEach(function (id) {
            P.$(id).addEventListener('input', P.setup.changed);
        });
    P.$('setup-project').addEventListener('input', function () {
        // a typed name is never replaced by a demo project name
        P.setup.autoProject = null;
        P.setup.changed();
    });
    P.$('setup-symlink').onchange = P.setup.changed;
    P.$('setup-messy').onchange = function () {
        P.$('setup-symlink').disabled = this.checked;
        P.setup.changed();
    };
    P.$('setup-project').addEventListener('input',
                                          P.debounce(P.setup.checkName, 400));
    P.$('setup-demo-filter').oninput = P.setup.renderDemos;
    document.querySelectorAll('input[name="setup-dl"]').forEach(function (r) {
        r.onchange = function () {
            P.$('setup-local-row').style.display =
                P.setup.download() === 'local' ? '' : 'none';
            P.setup.markChoices('setup-download');
            P.setup.changed();
        };
    });
    P.setup.markChoices('setup-download');
};

P.setup.useGlobalPath = function () {
    P.$('setup-data-path').value = P.path || '';
    P.setup.changed();
};

P.setup.fromDemo = function (demo) {
    // Apply a catalog row through the existing setup controls.
    if (!demo || !P.setup.choices) {
        GUI.toast('Setup choices are still loading', 'bad');
        return;
    }
    var fullMode = demo.instrument + '.' + demo.mode;
    var instrument = P.setup.choices.instruments.filter(function (inst) {
        return inst.modes.some(function (mode) {
            return mode.name === fullMode;
        });
    })[0];
    var mode = instrument && instrument.modes.filter(function (item) {
        return item.name === fullMode;
    })[0];
    if (!instrument || !mode || !mode.enabled) {
        GUI.toast('This demo mode is not currently supported', 'bad');
        return;
    }
    GUI.setTab('setup');
    P.setup.renderInstruments(instrument.number);
    P.setup.renderModes(fullMode);
    mode.levels.forEach(function (level, lit) {
        document.querySelectorAll('input[name="setup-level-' + lit + '"]')
            .forEach(function (input) {
                input.checked = !input.value;
            });
        P.setup.markChoices('setup-level-' + lit + '-grid');
    });
    GUI.store('setup-mode', fullMode);
    GUI.store('setup-steps-' + fullMode, P.setup.steps());
    P.setup.requestedDemoKey = demo.setup_key;
    P.setup.loadDemos(true);
    P.setup.changed();
    P.$('setup-sec-2').scrollIntoView({behavior: 'smooth', block: 'start'});
};

P.setup.enable = function (section, on) {
    // grey out a section until the one before it is chosen
    P.$('setup-sec-' + section).classList.toggle('disabled', !on);
};

P.setup.instrument = function () {
    var checked = document.querySelector(
        'input[name="setup-instrument"]:checked');
    if (!checked || !P.setup.choices) { return null; }
    var number = Number(checked.value);
    return P.setup.choices.instruments.filter(function (inst) {
        return inst.number === number; })[0] || null;
};

P.setup.mode = function () {
    var checked = document.querySelector('input[name="setup-mode"]:checked');
    var inst = P.setup.instrument();
    if (!checked || !inst) { return null; }
    return inst.modes.filter(function (m) {
        return m.name === checked.value; })[0] || null;
};

P.setup.markChoices = function (containerId) {
    // highlight the selected choice cards of a container
    P.$(containerId).querySelectorAll('.choice').forEach(function (card) {
        var input = card.querySelector('input');
        card.classList.toggle('selected', !!(input && input.checked));
    });
};

P.setup.renderInstruments = function (selected) {
    // one card per instrument (with its number of supported modes)
    var holder = P.$('setup-instruments');
    holder.innerHTML = P.setup.choices.instruments.map(function (inst) {
        var nok = inst.modes.filter(function (m) { return m.enabled; })
            .length;
        return '<label class="choice' + (nok ? '' : ' disabled') + '">' +
            '<input type="radio" name="setup-instrument" value="' +
            inst.number + '"' + (inst.number === selected ? ' checked' : '') +
            (nok ? '' : ' disabled') + '><span><span class="choice-title">' +
            inst.number + '. ' + GUI.esc(inst.name) + '</span><span ' +
            'class="choice-desc">' + nok + ' of ' + inst.modes.length +
            ' modes supported</span></span></label>';
    }).join('');
    holder.querySelectorAll('input').forEach(function (input) {
        input.onchange = function () {
            P.setup.markChoices('setup-instruments');
            P.setup.renderModes(null);
        };
    });
    P.setup.markChoices('setup-instruments');
};

P.setup.renderModes = function (wanted) {
    // the mode cards of the chosen instrument (greyed until one is chosen)
    var inst = P.setup.instrument();
    var holder = P.$('setup-modes');
    P.setup.enable(3, !!inst);
    P.$('setup-mode-note').textContent = inst ? '(' + inst.name + ')' :
        '(choose an instrument first)';
    if (!inst) {
        holder.innerHTML = '';
        P.setup.renderSteps();
        return;
    }
    holder.innerHTML = inst.modes.map(function (m) {
        return '<label class="choice' + (m.enabled ? '' : ' disabled') +
            '"><input type="radio" name="setup-mode" value="' +
            GUI.esc(m.name) + '"' + (m.enabled ? '' : ' disabled') +
            (m.name === wanted ? ' checked' : '') + '><span><span ' +
            'class="choice-title">' + m.number + '. ' + GUI.esc(m.label) +
            '</span><span class="choice-desc">' + GUI.esc(m.name) +
            (m.enabled ? '' : ' - not yet supported') + '</span>' +
            (m.enabled ? '<span class="choice-desc mode-counts" ' +
             'data-mode="' + GUI.esc(m.name) + '"></span>' : '') +
            '</span></label>';
    }).join('');
    P.setup.fillModeCounts();
    holder.querySelectorAll('input').forEach(function (input) {
        input.onchange = function () {
            GUI.store('setup-mode', input.value);
            P.setup.markChoices('setup-modes');
            P.setup.renderSteps();
        };
    });
    P.setup.markChoices('setup-modes');
    P.setup.renderSteps();
};

P.setup.fillModeCounts = function () {
    // "Supported flavours (n) demos (m)" on every enabled mode card
    var inst = P.setup.instrument();
    if (!inst) { return; }
    P.$('setup-modes').querySelectorAll('.mode-counts').forEach(function (el) {
        var name = el.getAttribute('data-mode');
        var mode = inst.modes.filter(function (m) {
            return m.name === name; })[0];
        var nflav = mode ? mode.levels.reduce(function (n, level) {
            return n + level.steps.length; }, 0) : 0;
        var counts = P.setup.demoCounts;
        // null = still probing, false = the probe failed
        var ndemo = counts === null ? '...' : counts === false ? '?' :
            (counts[name] || 0);
        // green when there are some, red when none (grey while probing)
        var cls = function (n) {
            return typeof n !== 'number' ? 'muted' : n > 0 ? 'cnt-ok' :
                'cnt-none'; };
        el.innerHTML = 'Supported <span class="' + cls(nflav) +
            '">flavours (' + nflav + ')</span>   <span class="' +
            cls(ndemo) + '">demos (' + ndemo + ')</span>';
        el.title = 'flavours: reduction steps that support this mode; ' +
            'demos: every demo object x combination of its flavours';
    });
};

P.setup.renderSteps = function () {
    var mode = P.setup.mode();
    var holder = P.$('setup-steps');
    P.setup.enable(4, !!mode);
    P.setup.enable(5, !!mode);
    if (!mode) {
        holder.innerHTML = '<p class="muted">Choose an instrument mode ' +
            'first.</p>';
        P.setup.demos = [];
        P.setup.renderDemos();
        P.setup.changed();
        return;
    }
    if (mode.levels.length === 0) {
        holder.innerHTML = '<div class="notice warn">No reduction steps ' +
            'support ' + GUI.esc(mode.name) + ' yet.</div>';
        P.setup.changed();
        return;
    }
    var saved = GUI.recall('setup-steps-' + mode.name, {});
    holder.innerHTML = mode.levels.map(function (level, lit) {
        // multiple choice levels use check boxes (Skip is exclusive)
        var type = level.multiple ? 'checkbox' : 'radio';
        var name = 'setup-level-' + lit;
        var chosen = saved[level.name] || [];
        var html = '<div class="step-level"><h4 data-param="GLOBAL.' +
            GUI.esc(level.arg.toUpperCase()) + '">' + GUI.esc(level.name) +
            (level.multiple ? ' <span class="muted small">(choose any, or ' +
             'skip)</span>' : '') + '</h4><div class="choice-grid" id="' +
            name + '-grid">';
        html += '<label class="choice"><input type="' + type + '" name="' +
            name + '" value="" data-skip="1"' + (chosen.length ? '' :
            ' checked') + '><span><span class="choice-title">Skip</span>' +
            '<span class="choice-desc">no ' +
            GUI.esc(level.name.toLowerCase()) + ' step</span></span></label>';
        level.steps.forEach(function (step) {
            html += '<label class="choice" data-param="RUN.' +
                GUI.esc(step.name) + '"><input type="' + type + '" name="' +
                name + '" value="' + GUI.esc(step.name) + '"' +
                (chosen.indexOf(step.name) >= 0 ? ' checked' : '') +
                '><span><span class="choice-title">' +
                P.levelPill(level.name, step.name) +
                '</span><span class="choice-desc">option ' + step.number +
                '</span></span></label>';
        });
        return html + '</div></div>';
    }).join('');
    mode.levels.forEach(function (level, lit) {
        var inputs = holder.querySelectorAll('input[name="setup-level-' +
                                             lit + '"]');
        inputs.forEach(function (input) {
            input.onchange = function () {
                if (level.multiple) {
                    // Skip excludes the steps (and the steps exclude Skip)
                    var skip = holder.querySelector('input[name="setup-level-' +
                                                    lit + '"][data-skip]');
                    if (input === skip && skip.checked) {
                        inputs.forEach(function (other) {
                            if (other !== skip) { other.checked = false; }
                        });
                    } else if (input !== skip && input.checked) {
                        skip.checked = false;
                    }
                    var any = Array.prototype.some.call(inputs, function (o) {
                        return o.checked; });
                    if (!any) { skip.checked = true; }
                }
                P.setup.markChoices('setup-level-' + lit + '-grid');
                GUI.store('setup-steps-' + mode.name, P.setup.steps());
                P.setup.loadDemos(false);
                P.setup.changed();
            };
        });
        P.setup.markChoices('setup-level-' + lit + '-grid');
    });
    P.setup.loadDemos(false);
    P.setup.changed();
};

P.setup.steps = function () {
    // level name -> chosen step names (empty = skipped)
    var mode = P.setup.mode();
    var out = {};
    if (!mode) { return out; }
    mode.levels.forEach(function (level, lit) {
        out[level.name] = [];
        document.querySelectorAll('input[name="setup-level-' + lit +
                                  '"]:checked').forEach(function (input) {
            if (input.value) { out[level.name].push(input.value); }
        });
    });
    return out;
};

P.setup.nsteps = function () {
    var steps = P.setup.steps();
    return Object.keys(steps).reduce(function (n, key) {
        return n + steps[key].length; }, 0);
};

P.setup.loadDemos = function (force) {
    var mode = P.setup.mode();
    var holder = P.$('setup-demos');
    var steps = P.setup.steps();
    if (!mode || P.setup.nsteps() === 0) {
        // forget any demo request still in flight
        P.setup.demoCacheKey = null;
        holder.style.opacity = 1;
        P.setup.demos = [];
        P.setup.setDemo('');
        P.$('setup-demo-note').textContent = '(choose reduction steps first)';
        return;
    }
    if (force) { P.setup.demoCacheKey = null; }
    var key = mode.name + JSON.stringify(steps);
    if (key === P.setup.demoCacheKey) { return; }
    P.setup.demoCacheKey = key;
    P.$('setup-demo-note').textContent = 'loading demos (preloading at ' +
        'start up - a few seconds)...';
    holder.style.opacity = 0.5;
    GUI.get('api/pogos/demos', {instmode: mode.name,
                                steps: JSON.stringify(steps)})
        .then(function (data) {
            if (key !== P.setup.demoCacheKey) { return; }
            holder.style.opacity = 1;
            P.setup.demos = data.demos;
            P.$('setup-demo-note').textContent = '(' + data.demos.length +
                ' available)';
            var requested = data.demos.some(function (d) {
                return d.key === P.setup.requestedDemoKey; });
            var keep = data.demos.some(function (d) {
                return d.key === P.setup.demoKey; });
            var selected = requested ? P.setup.requestedDemoKey :
                (keep ? P.setup.demoKey :
                (data.demos.length ? data.demos[0].key : ''));
            P.setup.requestedDemoKey = null;
            P.setup.setDemo(selected);
        }).catch(function (err) {
            holder.style.opacity = 1;
            P.setup.demoCacheKey = null;
            P.$('setup-demo-note').textContent = '';
            GUI.fail(err);
        });
};

P.setup.setDemo = function (key) {
    // choose a demo: its project name fills section 1 unless the user
    //   typed their own name
    P.setup.demoKey = key;
    var demo = P.setup.demos.filter(function (d) { return d.key === key; })[0];
    var input = P.$('setup-project');
    var current = input.value.trim();
    var auto = current === '' || current === P.setup.autoProject;
    if (auto) {
        input.value = demo && demo.project ? demo.project : '';
        P.setup.autoProject = input.value || null;
        P.$('setup-project').classList.remove('bad');
        if (input.value) { P.setup.checkName(); }
    }
    P.setup.renderDemos();
    P.setup.changed();
};

P.setup.renderDemos = function () {
    // concise selection cards; the full catalog lives in Docs
    var holder = P.$('setup-demos');
    var filter = P.$('setup-demo-filter').value.toLowerCase();
    var pick = function (sel) {
        return '<span class="demo-pick">' + (sel ? '&#10004; Selected' :
                                             'Use this demo') + '</span>';
    };
    var none = !P.setup.demoKey;
    var html = '<label class="demo-row demo-none' + (none ? ' selected' :
        '') + '"><input type="radio" name="setup-demo" value=""' +
        (none ? ' checked' : '') + '><div class="demo-head"><span ' +
        'class="demo-num">&ndash;</span><div class="demo-head-text"><div ' +
        'class="demo-title">No demo</div><div class="demo-desc">Start ' +
        'from default values (not recommended without help from the ' +
        'developers) - remaining parameters are asked in the console.' +
        '</div></div>' + pick(none) + '</div></label>';
    var shown = 0;
    P.setup.demos.forEach(function (demo) {
        var text = (demo.title + ' ' + demo.object + ' ' +
                    (demo.keywords || []).join(' ') + ' ' + demo.key + ' ' +
                    demo.description).toLowerCase();
        if (filter && text.indexOf(filter) < 0) { return; }
        shown++;
        var sel = demo.key === P.setup.demoKey;
        html += '<label class="demo-row' + (sel ? ' selected' : '') + '">' +
            '<input type="radio" name="setup-demo" value="' +
            GUI.esc(demo.key) + '"' + (sel ? ' checked' : '') + '>' +
            '<div class="demo-head"><span class="demo-num">' + demo.number +
            '</span><div class="demo-head-text"><div class="demo-title">' +
            GUI.esc(demo.object || demo.key) + ' <span class="pill run">' +
            GUI.esc(demo.instmode || P.setup.mode().label) + '</span>' +
            (demo.keywords || []).map(function (kw) {
                return ' <span class="pill">' + GUI.esc(kw) + '</span>';
            }).join('') + '</div><div class="demo-desc">' +
            GUI.esc(demo.description || demo.title || '') + '</div></div>' +
            pick(sel) + '</div></label>';
    });
    if (P.setup.demos.length && shown === 0) {
        html += '<p class="muted">No demos match the filter.</p>';
    }
    holder.innerHTML = html;
    holder.querySelectorAll('input').forEach(function (input) {
        input.onchange = function () { P.setup.setDemo(input.value); };
    });
};

P.setup.download = function () {
    var input = document.querySelector('input[name="setup-dl"]:checked');
    return input ? input.value : 'run';
};

P.setup.form = function () {
    var mode = P.setup.mode();
    return {data_path: P.$('setup-data-path').value.trim() || P.path,
            project_name: P.$('setup-project').value.trim(),
            yaml_name: P.$('setup-yaml').value.trim(),
            instmode: mode ? mode.name : '', steps: P.setup.steps(),
            demo: P.setup.demoKey, download: P.setup.download(),
            demolocal: P.$('setup-local').value.trim(),
            messlocal: P.$('setup-messy').checked,
            demosymlink: P.$('setup-symlink').checked};
};

P.setup.validate = function () {
    // ask the server to check the whole form (resolves the preview)
    return GUI.post('api/pogos/preview', {action: 'setup',
                                          form: P.setup.form()});
};

P.setup.changed = P.debounce(function () {
    // update the yaml name hint and the cli equivalent
    if (!P.path || !P.setup.choices) { return; }
    var demo = P.setup.demos.filter(function (d) {
        return d.key === P.setup.demoKey; })[0];
    var dataPath = P.$('setup-data-path').value.trim() || P.path;
    P.$('setup-yaml').placeholder = demo ? '(blank = ' + demo.id + '.yaml)' :
        'required without a demo';
    P.$('setup-yaml-help').innerHTML = 'Saved in <code>' +
        GUI.esc(dataPath + '/yamls/') + '</code>.';
    P.setup.validate().then(function (res) {
        GUI.setCli('cli-setup', res.display || '');
        P.$('setup-cli-note').textContent = res.errors.length ?
            '(incomplete - ' + res.errors.length + ' item(s) to fix)' : '';
    }).catch(function () { return null; });
}, 250);

P.setup.checkName = function () {
    var name = P.$('setup-project').value.trim();
    var help = P.$('setup-project-help');
    if (!name) { return; }
    GUI.post('api/pogos/project_name', {name: name}).then(function (res) {
        P.$('setup-project').classList.toggle('bad', !res.valid);
        if (!res.valid) {
            help.innerHTML = '<span style="color:var(--danger)">' +
                GUI.esc(res.error) + '</span>';
        } else if (res.exists) {
            help.innerHTML = '<span style="color:var(--warn)">This project ' +
                'already exists - its directories will be reused.</span>';
        } else {
            help.innerHTML = 'Outputs go to <code>{data path}/projects/' +
                GUI.esc(name) + '/&lt;module&gt;/</code>' +
                (P.setup.autoProject === name ? ' (from the demo)' : '') +
                '.';
        }
    }).catch(function () { return null; });
};

P.setup.browseLocal = function () {
    GUI.pickFile({title: 'Local mirror of the POGOS data server', any: true,
                  dirs: true}).then(function (path) {
        if (path) { P.$('setup-local').value = path; P.setup.changed(); }
    });
};

P.setup.run = function () {
    // validate everything; problems are listed in a popup, otherwise
    //   pogos_setup runs (and saves the yaml)
    var form = P.setup.form();
    P.$('btn-setup').disabled = true;
    P.setup.validate().then(function (res) {
        P.$('btn-setup').disabled = false;
        if (res.errors.length) {
            GUI.dialog({id: 'setup-invalid', narrow: true,
                        title: 'Setup is not complete',
                        body: '<p>Please fix the following before saving:' +
                              '</p><ul class="setup-errors">' +
                              res.errors.map(function (err) {
                                  return '<li>' + GUI.esc(err) + '</li>';
                              }).join('') + '</ul>',
                        buttons: [{label: 'OK', cls: 'primary'}]});
            return;
        }
        var demo = P.setup.demos.filter(function (d) {
            return d.key === form.demo; })[0];
        // the yaml pogos_setup will write (for the follow up links)
        var name = form.yaml_name ? (/\.yaml$/.test(form.yaml_name) ?
            form.yaml_name : form.yaml_name + '.yaml') :
            (demo ? demo.id + '.yaml' : '');
        P.setup.expected = name ? form.data_path.replace(/\/$/, '') +
            '/yamls/' + name : null;
        P.$('setup-after').style.display = 'none';
        GUI.startJob('api/pogos/setup', {form: form}, GUI.consoles.setup);
    }).catch(function (err) {
        P.$('btn-setup').disabled = false;
        GUI.fail(err);
    });
};

P.setup.done = function (job) {
    // pogos_setup finished: offer the next steps
    P.loadYamls();
    var box = P.$('setup-after');
    if (job.returncode !== 0 || !P.setup.expected) { return; }
    var path = P.setup.expected;
    box.style.display = '';
    box.innerHTML = 'Setup finished: <code>' + GUI.esc(path) + '</code> ' +
        '<button class="small" id="setup-open-edit">Review in Edit</button> ' +
        '<button class="small primary" id="setup-open-run">Go to Run' +
        '</button>';
    P.$('setup-open-edit').onclick = function () { P.edit.open(path); };
    P.$('setup-open-run').onclick = function () {
        P.selectYaml('run-select', path);
        P.run.selected();
        GUI.setTab('run');
    };
};

/* ==========================================================================
   Edit
   ========================================================================== */
P.edit = {path: null, original: '', text: '', mtime: null, outline: null,
          edits: {}, view: 'form', openSecs: {}, added: {}, mode: null,
          target: null, guidedKeys: {}, validation: {}, validationSeq: {}};
P.copyRequirements = [];

P.edit.init = function () {
    // opening the tab loads the remembered / selected yaml
    GUI.onTab('edit', function () {
        var path = P.$('edit-select').value;
        if (!P.edit.path && path) { P.edit.load(path); }
    });
    P.$('edit-filter').oninput = P.debounce(function () {
        P.edit.renderForm(); }, 200);
    // the sticky section bar follows the scroll position
    window.addEventListener('scroll', P.debounce(function () {
        if (GUI.currentTab === 'edit') { P.edit.updateNav(); }
    }, 30), {passive: true});
    var raw = P.$('edit-raw');
    raw.addEventListener('input', function () {
        P.edit.text = raw.value;
        P.edit.updateGutter();
        P.edit.updateDirty();
    });
    raw.addEventListener('scroll', function () {
        P.$('edit-gutter').scrollTop = raw.scrollTop;
    });
    raw.addEventListener('keydown', function (ev) {
        if (ev.key === 'Tab') {
            ev.preventDefault();
            var start = raw.selectionStart;
            raw.setRangeText('  ', start, raw.selectionEnd, 'end');
            raw.dispatchEvent(new Event('input'));
        }
    });
    document.addEventListener('keydown', function (ev) {
        if ((ev.ctrlKey || ev.metaKey) && ev.key === 's' &&
            GUI.currentTab === 'edit' && P.edit.path) {
            ev.preventDefault();
            P.edit.save(false);
        }
    });
    window.addEventListener('beforeunload', function (ev) {
        if (P.edit.dirty()) { ev.preventDefault(); ev.returnValue = ''; }
    });
};

P.edit.dirty = function () {
    return !!P.edit.path && (Object.keys(P.edit.edits).length > 0 ||
                             P.edit.text !== P.edit.original);
};

P.edit.confirmDiscard = function () {
    if (!P.edit.dirty()) { return Promise.resolve(true); }
    return GUI.confirm('Unsaved changes', 'Discard the unsaved changes to ' +
                       '<code>' + GUI.esc(P.edit.path) + '</code>?',
                       'Discard');
};

P.edit.loadSelected = function () {
    var path = P.$('edit-select').value;
    if (!path || path === P.edit.path) { return; }
    P.edit.confirmDiscard().then(function (ok) {
        if (ok) { P.edit.load(path); }
        else { P.$('edit-select').value = P.edit.path || ''; }
    });
};

P.edit.browse = function () {
    P.edit.confirmDiscard().then(function (ok) {
        if (!ok) { return; }
        P.browseYaml('edit-select').then(function (path) {
            if (path) { P.edit.load(path); }
        });
    });
};

P.edit.open = function (path) {
    // open a yaml in the editor from another tab
    P.selectYaml('edit-select', path);
    GUI.setTab('edit');
    P.edit.confirmDiscard().then(function (ok) { if (ok) {
        P.edit.load(path); } });
};

P.edit.reload = function () {
    if (!P.edit.path) { return; }
    P.edit.confirmDiscard().then(function (ok) {
        if (ok) { P.edit.load(P.edit.path); }
    });
};

P.edit.load = function (path) {
    return GUI.get('api/pogos/yaml', {path: path}).then(function (data) {
        P.edit.path = data.path;
        P.edit.original = data.text;
        P.edit.text = data.text;
        P.edit.mtime = data.mtime;
        P.edit.edits = {};
        P.edit.added = {};
        GUI.store('yaml-edit-select', data.path);
        P.$('edit-summary').innerHTML = P.pills(data.summary) +
            (data.truncated ? ' <span class="pill bad">file too large - ' +
             'truncated</span>' : '');
        P.edit.mode = null;
        P.edit.target = null;
        P.edit.openSecs = {};
        P.edit.guidedKeys = {};
        P.edit.validation = {};
        P.edit.validationSeq = {};
        P.$('edit-card').style.display = 'none';
        P.$('edit-workflow').style.display = '';
        P.edit.resetWorkflow();
        P.$('edit-raw').value = data.text;
        P.edit.updateGutter();
        GUI.post('api/pogos/preview', {action: 'edit',
                                       form: {yaml: data.path}})
            .then(function (res) { GUI.setCli('cli-edit', res.display ||
                                              res.error); });
        return P.edit.refreshOutline();
    }).catch(GUI.fail);
};

P.edit.valueFor = function (key) {
    var nodes = ((P.edit.outline || {}).nodes || []);
    for (var it = 0; it < nodes.length; it++) {
        if (nodes[it].path.join('.') !== key) { continue; }
        var value = P.edit.nodeValue(nodes[it]);
        return String(value).replace(/^['"]|['"]$/g, '');
    }
    return '';
};

P.edit.resetWorkflow = function () {
    document.querySelectorAll('input[name="edit-mode"]').forEach(function (box) {
        box.checked = false;
    });
    P.$('edit-copy-options').style.display = 'none';
    P.$('edit-new-options').style.display = 'none';
    P.$('edit-mode-note').textContent = 'Choose one option to continue.';
    P.$('edit-start').disabled = true;
    P.$('edit-copy-name').value = P.edit.path ? P.edit.path.replace(
        /(\.ya?ml)$/, '_copy$1') : '';
};

P.edit.activeRequirements = function () {
    return P.copyRequirements.filter(function (entry) {
        return String(P.edit.valueFor(entry.run_key)).toLowerCase() === 'true';
    });
};

P.edit.renderNewFields = function () {
    var project = P.edit.valueFor('GLOBAL.PROJECT_NAME');
    P.$('edit-project-name').value = project ? project + '-new' : '';
    var description = '';
    ((P.edit.outline || {}).nodes || []).some(function (node) {
        if (!/\.(GENERAL|INPUTS)\.DESCRIPTION$/.test(node.path.join('.'))) {
            return false;
        }
        description = String(P.edit.nodeValue(node)).replace(/^['"]|['"]$/g, '');
        return !!description;
    });
    P.$('edit-description').value = description;
    var holder = P.$('edit-required-params');
    holder.innerHTML = P.edit.activeRequirements().map(function (entry) {
        var info = P.params[entry.key] || {};
        var value = GUI.esc(P.edit.valueFor(entry.key));
        return '<div class="edit-required-param"><label class="field-label" ' +
            'for="edit-required-' + GUI.esc(entry.key.replace(/\W/g, '-')) +
            '">' + GUI.esc(entry.key) + '<span class="muted small">' +
            GUI.esc(entry.step + ' required parameter') + '</span></label>' +
            '<input type="text" data-copy-required="' + GUI.esc(entry.key) +
            '" id="edit-required-' + GUI.esc(entry.key.replace(/\W/g, '-')) +
            '" value="' + value + '" placeholder="' + GUI.esc(
                info.default === null ? 'required' : String(info.default || '')) +
            '"></div>';
    }).join('');
};

P.edit.selectMode = function (mode) {
    P.$('edit-copy-options').style.display = mode === 'copy' ? '' : 'none';
    P.$('edit-new-options').style.display = mode === 'new' ? '' : 'none';
    P.$('edit-start').disabled = false;
    var notes = {original: 'Changes will update the loaded yaml and keep a backup.',
                 copy: 'Changes will be saved to the new yaml name below.',
                 new: 'The source yaml stays untouched; pogos_edit creates the project.'};
    P.$('edit-mode-note').textContent = notes[mode];
    if (mode === 'new') { P.edit.renderNewFields(); }
};

P.edit.selectedMode = function () {
    var selected = document.querySelector('input[name="edit-mode"]:checked');
    return selected ? selected.value : null;
};

P.edit.copyTarget = function () {
    var target = P.$('edit-copy-name').value.trim();
    if (target && target[0] !== '/') {
        var slash = P.edit.path.lastIndexOf('/');
        target = P.edit.path.slice(0, slash + 1) + target;
    }
    return target;
};

P.edit.startWorkflow = function () {
    var mode = P.edit.selectedMode();
    if (!mode) { return; }
    if (mode === 'copy' && !/\.ya?ml$/i.test(P.edit.copyTarget())) {
        GUI.toast('The copy name must end in .yaml or .yml', 'bad');
        return;
    }
    var summary = P.summaryOf(P.edit.path) || {};
    var body = '<p><b>' + GUI.esc(GUI.basename(P.edit.path)) + '</b></p>' +
        '<dl class="summary-list"><dt>Instrument</dt><dd>' +
        GUI.esc(summary.instmode || P.edit.valueFor('GLOBAL.INSTRUMENTMODE')) +
        '</dd><dt>Project</dt><dd>' + GUI.esc(
            P.edit.valueFor('GLOBAL.PROJECT_NAME')) + '</dd><dt>Data path</dt>' +
        '<dd>' + GUI.esc(P.edit.valueFor('GLOBAL.DATA_PATH')) + '</dd></dl>';
    GUI.confirm('Verify source yaml', body + '<p>Continue with <b>' +
                GUI.esc(mode === 'new' ? 'new observation' : mode === 'copy' ?
                         'save a copy' : 'edit original') + '</b>?</p>',
                'Continue').then(function (ok) {
        if (!ok) { return; }
        P.edit.activateWorkflow(mode);
    });
};

P.edit.activateWorkflow = function (mode) {
    P.edit.mode = mode;
    P.edit.target = mode === 'copy' ? P.edit.copyTarget() : P.edit.path;
    P.edit.openSecs = {};
    P.edit.guidedKeys = {};
    if (mode === 'new') {
        P.edit.guidedKeys['GLOBAL.PROJECT_NAME'] = true;
        P.edit.activeRequirements().forEach(function (entry) {
            P.edit.guidedKeys[entry.key] = true;
        });
    }
    P.$('edit-workflow').style.display = 'none';
    P.$('edit-card').style.display = '';
    P.$('edit-save-title').textContent = mode === 'new' ?
        'Create the new observation' : (mode === 'copy' ? 'Save the copy' :
                                         'Save the original');
    P.$('edit-save-note').textContent = mode === 'new' ?
        'Required values above are passed to pogos_edit without prompts.' :
        'Review the diff, then save to ' + P.edit.target;
    P.$('edit-save').style.display = mode === 'new' ? 'none' : '';
    P.$('edit-create').classList.toggle('primary', mode === 'new');
    P.$('edit-create').textContent = mode === 'new' ?
        'Create new project' : 'Create new project from this yaml';
    P.edit.renderForm();
    P.$('edit-card').scrollIntoView({behavior: 'smooth', block: 'start'});
};

P.edit.refreshOutline = function () {
    // parse the current text into the parameter form
    return GUI.post('api/yaml/outline', {text: P.edit.text})
        .then(function (outline) {
            P.edit.outline = outline;
            var err = P.$('edit-error');
            err.style.display = outline.error ? '' : 'none';
            err.textContent = outline.error ? 'YAML error: ' + outline.error :
                '';
            P.edit.renderForm();
            P.edit.updateDirty();
        });
};

P.edit.currentText = function () {
    // the text with the pending form edits applied (promise)
    var edits = Object.keys(P.edit.edits).map(function (line) {
        return P.edit.edits[line];
    });
    var applied;
    if (P.edit.view === 'raw' || edits.length === 0) {
        applied = Promise.resolve(P.edit.view === 'raw' ?
                                  P.$('edit-raw').value : P.edit.text);
    } else {
        applied = GUI.post('api/yaml/apply', {text: P.edit.text, edits: edits})
            .then(function (res) {
                if (res.errors.length) {
                    GUI.toast(res.errors.join('\n'), 'bad');
                }
                return res.text;
            });
    }
    return applied.then(function (text) {
        return GUI.post('api/pogos/yaml_order', {text: text});
    }).then(function (res) { return res.text; });
};

P.edit.setView = function (view) {
    if (view === P.edit.view) { return; }
    var done;
    if (view === 'raw') {
        // apply the form edits to the text first
        done = P.edit.currentText().then(function (text) {
            P.edit.text = text;
            P.edit.edits = {};
            P.$('edit-raw').value = text;
            P.edit.updateGutter();
        });
    } else {
        P.edit.text = P.$('edit-raw').value;
        done = P.edit.refreshOutline();
    }
    done.then(function () {
        P.edit.view = view;
        P.$('edit-view-form').classList.toggle('active', view === 'form');
        P.$('edit-view-raw').classList.toggle('active', view === 'raw');
        P.$('edit-form').style.display = view === 'form' ? '' : 'none';
        P.$('edit-raw-wrap').style.display = view === 'raw' ? '' : 'none';
        P.$('edit-filter').style.display = view === 'form' ? '' : 'none';
        P.edit.updateDirty();
    });
};

P.edit.updateGutter = function () {
    var count = P.$('edit-raw').value.split('\n').length;
    var nums = [];
    for (var it = 1; it <= count; it++) { nums.push(it); }
    P.$('edit-gutter').textContent = nums.join('\n');
};

P.edit.updateDirty = function () {
    var pill = P.$('edit-dirty');
    var nedits = Object.keys(P.edit.edits).length;
    var dirty = P.edit.dirty();
    pill.className = 'pill' + (dirty ? ' warn' : ' ok');
    pill.textContent = dirty ? (nedits ? nedits + ' unsaved change(s)' :
                                'unsaved changes') : 'saved';
};

P.edit.nodeValue = function (node) {
    // the (possibly edited) value of a node for the form
    var edit = P.edit.edits[node.line];
    if (edit && Object.prototype.hasOwnProperty.call(edit, 'items')) {
        return edit.items ? edit.items.join('\n') : '';
    }
    if (edit) { return edit.value; }
    return node.kind === 'list' ? node.items.join('\n') : node.value;
};

P.edit.listItems = function (node) {
    var edit = P.edit.edits[node.line];
    if (edit && Object.prototype.hasOwnProperty.call(edit, 'items')) {
        return edit.items ? edit.items.slice() : [];
    }
    if (node.kind === 'list') { return node.items.slice(); }
    if (node.flow_items !== null && node.flow_items !== undefined) {
        return node.flow_items.slice();
    }
    return [];
};

P.edit.collectionChildren = function (node) {
    var key = node.path.join('.');
    return P.edit.outline.nodes.filter(function (child) {
        return child.line > node.line && child.path.length > node.path.length &&
            child.path.slice(0, node.path.length).join('.') === key;
    });
};

P.edit.dictItems = function (node) {
    var edit = P.edit.edits[node.line];
    if (edit && Object.prototype.hasOwnProperty.call(edit, 'mapping')) {
        return edit.mapping ? edit.mapping.slice() : [];
    }
    return P.edit.collectionChildren(node).filter(function (child) {
        return child.path.length === node.path.length + 1;
    }).map(function (child) {
        var value = child.value;
        if (child.kind === 'list') { value = '[' + child.items.join(', ') + ']'; }
        if (child.kind === 'map') { value = '{}'; }
        return {key: child.key, value: value};
    });
};

P.edit.listEntryHtml = function (value) {
    return '<div class="yf-list-entry"><input type="text" value="' +
        GUI.esc(value) + '" data-collection-value spellcheck="false" ' +
        'placeholder="YAML value"><button type="button" class="yf-entry-remove" ' +
        'data-collection-remove title="Remove value">&#10005;</button></div>';
};

P.edit.dictEntryHtml = function (entry) {
    return '<div class="yf-dict-entry"><input type="text" value="' +
        GUI.esc(entry.key || '') + '" data-collection-key spellcheck="false" ' +
        'placeholder="Key"><input type="text" value="' +
        GUI.esc(entry.value || '') + '" data-collection-value ' +
        'spellcheck="false" placeholder="YAML value"><button type="button" ' +
        'class="yf-entry-remove" data-collection-remove ' +
        'title="Remove key/value pair">&#10005;</button></div>';
};

P.edit.listHtml = function (node) {
    var items = P.edit.listItems(node);
    var rows = (items.length ? items : ['']).map(P.edit.listEntryHtml).join('');
    return '<div class="yf-collection yf-list" data-collection-line="' +
        node.line + '" data-collection-kind="list"><div class="yf-entries">' +
        rows + '</div><button type="button" class="small yf-entry-add" ' +
        'data-collection-add="list">+ Add value</button><div ' +
        'class="yf-validation" role="alert"></div></div>';
};

P.edit.dictHtml = function (node) {
    var items = P.edit.dictItems(node);
    var rows = (items.length ? items : [{key: '', value: ''}])
        .map(P.edit.dictEntryHtml).join('');
    return '<div class="yf-collection yf-dict" data-collection-line="' +
        node.line + '" data-collection-kind="dict"><div class="yf-entries">' +
        rows + '</div><button type="button" class="small yf-entry-add" ' +
        'data-collection-add="dict">+ Add key/value pair</button><div ' +
        'class="yf-validation" role="alert"></div></div>';
};

P.edit.inputHtml = function (node, choices) {
    // the editor widget of one node (choices = allowed values or null)
    var key = node.path.join('.');
    var info = P.params[key] || {};
    var value = P.edit.nodeValue(node);
    var attrs = ' data-line="' + node.line + '"';
    if (info.dtype === 'list' || node.kind === 'list') {
        return P.edit.listHtml(node);
    }
    if (info.dtype === 'dict') {
        return P.edit.dictHtml(node);
    }
    if (node.kind !== 'scalar') {
        return '<div class="yf-readonly">(' + GUI.esc(node.kind) + ' - edit ' +
            'in Raw YAML)</div>';
    }
    if (node.vtype === 'bool' || /^(true|false)$/i.test(value)) {
        var lower = String(value).toLowerCase();
        return '<select' + attrs + '><option' + (lower === 'true' ?
            ' selected' : '') + '>true</option><option' + (lower === 'false' ?
            ' selected' : '') + '>false</option></select>';
    }
    var info = P.params[node.path.join('.')];
    var opts = choices || (info && info.options && info.options.length ?
                           info.options : null);
    if (opts) {
        opts = opts.slice();
        var clean = String(value).replace(/^['"]|['"]$/g, '');
        if (opts.indexOf(clean) < 0) { opts.unshift(clean); }
        return '<select' + attrs + '>' + opts.map(function (opt) {
            return '<option' + (opt === clean ? ' selected' : '') + '>' +
                GUI.esc(opt) + '</option>';
        }).join('') + '</select>';
    }
    return '<input type="text"' + attrs + ' value="' + GUI.esc(value) +
        '" spellcheck="false" placeholder="(empty)">';
};

// the help text shown under a parameter is cut after this many characters
//   (the full text is on the Docs tab)
P.HELP_MAX = 240;
// the sources a file constant can use
P.FILE_SOURCES = ['local', 'pogos', 'mast'];

P.helpHtml = function (key, text) {
    // a (shortened) description with a link to the full one in Docs
    if (!text) { return ''; }
    var more = text.length > P.HELP_MAX;
    var shown = more ? text.slice(0, P.HELP_MAX).replace(/\s+\S*$/, '') +
        '...' : text;
    return '<div class="yf-help">' + GUI.esc(shown) + (more ?
        ' <a class="doc-link" data-doc="' + GUI.esc(key) + '">more in ' +
        'Docs</a>' : '') + '</div>';
};

P.edit.rowHtml = function (node, label, choices, noHelp, helpText) {
    // one parameter row: key (click for Docs), widget, help and type line
    //   (noHelp: the help is already shown, e.g. by its file card;
    //    helpText: help to show instead of the constant description)
    var key = node.path.join('.');
    var info = P.params[key];
    var help = helpText || (noHelp ? '' : (info ? P.paramDescription(info) :
                                           node.comment));
    var changed = P.edit.isChanged(node);
    return '<div class="yf-row' + (changed ? ' changed' : '') +
        (P.edit.guidedKeys[key] ? ' guided' : '') +
        '" data-row="' + node.line + '"><div class="yf-key" data-param="' +
        GUI.esc(key) + '" data-doc="' + GUI.esc(key) + '">' +
        GUI.esc(label || node.key) + (info && info.file ? '' :
        P.edit.removeHtml(key)) + '<span class="yf-path">' +
        GUI.esc(node.path.slice(0, -1).join('.')) + ' &middot; line ' +
        (node.line + 1) + '</span></div><div class="yf-value">' +
        P.edit.inputHtml(node, choices) + P.helpHtml(key, help) +
        (info ? '<div class="yf-meta">' + GUI.esc(P.paramMeta(info)) +
         '</div>' : '') + '<div class="yf-validation" role="alert"></div>' +
        '</div></div>';
};

// what each file source means (labels of the source switch)
P.FILE_SOURCE_LABELS = {local: 'files already on disk',
                        pogos: 'POGOS data server',
                        mast: 'MAST archive'};
// file sub keys that must have a value for a source
P.FILE_REQUIRED_KEYS = {local: ['filelist'], pogos: ['filelist', 'url'],
                        mast: ['pid', 'obsnumber', 'product']};
// file sub keys that are optional (not flagged when absent)
P.FILE_OPTIONAL_KEYS = ['match', 'min_size_mb'];
// help for the sub keys of a file constant
P.FILE_KEY_HELP = {
    filelist: 'The file name(s). For source: mast leave empty to use every ' +
        'matching MAST file (filled in after downloading).',
    always_download: 'True: download again on every run. False: only ' +
        'download when a listed file is missing.',
    url: 'A POGOS data server directory or ordered list of mirror URLs.',
    instrument_mode: 'Stable cache mode, e.g. jwst.niriss.soss.',
    pid: 'JWST program ID e.g. 1366.',
    obsnumber: 'Observation number within the program e.g. 1.',
    product: 'The kind of file e.g. uncal, rateints, x1dints (for source: ' +
        'mast also the MAST file suffix used to find the files).',
    match: 'Optional: list of strings every filename must contain e.g. ' +
        '[nrs1].',
    min_size_mb: 'Optional: skip files smaller than this many MB.'
};

P.edit.fileSpec = function (key) {
    // the spec of a file constant (a fallback if it was not probed)
    var info = P.params[key];
    return (info && info.filespec) || {
        sources: P.FILE_SOURCES,
        base_keys: ['filelist', 'source', 'always_download', 'product'],
        source_keys: {local: [], pogos: ['url', 'instrument_mode'],
                      mast: ['pid', 'obsnumber', 'match', 'min_size_mb']},
        defaults: {always_download: 'False', match: '[]',
                   min_size_mb: '1.0'},
        multi: true, product: null, product_options: null, extras: {}};
};

P.edit.fileKeys = function (spec, source) {
    // the keys written for one source (in yaml order)
    var keys = ['filelist', 'source'];
    keys = keys.concat(spec.source_keys[source] || []);
    if (source !== 'local' || spec.product) { keys.push('product'); }
    if (source !== 'local') { keys.push('always_download'); }
    // mast filters after the main keys
    var tail = ['match', 'min_size_mb'];
    keys = keys.filter(function (k) { return tail.indexOf(k) < 0; })
        .concat(keys.filter(function (k) { return tail.indexOf(k) >= 0; }));
    return keys.concat(Object.keys(spec.extras || {}));
};

P.edit.fileChildren = function (node) {
    // the child key nodes of a file constant
    var size = node.path.length;
    var key = node.path.join('.');
    return P.edit.outline.nodes.filter(function (n) {
        return n.line > node.line && n.path.length > size &&
            n.path.slice(0, size).join('.') === key;
    });
};

P.edit.fileSource = function (children) {
    var source = 'local';
    children.forEach(function (child) {
        if (child.key === 'source') {
            source = String(P.edit.nodeValue(child)).replace(/['"]/g, '')
                .trim() || 'local';
        }
    });
    return source;
};

P.edit.fileHtml = function (node, children) {
    // a file constant (FileObjectConst) as one card: a source switch and
    //   the sub fields of that source
    var key = node.path.join('.');
    var info = P.params[key];
    var spec = P.edit.fileSpec(key);
    var source = P.edit.fileSource(children);
    var nfiles = 0;
    children.concat([node]).forEach(function (n) {
        if (n.kind === 'list') { nfiles = n.items.length; }
    });
    var changed = children.concat([node]).some(function (n) {
        return !!P.edit.edits[n.line]; });
    var wanted = P.edit.fileKeys(spec, source);
    var present = children.map(function (c) { return c.key; });
    var absent = children.length ? wanted.filter(function (k) {
        return present.indexOf(k) < 0; }) : [];
    // match / min_size_mb (mast) are optional - only offered
    var missing = absent.filter(function (k) {
        return P.FILE_OPTIONAL_KEYS.indexOf(k) < 0; });
    var optional = absent.filter(function (k) {
        return P.FILE_OPTIONAL_KEYS.indexOf(k) >= 0; });
    var switcher = '<span class="yf-src-switch" title="Where the files ' +
        'come from - switching rewrites the sub fields">' +
        spec.sources.map(function (src) {
            return '<button type="button" class="' + (src === source ?
                'active' : '') + '" data-file-line="' + node.line +
                '" data-file-src="' + GUI.esc(src) + '" title="' +
                GUI.esc(P.FILE_SOURCE_LABELS[src] || src) + '">' +
                GUI.esc(src) + '</button>';
        }).join('') + '</span>';
    var html = '<div class="yf-file' + (changed ? ' changed' : '') + '">' +
        '<div class="yf-file-head"><span class="yf-file-icon">&#128196;' +
        '</span><span class="yf-file-name" data-param="' + GUI.esc(key) +
        '" data-doc="' + GUI.esc(key) + '">' + GUI.esc(node.key) + '</span>' +
        P.edit.removeHtml(key) + '<span class="pill">file</span>' +
        (nfiles ? '<span class="pill">' +
        nfiles + ' file(s)</span>' : '') + '<span class="yf-src-label">' +
        'Source</span>' + switcher + '<span class="muted small">' +
        GUI.esc(P.FILE_SOURCE_LABELS[source] || '') + '</span><span ' +
        'class="yf-path">' + GUI.esc(node.path.slice(0, -1).join('.')) +
        ' &middot; line ' + (node.line + 1) + '</span></div>' +
        P.helpHtml(key, P.paramDescription(info)) +
        (missing.length ? '<div class="notice warn small yf-file-note">' +
         'Not set for source ' + GUI.esc(source) + ': <code>' +
         missing.map(GUI.esc).join('</code>, <code>') + '</code> <button ' +
         'type="button" class="small" data-file-line="' + node.line +
         '" data-file-src="' + GUI.esc(source) + '">Add them</button>' +
         '</div>' : '') + (optional.length && !missing.length ? '<div ' +
         'class="muted small yf-file-note">Optional keys for source ' +
         GUI.esc(source) + ': <code>' + optional.map(GUI.esc)
         .join('</code>, <code>') + '</code> <button type="button" ' +
         'class="small" data-file-line="' + node.line + '" data-file-src="' +
         GUI.esc(source) + '">Add</button></div>' : '') +
        '<div class="yf-file-body">';
    if (children.length === 0) {
        // short form: a file name / list of local files (or empty)
        html += P.edit.rowHtml(node, 'filelist', null, true,
                               P.FILE_KEY_HELP.filelist);
    } else {
        children.forEach(function (child) {
            if (child.key === 'source') { return; }
            var choices = null;
            var help = P.FILE_KEY_HELP[child.key];
            var extra = (spec.extras || {})[child.key];
            if (child.key === 'product' && spec.product_options) {
                choices = spec.product_options;
            } else if (extra) {
                choices = extra.options || null;
                help = extra.description || help;
            }
            if ((P.FILE_REQUIRED_KEYS[source] || []).indexOf(child.key) >= 0
                && /^(|~|null|''|"")$/i.test(String(P.edit.nodeValue(child))
                                             .trim())) {
                help = 'REQUIRED for source ' + source + ' - ' + (help || '');
            }
            if (wanted.indexOf(child.key) < 0) {
                help = '(not used by source ' + source + ' - removed when ' +
                    'you switch source) ' + (help || '');
            }
            html += P.edit.rowHtml(child, child.key, choices, false,
                                   help || ' ');
        });
    }
    return html + '</div></div>';
};

P.edit.switchSource = function (line, source) {
    // rewrite a file constant for a source: keep the values that still
    //   apply, add the keys the source needs (with defaults) and drop the
    //   others - pending form edits are applied at the same time
    var node = P.edit.outline.nodes.filter(function (n) {
        return n.line === line; })[0];
    if (!node) { return; }
    var key = node.path.join('.');
    var spec = P.edit.fileSpec(key);
    var children = P.edit.fileChildren(node);
    var current = {};
    var raw = function (n) {
        var edit = P.edit.edits[n.line];
        if (n.kind === 'list' || (edit && edit.items)) {
            return {items: edit && edit.items ? edit.items : n.items};
        }
        return {value: edit ? edit.value : n.value};
    };
    if (children.length === 0) {
        current.filelist = raw(node);
    } else {
        children.forEach(function (c) {
            if (c.path.length === node.path.length + 1) {
                current[c.key] = raw(c);
            }
        });
    }
    var defaults = spec.defaults || {};
    var mapping = P.edit.fileKeys(spec, source).map(function (sub) {
        if (sub === 'source') { return {key: sub, value: source}; }
        if (current[sub]) {
            return Object.assign({key: sub}, current[sub]);
        }
        var value = defaults[sub] || '';
        if (sub === 'product' && spec.product) { value = spec.product; }
        var extra = (spec.extras || {})[sub];
        if (extra && extra.default !== null && extra.default !== undefined) {
            value = String(extra.default);
        }
        return {key: sub, value: value};
    });
    // an empty local file is written in the short form ("KEY:") - POGOS
    //   refuses a long form local entry without a filelist
    var blank = function (entry) {
        return entry.items ? entry.items.length === 0 :
            /^(|~|null|''|""|\[\])$/i.test(String(entry.value).trim());
    };
    if (source === 'local' && blank(mapping[0]) &&
        mapping.every(function (entry) {
            return ['filelist', 'source'].indexOf(entry.key) >= 0 ||
                blank(entry) || (entry.key === 'product' &&
                                 entry.value === spec.product);
        })) {
        mapping = [];
    }
    // the other pending edits (not inside this constant)
    var inside = [node.line].concat(children.map(function (c) {
        return c.line; }));
    var edits = Object.keys(P.edit.edits).filter(function (l) {
        return inside.indexOf(Number(l)) < 0;
    }).map(function (l) { return P.edit.edits[l]; });
    edits.push({line: node.line, key: node.key, mapping: mapping});
    GUI.post('api/yaml/apply', {text: P.edit.text, edits: edits})
        .then(function (res) {
            if (res.errors.length) {
                GUI.toast(res.errors.join('\n'), 'bad');
                return;
            }
            P.edit.text = res.text;
            P.edit.edits = {};
            P.$('edit-raw').value = res.text;
            P.edit.updateGutter();
            return P.edit.refreshOutline().then(function () {
                GUI.toast(node.key + ': source ' + source, 'ok');
            });
        }).catch(GUI.fail);
};

P.edit.collectionPayload = function (root) {
    var kind = root.getAttribute('data-collection-kind');
    var line = Number(root.getAttribute('data-collection-line'));
    var node = P.edit.outline.nodes.filter(function (entry) {
        return entry.line === line; })[0];
    var info = node ? P.params[node.path.join('.')] : null;
    var nullable = !info || !info.required;
    if (kind === 'list') {
        var values = Array.from(root.querySelectorAll(
            '[data-collection-value]')).map(function (input) {
                return input.value.trim();
            }).filter(function (value) { return value !== ''; });
        if (!values.length && nullable) { return null; }
        return values;
    }
    var pairs = Array.from(root.querySelectorAll('.yf-dict-entry')).map(
        function (row) {
            return {
                key: row.querySelector('[data-collection-key]').value.trim(),
                value: row.querySelector(
                    '[data-collection-value]').value.trim()
            };
        }).filter(function (entry) { return entry.key || entry.value; });
    if (!pairs.length && nullable) { return null; }
    return pairs;
};

P.edit.clearValidation = function (line, control) {
    P.edit.validationSeq[line] = (P.edit.validationSeq[line] || 0) + 1;
    delete P.edit.validation[line];
    if (control) { control.classList.remove('invalid'); }
    var holder = control ? control.closest('.yf-value') : null;
    if (holder) {
        holder.querySelectorAll('.yf-validation').forEach(function (message) {
            message.textContent = '';
        });
    }
};

P.edit.collectionChanged = function (root) {
    var line = Number(root.getAttribute('data-collection-line'));
    var node = P.edit.outline.nodes.filter(function (entry) {
        return entry.line === line; })[0];
    if (!node) { return; }
    var kind = root.getAttribute('data-collection-kind');
    var payload = P.edit.collectionPayload(root);
    if (kind === 'list') {
        P.edit.edits[line] = {line: line, key: node.key, items: payload};
    } else {
        P.edit.collectionChildren(node).forEach(function (child) {
            delete P.edit.edits[child.line];
        });
        P.edit.edits[line] = {line: line, key: node.key, mapping: payload};
    }
    P.edit.clearValidation(line, root);
    var row = root.closest('.yf-row');
    if (row) { row.classList.add('changed'); }
    P.edit.updateDirty();
};

P.edit.showValidation = function (line, control, result) {
    var message = result.valid ? '' : (result.error || 'Invalid value.');
    if (message) { P.edit.validation[line] = message; }
    else { delete P.edit.validation[line]; }
    control.classList.toggle('invalid', !result.valid);
    control.setAttribute('aria-invalid', result.valid ? 'false' : 'true');
    var holder = control.closest('.yf-value');
    var output = holder ? holder.querySelector('.yf-validation') : null;
    if (output) { output.textContent = message; }
};

P.edit.validateControl = function (line, kind, value, control) {
    var node = P.edit.outline.nodes.filter(function (entry) {
        return entry.line === line; })[0];
    if (!node) { return Promise.resolve(); }
    var sequence = (P.edit.validationSeq[line] || 0) + 1;
    P.edit.validationSeq[line] = sequence;
    return GUI.post('api/pogos/validate_param', {
        key: node.path.join('.'), kind: kind, value: value
    }).then(function (result) {
        if (P.edit.validationSeq[line] !== sequence) { return result; }
        P.edit.showValidation(line, control, result);
        return result;
    }).catch(function (error) {
        if (P.edit.validationSeq[line] !== sequence) { return; }
        P.edit.showValidation(line, control,
                             {valid: false, error: error.message});
    });
};

P.edit.validateCollection = function (root) {
    var line = Number(root.getAttribute('data-collection-line'));
    var kind = root.getAttribute('data-collection-kind');
    return P.edit.validateControl(line, kind,
                                  P.edit.collectionPayload(root), root);
};

P.edit.validateScalar = function (input) {
    var line = Number(input.getAttribute('data-line'));
    return P.edit.validateControl(line, 'scalar', input.value, input);
};

P.edit.renderForm = function () {
    var outline = P.edit.outline;
    var holder = P.$('edit-form');
    if (!outline) { holder.innerHTML = ''; return; }
    var filter = P.$('edit-filter').value.toLowerCase();
    var changedOnly = P.$('edit-changed-only').checked;
    // group the nodes by their top level key
    var sections = [];
    var current = null;
    outline.nodes.forEach(function (node) {
        if (node.depth === 0) {
            current = {node: node, rows: []};
            sections.push(current);
            if (node.kind === 'map') { return; }
        }
        if (current) { current.rows.push(node); }
    });
    var ranks = {GLOBAL: 0, RUN: 1};
    var nextRank = 2;
    (P.docs.flavours || []).forEach(function (flavour) {
        if (flavour.name === 'GENERAL') { return; }
        (flavour.prefixes || []).forEach(function (prefix) {
            var namespace = prefix.split('.')[0];
            if (ranks[namespace] === undefined) {
                ranks[namespace] = nextRank++;
            }
        });
    });
    sections = sections.map(function (section, index) {
        return {section: section, index: index};
    }).sort(function (left, right) {
        var leftRank = ranks[left.section.node.key];
        var rightRank = ranks[right.section.node.key];
        if (leftRank === undefined) { leftRank = nextRank + left.index; }
        if (rightRank === undefined) { rightRank = nextRank + right.index; }
        return leftRank - rightRank;
    }).map(function (entry) { return entry.section; });
    var matches = function (node, key, help) {
        return !filter || (key + ' ' + P.edit.nodeValue(node) + ' ' +
                           (help || '')).toLowerCase().indexOf(filter) >= 0;
    };
    var html = '';
    var flat = !!filter || changedOnly;
    sections.forEach(function (sec) {
        var rows = '';
        var shown = 0;
        var nparams = 0;
        // the open sub-section boxes (keys) - closed when a row is not
        //   inside them any more (not used while filtering: flat list)
        var groups = [];
        var ngroups = 0;
        var closeGroups = function (key) {
            while (groups.length && key.indexOf(
                groups[groups.length - 1] + '.') !== 0) {
                rows += '</div></details>';
                groups.pop();
            }
        };
        for (var it = 0; it < sec.rows.length; it++) {
            var node = sec.rows[it];
            var key = node.path.join('.');
            if (!flat) { closeGroups(key); }
            var info = P.params[key];
            var help = info ? P.paramDescription(info) : node.comment;
            // Dictionary constants edit their direct child keys as pairs.
            if (info && info.dtype === 'dict') {
                var dictChildren = [];
                while (it + 1 < sec.rows.length &&
                       sec.rows[it + 1].path.length > node.path.length &&
                       sec.rows[it + 1].path.slice(0, node.path.length)
                           .join('.') === key) {
                    dictChildren.push(sec.rows[++it]);
                }
                var dictGroup = dictChildren.concat([node]);
                nparams++;
                if (changedOnly && !dictGroup.some(P.edit.isChanged)) {
                    continue;
                }
                if (filter && !dictGroup.some(function (child) {
                    return matches(child, child.path.join('.'), help);
                })) { continue; }
                shown++;
                rows += P.edit.rowHtml(node);
                continue;
            }
            // a file constant takes its sub keys with it
            if (info && info.file) {
                var children = [];
                while (it + 1 < sec.rows.length &&
                       sec.rows[it + 1].path.length > node.path.length &&
                       sec.rows[it + 1].path.slice(0, node.path.length)
                           .join('.') === key) {
                    children.push(sec.rows[++it]);
                }
                nparams++;
                var group = children.concat([node]);
                var changedFile = group.some(P.edit.isChanged);
                if (changedOnly && !changedFile) { continue; }
                if (filter && !group.some(function (n) {
                    return matches(n, key, help); })) { continue; }
                shown++;
                rows += P.edit.fileHtml(node, children);
                continue;
            }
            if (node.kind === 'map') {
                if (flat) { continue; }
                // a sub-section: a coloured box that can be closed
                var gopen = P.edit.openSecs[key] !== undefined ?
                    P.edit.openSecs[key] : !!filter;
                rows += '<details class="yf-group-box g' + (ngroups % 6) +
                    ' depth' + Math.min(groups.length, 3) + '" ' +
                    'data-sec="' + GUI.esc(key) + '" data-nav="' +
                    GUI.esc(key) + '"' + (gopen ? ' open' : '') + '>' +
                    '<summary class="yf-group" data-param="' + GUI.esc(key) +
                    '">' + GUI.esc(node.path.slice(1).join('.')) +
                    (node.section ? ' <span class="yf-group-desc">- ' +
                     GUI.esc(node.section) + '</span>' : '') +
                    P.edit.removeHtml(key) + '</summary>' +
                    '<div class="yf-group-body">';
                groups.push(key);
                ngroups++;
                continue;
            }
            nparams++;
            if (changedOnly && !P.edit.isChanged(node)) { continue; }
            if (!matches(node, key, help)) { continue; }
            shown++;
            rows += P.edit.rowHtml(node);
        }
        // close the sub-sections left open at the end of the section
        closeGroups('');
        if ((filter || changedOnly) && shown === 0) { return; }
        var name = sec.node.key;
        var saved = P.edit.openSecs[name];
        var isOpen = saved !== undefined ? saved : (!!filter || changedOnly);
        html += '<details class="yf-section" data-sec="' + GUI.esc(name) +
            '" data-nav="' + GUI.esc(name) + '"' + (isOpen ? ' open' : '') +
            '><summary data-param="' +
            GUI.esc(name) + '">' + GUI.esc(name) + ' <span ' +
            'class="yf-count">' + (sec.node.section ? GUI.esc(
                sec.node.section) + ' &middot; ' : '') + nparams +
            ' parameter(s)</span>' + (sec.node.kind === 'map' ?
            P.edit.removeHtml(name) : '') + '</summary>' +
            (sec.node.kind === 'map' ?
            rows : P.edit.rowHtml(sec.node)) + '</details>';
    });
    holder.innerHTML = html || '<p class="muted">No parameters match.</p>';
    holder.querySelectorAll('details').forEach(function (det) {
        det.addEventListener('toggle', function (ev) {
            // nested details: only record the box that was toggled
            if (ev.target !== det) { return; }
            P.edit.openSecs[det.getAttribute('data-sec')] = det.open;
            P.edit.updateNav();
        });
    });
    P.edit.updateNav();
    holder.querySelectorAll('[data-file-src]').forEach(function (btn) {
        btn.onclick = function (ev) {
            ev.preventDefault();
            var line = Number(btn.getAttribute('data-file-line'));
            var src = btn.getAttribute('data-file-src');
            // (the switch's active button does nothing - "Add" buttons
            //   rewrite with the same source)
            if (btn.classList.contains('active')) { return; }
            P.edit.switchSource(line, src);
        };
    });
    holder.querySelectorAll('[data-remove]').forEach(function (btn) {
        btn.onclick = function (ev) {
            // (not the Docs link of the key around it)
            ev.preventDefault();
            ev.stopPropagation();
            P.edit.removeParam(btn.getAttribute('data-remove'));
        };
    });
    holder.querySelectorAll('[data-line]').forEach(function (input) {
        var handler = function () { P.edit.fieldChanged(input); };
        input.addEventListener('input', handler);
        input.addEventListener('change', handler);
        input.addEventListener('blur', function () {
            P.edit.validateScalar(input);
        });
    });
    holder.querySelectorAll('[data-collection-line]').forEach(function (root) {
        var inputs = function () {
            return root.querySelectorAll('[data-collection-key], ' +
                                         '[data-collection-value]');
        };
        inputs().forEach(function (input) {
            input.addEventListener('input', function () {
                P.edit.collectionChanged(root);
            });
            input.addEventListener('blur', function () {
                P.edit.validateCollection(root);
            });
        });
        var add = root.querySelector('[data-collection-add]');
        add.onclick = function () {
            var target = root.querySelector('.yf-entries');
            var kind = root.getAttribute('data-collection-kind');
            var html = kind === 'list' ? P.edit.listEntryHtml('') :
                P.edit.dictEntryHtml({key: '', value: ''});
            target.insertAdjacentHTML('beforeend', html);
            var added = target.lastElementChild;
            added.querySelectorAll('input').forEach(function (input) {
                input.addEventListener('input', function () {
                    P.edit.collectionChanged(root);
                });
                input.addEventListener('blur', function () {
                    P.edit.validateCollection(root);
                });
            });
            P.edit.bindCollectionRemove(added, root);
            added.querySelector('input').focus();
        };
        root.querySelectorAll('[data-collection-remove]').forEach(function (btn) {
            P.edit.bindCollectionRemove(btn.closest('.yf-list-entry, ' +
                                                  '.yf-dict-entry'), root);
        });
    });
};

P.edit.bindCollectionRemove = function (entry, root) {
    var button = entry.querySelector('[data-collection-remove]');
    button.onclick = function () {
        var target = root.querySelector('.yf-entries');
        entry.remove();
        if (!target.children.length) {
            var kind = root.getAttribute('data-collection-kind');
            target.insertAdjacentHTML('beforeend', kind === 'list' ?
                P.edit.listEntryHtml('') : P.edit.dictEntryHtml(
                    {key: '', value: ''}));
            P.edit.bindCollectionRemove(target.lastElementChild, root);
            target.lastElementChild.querySelectorAll('input').forEach(
                function (input) {
                    input.addEventListener('input', function () {
                        P.edit.collectionChanged(root);
                    });
                    input.addEventListener('blur', function () {
                        P.edit.validateCollection(root);
                    });
                });
        }
        P.edit.collectionChanged(root);
        P.edit.validateCollection(root);
    };
};

P.edit.updateNav = function () {
    // the sticky "where am I" bar: the innermost open section / sub-section
    //   whose header has scrolled past the bar
    var bar = P.$('edit-nav');
    if (!bar) { return; }
    var form = P.$('edit-form');
    if (P.edit.view !== 'form' || !form.offsetParent) {
        bar.style.display = 'none';
        return;
    }
    // stick just below the (sticky) top bar, whatever its height
    var navbar = document.querySelector('.navbar');
    bar.style.top = (navbar ? navbar.offsetHeight : 0) + 'px';
    var limit = bar.getBoundingClientRect().bottom + 2;
    var current = null;
    form.querySelectorAll('details[open][data-nav]').forEach(function (det) {
        var box = det.getBoundingClientRect();
        // a box that starts above the bar and still reaches below it
        if (box.top < limit && box.bottom > limit) {
            var path = det.getAttribute('data-nav');
            if (!current || path.length > current.length) { current = path; }
        }
    });
    bar.style.display = '';
    if (!current) {
        bar.innerHTML = '<span class="muted">' + (P.edit.path ?
            GUI.esc(GUI.basename(P.edit.path)) : '') + '</span>';
        return;
    }
    var parts = current.split('.');
    bar.innerHTML = '<span class="muted">' + GUI.esc(GUI.basename(
        P.edit.path || '')) + '</span>' + parts.map(function (part, it) {
            return ' <span class="nav-sep">&rsaquo;</span> <a data-goto="' +
                GUI.esc(parts.slice(0, it + 1).join('.')) + '">' +
                GUI.esc(part) + '</a>';
        }).join('');
    bar.querySelectorAll('[data-goto]').forEach(function (link) {
        link.onclick = function () {
            var target = form.querySelector('details[data-nav="' +
                link.getAttribute('data-goto').replace(/"/g, '\\"') + '"]');
            if (!target) { return; }
            var top = target.getBoundingClientRect().top + window.scrollY -
                (limit - 2) - 4;
            window.scrollTo({top: top, behavior: 'smooth'});
        };
    });
};

P.edit.fieldChanged = function (input) {
    var line = Number(input.getAttribute('data-line'));
    P.edit.clearValidation(line, input);
    var node = P.edit.outline.nodes.filter(function (n) {
        return n.line === line; })[0];
    if (!node) { return; }
    var key = node.path.join('.');
    var original = node.kind === 'list' ? node.items.join('\n') : node.value;
    var value = input.value;
    if (input.tagName === 'SELECT' && node.kind === 'scalar' &&
        /^['"].*['"]$/.test(node.value) && value !== original) {
        // keep the quoting of quoted option values
        value = "'" + value.replace(/'/g, "''") + "'";
    }
    if (value === original || (input.tagName === 'SELECT' &&
        value === original.replace(/^['"]|['"]$/g, ''))) {
        delete P.edit.edits[line];
    } else if (node.kind === 'list') {
        P.edit.edits[line] = {line: line, key: node.key,
                              items: value.split('\n').filter(function (v) {
                                  return v.trim() !== ''; })};
    } else {
        P.edit.edits[line] = {line: line, key: node.key, value: value};
    }
    var row = input.closest('.yf-row');
    if (row) { row.classList.toggle('changed', !!P.edit.edits[line]); }
    P.edit.updateDirty();
    if (key.startsWith('RUN.') && String(value).toLowerCase() === 'true' &&
        String(original).replace(/^['"]|['"]$/g, '').toLowerCase() !==
        'true') {
        P.edit.promptFlavourSection(key.slice(4));
    }
};

P.edit.isChanged = function (node) {
    // edited in the form, or added since the file was loaded
    return !!P.edit.edits[node.line] || !!P.edit.added[node.path.join('.')];
};

// ---- add parameters (any POGOS / flavour constant) ----
P.edit.presentKeys = function () {
    // every key already in the open file (sections included)
    var keys = {};
    ((P.edit.outline || {}).nodes || []).forEach(function (node) {
        keys[node.path.join('.')] = true;
    });
    return keys;
};

P.edit.yamlDefault = function (info) {
    // the default as written in a yaml (file constants: their mapping)
    return info.yaml !== undefined ? info.yaml : info.default;
};

P.edit.addDialog = function () {
    if (!P.edit.path) { return; }
    if (Object.keys(P.params).length === 0) {
        GUI.toast('The parameter list is still loading', 'bad');
        return;
    }
    GUI.addParams({
        title: 'Add parameters to ' + GUI.basename(P.edit.path),
        intro: 'Every POGOS constant that is not in this yaml yet (by ' +
               'default only the sections already in the file - choose ' +
               '<b>All sections</b> for the other flavours). Click ' +
               '<b>+</b> to add one with its default value: it is added ' +
               'as an unsaved change, so edit its value in the form, then ' +
               'review and save. Click a name for its full description.',
        defaultLabel: 'Default',
        section: 'file',
        params: function () {
            var out = {};
            Object.keys(P.params).forEach(function (key) {
                var info = P.params[key];
                out[key] = {description: P.paramDescription(info),
                            dtype: info.file ? 'file' : info.dtype,
                            advanced: !info.user,
                            value: P.edit.yamlDefault(info)};
            });
            return out;
        },
        present: P.edit.presentKeys,
        add: P.edit.addParams
    });
};

P.edit.flavourInfo = function (name) {
    return (P.docs.flavours || []).filter(function (flavour) {
        return flavour.name === name;
    })[0] || null;
};

P.edit.flavourSectionPresent = function (name) {
    var info = P.edit.flavourInfo(name);
    var present = P.edit.presentKeys();
    var prefixes = info ? (info.own_prefixes || info.prefixes || []) :
        [name];
    return prefixes.some(function (prefix) { return !!present[prefix]; });
};

P.edit.promptFlavourSection = function (name) {
    if (P.edit.flavourSectionPresent(name)) { return; }
    var instmode = P.edit.valueFor('GLOBAL.INSTRUMENTMODE');
    GUI.get('api/pogos/demo_catalog').then(function (result) {
        var demos = (result.demos || []).filter(function (demo) {
            return (demo.instrument + '.' + demo.mode) === instmode &&
                (demo.flavours || []).indexOf(name) >= 0 &&
                (demo.sections || {})[name] && demo.sections[name].length;
        });
        if (!demos.length) {
            GUI.toast('No demo with a ' + name + ' section is available for ' +
                      instmode, 'bad');
            return;
        }
        var rows = demos.map(function (demo, index) {
            return '<label class="choice"><input type="radio" ' +
                'name="edit-flavour-demo" value="' + index + '"' +
                (index === 0 ? ' checked' : '') + '><span><b>' +
                GUI.esc(demo.object || demo.title || demo.setup_key) +
                '</b><small>' + GUI.esc(demo.description || '') + ' - ' +
                GUI.esc(demo.setup_key) + '</small></span></label>';
        }).join('');
        GUI.dialog({
            id: 'edit-flavour-demo', wide: true,
            title: 'Add ' + name + ' section',
            body: '<p><code>RUN.' + GUI.esc(name) +
                  '</code> is true, but its section is absent. Choose the ' +
                  'demo to copy <b>only</b> this flavour from.</p>' +
                  '<div class="edit-flavour-demos">' + rows + '</div>',
            buttons: [
                {label: 'Cancel'},
                {label: 'Add section', cls: 'primary', onclick: function (
                    close) {
                    var selected = document.querySelector(
                        'input[name="edit-flavour-demo"]:checked');
                    if (!selected) { return; }
                    var demo = demos[Number(selected.value)];
                    close();
                    P.edit.addFlavourSection(name, demo);
                }}
            ]
        });
    }).catch(GUI.fail);
};

P.edit.addFlavourSection = function (name, demo) {
    var present = P.edit.presentKeys();
    var entries = ((demo.sections || {})[name] || []).filter(function (entry) {
        return !present[entry.key];
    });
    if (!entries.length) {
        GUI.toast(name + ' is already present');
        return;
    }
    if (P.edit.view === 'raw') { P.edit.text = P.$('edit-raw').value; }
    P.edit.currentText().then(function (text) {
        return GUI.yamlAdd(text, entries);
    }).then(function (res) {
        if (res.errors && res.errors.length) {
            GUI.toast(res.errors.join('\n'), 'bad');
        }
        if (!res.added || !res.added.length) { return; }
        P.edit.text = res.text;
        P.edit.edits = {};
        P.$('edit-raw').value = res.text;
        P.edit.updateGutter();
        res.added.forEach(function (key) {
            P.edit.added[key] = true;
            P.edit.openSecs[key.split('.')[0]] = true;
        });
        GUI.toast('Added ' + name + ' from ' + demo.setup_key +
                  ' (not saved yet)', 'ok');
        return P.edit.refreshOutline();
    }).catch(GUI.fail);
};

P.edit.addParams = function (keys) {
    // add parameters to the open yaml (as an unsaved change)
    var entries = keys.map(function (key) {
        var info = P.params[key] || {};
        return {key: key, value: P.edit.yamlDefault(info),
                description: P.paramDescription(info),
                dtype: info.dtype || null};
    });
    if (P.edit.view === 'raw') { P.edit.text = P.$('edit-raw').value; }
    return P.edit.currentText().then(function (text) {
        return GUI.yamlAdd(text, entries);
    }).then(function (res) {
        if (res.errors && res.errors.length) {
            GUI.toast(res.errors.join('\n'), 'bad');
        }
        if (!res.added || !res.added.length) { return false; }
        P.edit.text = res.text;
        P.edit.edits = {};
        P.$('edit-raw').value = res.text;
        P.edit.updateGutter();
        // highlight the added rows (and open their sections)
        res.added.forEach(function (key) {
            P.edit.added[key] = true;
            P.edit.openSecs[key.split('.')[0]] = true;
        });
        GUI.toast('Added ' + res.added.join(', ') + ' (not saved yet)');
        return P.edit.refreshOutline().then(function () { return true; });
    }).catch(function (err) { GUI.fail(err); return false; });
};

// ---- remove a parameter (back to its default) ----
P.edit.removeHtml = function (key) {
    // every yaml key and section can be removed, including unknown ones
    if (!P.edit.path) { return ''; }
    return '<button type="button" class="yf-remove" data-remove="' +
        GUI.esc(key) + '" title="Remove ' + GUI.esc(key) +
        ' and its contents from the yaml">&#10005;</button>';
};

P.edit.removalWarnings = function (key) {
    var nodes = ((P.edit.outline || {}).nodes || []);
    var node = nodes.filter(function (n) {
        return n.path.join('.') === key; })[0];
    var warnings = [];
    var descendants = nodes.filter(function (n) {
        var path = n.path.join('.');
        return path === key || path.indexOf(key + '.') === 0;
    });
    var required = descendants.filter(function (n) {
        var path = n.path.join('.');
        var info = P.params[path];
        var copied = P.copyRequirements.some(function (entry) {
            return entry.key === path;
        });
        return (info && info.required) || copied;
    });
    if (required.length) {
        warnings.push('This removes required constant(s): <code>' +
                      required.map(function (n) {
                          return GUI.esc(n.path.join('.')); }).join('</code>, ' +
                      '<code>') + '</code>.');
    }
    if (node && node.kind === 'map') {
        (P.docs.flavours || []).forEach(function (flavour) {
            if (String(P.edit.valueFor('RUN.' + flavour.name))
                .toLowerCase() !== 'true') { return; }
            var prefixes = flavour.own_prefixes || flavour.prefixes || [];
            var active = prefixes.some(function (prefix) {
                return prefix === key || prefix.indexOf(key + '.') === 0 ||
                    key.indexOf(prefix + '.') === 0;
            });
            if (active) {
                warnings.push('<code>RUN.' + GUI.esc(flavour.name) +
                              '</code> is true, so this section is active.');
            }
        });
    }
    return warnings;
};

P.edit.removeParam = function (key) {
    // take a constant out of the open yaml (as an unsaved change) so its
    //   default is used again
    var info = P.params[key] || {};
    var node = ((P.edit.outline || {}).nodes || []).filter(function (n) {
        return n.path.join('.') === key; })[0];
    var current = '';
    if (node && node.kind !== 'map') { current = P.edit.nodeValue(node); }
    var warnings = P.edit.removalWarnings(key);
    var warning = warnings.length ? GUI.confirm('Warning: remove in-use data',
        '<p>Remove <code>' + GUI.esc(key) + '</code> anyway?</p><div ' +
        'class="notice warn">' + warnings.join('<br>') + '</div>',
        'Continue') : Promise.resolve(true);
    warning.then(function (allowed) {
        if (!allowed) { return false; }
        return GUI.confirmRemove({key: key, file: GUI.basename(P.edit.path),
                                  known: !!P.params[key], current: current,
                                  value: info.default,
                                  defaultLabel: 'POGOS default'});
    }).then(function (ok) {
            if (!ok) { return; }
            if (P.edit.view === 'raw') { P.edit.text = P.$('edit-raw').value; }
            return P.edit.currentText().then(function (text) {
                return GUI.yamlRemove(text, [key]);
            }).then(function (res) {
                if (res.errors && res.errors.length) {
                    GUI.toast(res.errors.join('\n'), 'bad');
                }
                if (!res.removed || !res.removed.length) { return; }
                P.edit.text = res.text;
                P.edit.edits = {};
                P.$('edit-raw').value = res.text;
                res.removed.forEach(function (k) { delete P.edit.added[k]; });
                P.edit.updateGutter();
                GUI.toast('Removed ' + res.removed.join(', ') + ' (not ' +
                          'saved yet)');
                return P.edit.refreshOutline();
            });
        }).catch(GUI.fail);
};

P.edit.revert = function () {
    if (!P.edit.path) { return; }
    P.edit.confirmDiscard().then(function (ok) {
        if (!ok) { return; }
        P.edit.text = P.edit.original;
        P.edit.edits = {};
        P.edit.added = {};
        P.$('edit-raw').value = P.edit.text;
        P.edit.updateGutter();
        P.edit.refreshOutline();
    });
};

P.edit.review = function () {
    if (!P.edit.path) { return; }
    P.edit.currentText().then(function (text) {
        GUI.showDiff({left_text: P.edit.original, right_text: text,
                      left_name: P.edit.path + ' (on disk)',
                      right_name: P.edit.path + ' (edited)',
                      title: 'Review changes'});
    });
};

P.edit.save = function () {
    if (!P.edit.path) { return; }
    if (!P.edit.mode || P.edit.mode === 'new') {
        GUI.toast('Choose Edit original or Save a copy before saving', 'bad');
        return;
    }
    if (Object.keys(P.edit.validation).length) {
        GUI.toast('Fix the highlighted invalid value(s) before saving', 'bad');
        return;
    }
    var target = P.edit.target;
    P.edit.currentText().then(function (text) {
        var doSave = function (force) {
            return GUI.post('api/pogos/yaml_save', {
                path: target, text: text, force: force,
                mtime: target === P.edit.path ? P.edit.mtime : null
            }).then(function (res) {
                if (res.conflict) {
                    return GUI.confirm('File changed on disk', GUI.esc(
                        res.message), 'Save anyway').then(function (ok) {
                        if (ok) { return doSave(true); }
                    });
                }
                GUI.toast(res.message, res.success ? 'ok' : 'bad');
                if (!res.success) { return; }
                P.loadYamls();
                P.selectYaml('edit-select', res.path);
                return P.edit.load(res.path).then(function () {
                    P.edit.activateWorkflow('original');
                });
            }).catch(GUI.fail);
        };
        if (text === P.edit.original && target === P.edit.path) {
            GUI.toast('No changes to save');
            return;
        }
        GUI.showDiff({left_text: P.edit.original, right_text: text,
                      left_name: P.edit.path,
                      right_name: target + ' (to be saved)',
                      title: 'Save ' + GUI.basename(target) + '?',
                      buttons: [{label: 'Cancel'},
                                {label: 'Save and continue', cls: 'primary',
                                 onclick: function (close) {
                                     close();
                                     doSave(false);
                                 }}]});
    });
};

P.edit.copyForm = function () {
    var values = {};
    P.$('edit-required-params').querySelectorAll('[data-copy-required]')
        .forEach(function (input) {
            values[input.getAttribute('data-copy-required')] = input.value.trim();
        });
    return {yaml: P.edit.path, interactive: false,
            project_name: P.$('edit-project-name').value.trim(),
            description: P.$('edit-description').value.trim(),
            required_params: values};
};

P.edit.disabledFlavourSections = function () {
    var present = P.edit.presentKeys();
    var stale = [];
    (P.docs.flavours || []).forEach(function (flavour) {
        if (flavour.name === 'GENERAL' ||
            String(P.edit.valueFor('RUN.' + flavour.name)).toLowerCase() !==
                'false') { return; }
        var prefixes = flavour.own_prefixes || [];
        if (!prefixes.length) { prefixes = [flavour.name]; }
        prefixes.forEach(function (prefix) {
            if (present[prefix] && stale.indexOf(prefix) < 0) {
                stale.push(prefix);
            }
        });
    });
    return stale;
};

P.edit.removeDisabledFlavourSections = function (text) {
    var keys = P.edit.disabledFlavourSections();
    if (!keys.length) { return Promise.resolve(text); }
    var body = '<p>The following run switches are false, but their ' +
        'flavour section is still present:</p><p><code>' +
        keys.map(GUI.esc).join('</code>, <code>') + '</code></p>' +
        '<p>Remove those unused sections from the yaml used to create ' +
        'the new project?</p>';
    return GUI.confirm('Remove disabled flavour sections?', body,
                       'Remove sections').then(function (remove) {
        if (!remove) { return text; }
        return GUI.yamlRemove(text, keys).then(function (res) {
            if (res.errors && res.errors.length) {
                GUI.toast(res.errors.join('\n'), 'bad');
            }
            if (!res.removed || !res.removed.length) { return text; }
            P.edit.text = res.text;
            P.edit.edits = {};
            P.$('edit-raw').value = res.text;
            P.edit.updateGutter();
            GUI.toast('Removed disabled section(s): ' +
                      res.removed.join(', '), 'ok');
            return P.edit.refreshOutline().then(function () {
                return res.text;
            });
        });
    });
};

P.edit.copyProject = function () {
    if (!P.edit.path) { GUI.toast('Load a yaml first', 'bad'); return; }
    if (P.edit.mode !== 'new') {
        P.$('edit-card').style.display = 'none';
        P.$('edit-workflow').style.display = '';
        var radio = document.querySelector('input[name="edit-mode"][value="new"]');
        radio.checked = true;
        P.edit.selectMode('new');
        P.$('edit-workflow').scrollIntoView({behavior: 'smooth', block: 'start'});
        return;
    }
    var form = P.edit.copyForm();
    var previous = P.edit.valueFor('GLOBAL.PROJECT_NAME');
    if (!form.project_name || !form.description || Object.keys(
        form.required_params).some(function (key) {
            return !form.required_params[key];
        })) {
        GUI.toast('Complete the project, description, and all required fields',
                  'bad');
        return;
    }
    if (form.project_name === previous) {
        GUI.toast('The new project name must differ from the source project',
                  'bad');
        return;
    }
    GUI.post('api/pogos/project_name', {name: form.project_name})
        .then(function (result) {
            if (!result.valid) { GUI.toast(result.error, 'bad'); return; }
            if (result.exists) {
                GUI.toast('A project named ' + form.project_name +
                          ' already exists', 'bad');
                return;
            }
            return P.edit.currentText().then(function (text) {
                return P.edit.removeDisabledFlavourSections(text);
            }).then(function (text) {
                return GUI.post('api/pogos/preview', {
                    action: 'edit', form: form
                }).then(function (preview) {
                    if (preview.error) { GUI.toast(preview.error, 'bad'); return; }
                    GUI.setCli('cli-edit', preview.display);
                    var details = Object.keys(form.required_params).map(
                        function (key) { return '<dt>' + GUI.esc(key) +
                            '</dt><dd>' + GUI.esc(form.required_params[key]) +
                            '</dd>'; }).join('');
                    return GUI.confirm('Create new observation',
                        '<dl class="summary-list"><dt>Project</dt><dd>' +
                        GUI.esc(form.project_name) + '</dd><dt>Description' +
                        '</dt><dd>' + GUI.esc(form.description) + '</dd>' +
                        details + '</dl><p>Input file lists will be cleared by ' +
                        '<code>pogos_edit</code>. The source yaml is not changed.' +
                        '</p>', 'Create project').then(function (ok) {
                            if (!ok) { return; }
                            form.text = text;
                            GUI.startJob('api/pogos/edit', form,
                                         GUI.consoles.edit);
                        });
                });
            });
        }).catch(GUI.fail);
};

/* ==========================================================================
   Run
   ========================================================================== */
P.run = {info: null, infoFor: null, loading: null};

P.run.yaml = function () { return P.$('run-select').value; };

P.run.selected = function () {
    var path = P.run.yaml();
    if (path) { GUI.store('yaml-run-select', path); }
    P.$('run-summary').innerHTML = path ? P.pills(P.summaryOf(path)) : '';
    P.run.loadInfo();
    P.run.updateCli();
    P.run.previewBatch();
};

P.run.init = function () {
    // files may have been downloaded meanwhile: re-check on entering Run
    GUI.onTab('run', function () {
        if (P.run.yaml() && !P.run.loading) { P.run.loadInfo(); }
    });
    P.run.setBatchOnly(GUI.recall('run-batch-only', false), false);
    P.run.setReady(false, 'choose a yaml first');
};

P.run.batchOnly = function () {
    return !!P.$('run-batch-only').checked;
};

P.run.setBatchOnly = function (on, remember) {
    on = !!on;
    ['run-batch-only', 'runs-batch-only'].forEach(function (id) {
        var box = P.$(id);
        if (box) { box.checked = on; }
    });
    if (remember !== false) { GUI.store('run-batch-only', on); }
};

P.run.setReady = function (ready, note) {
    // the run buttons wait for the yaml summary (and its file checks)
    document.querySelectorAll('#tab-run .run-go').forEach(function (btn) {
        btn.disabled = !ready;
    });
    document.querySelectorAll('#tab-run .run-go-note').forEach(function (el) {
        el.textContent = note || '';
    });
};

P.run.loadInfo = function () {
    // load the yaml summary + input file status (before a run is allowed)
    var path = P.run.yaml();
    var holder = P.$('run-info');
    P.run.info = null;
    P.run.infoFor = null;
    P.run.loading = path || null;
    if (!path) {
        holder.innerHTML = '';
        P.run.setReady(false, 'choose a yaml first');
        return;
    }
    P.run.setReady(false, 'checking the yaml input files...');
    if (!holder.innerHTML) {
        holder.innerHTML = '<div class="notice">Loading the yaml summary ' +
            'and checking its input files (a few seconds the first time)' +
            '...</div>';
    } else {
        holder.style.opacity = 0.5;
    }
    GUI.get('api/pogos/yaml_files', {yaml: path}).then(function (info) {
        if (P.run.loading !== path) { return; }
        P.run.loading = null;
        P.run.info = info;
        P.run.infoFor = path;
        holder.style.opacity = 1;
        P.run.renderInfo();
        P.run.setReady(true, '');
    }).catch(function (err) {
        if (P.run.loading !== path) { return; }
        P.run.loading = null;
        holder.style.opacity = 1;
        holder.innerHTML = '<div class="notice bad">Could not check the ' +
            'yaml: ' + GUI.esc(err.message || err) + ' <button ' +
            'class="small" id="run-info-retry">Retry</button></div>';
        P.$('run-info-retry').onclick = P.run.loadInfo;
        // still allow the run (pogos_run reports the problem itself)
        P.run.setReady(true, 'yaml check failed - see above');
    });
};

P.run.fileStates = {
    ok: ['ok', 'on disk'],
    cached: ['run', 'in download cache (linked at run start)'],
    download: ['warn', 'to download at run start'],
    pending: ['warn', 'not retrieved yet (downloads at run start)'],
    missing: ['bad', 'missing'],
    chained: ['', 'made by an earlier step'],
    unset: ['', 'not set'],
    error: ['bad', 'error']
};

P.run.renderInfo = function () {
    var info = P.run.info;
    var holder = P.$('run-info');
    if (!info) { holder.innerHTML = ''; return; }
    var sum = info.summary || {};
    var demo = info.demo;
    var tile = function (label, html, wide) {
        return '<div class="demo-tile' + (wide ? ' wide' : '') + '"><div ' +
            'class="demo-label">' + label + '</div><div class="demo-value">' +
            html + '</div></div>';
    };
    var code = function (text) {
        return text ? '<code>' + GUI.esc(text) + '</code>' :
            '<span class="muted">-</span>';
    };
    // ---- header (as the demo cards) ----
    var html = '<div class="demo-row run-card"><div class="demo-head">' +
        '<div class="demo-head-text"><div class="demo-title">' +
        GUI.esc(demo ? (demo.object || demo.key) : sum.name) +
        (sum.instmode ? ' <span class="pill run">' +
         GUI.esc(sum.instmode) + '</span>' : '') +
        (demo ? (demo.keywords || []).map(function (kw) {
            return ' <span class="pill">' + GUI.esc(kw) + '</span>';
        }).join('') : '') + '</div><div class="demo-desc">' +
        GUI.esc(demo ? (demo.description || demo.title || '') :
                'Not a known demo project - the summary comes from the ' +
                'yaml itself.') + '</div></div><button class="small" ' +
        'id="run-info-refresh" title="check the files on disk again">' +
        '&#8635; Re-check files</button></div><div class="demo-tiles">';
    html += tile('Project name', code(sum.project));
    html += tile('Yaml file', code(sum.name) + '<div class="muted small">' +
                 (sum.version ? 'POGOS v' + GUI.esc(sum.version) : '') +
                 (info.version_ok ? '' : ' <span class="pill warn">older ' +
                  'version - needs Accept old</span>') + '</div>');
    html += tile('Flavours', (sum.steps || []).length ?
                 (sum.steps || []).map(function (st) {
                     return P.levelPill(P.flavourLevel(st), st);
                 }).join(' ') :
                 '<span class="pill bad">no steps enabled</span>');
    html += tile('Data path', code(sum.data_path));
    if (demo) {
        html += tile('Demo', code(demo.key) + '<div class="muted small">' +
                     GUI.esc(demo.author || '') + ' &middot; ' +
                     GUI.esc(demo.date || '') + '</div>');
    }
    // ---- input file status ----
    var files = info.files || [];
    var counts = info.counts || {};
    var bad = counts.missing || 0;
    var errs = counts.error || 0;
    var fetch = (counts.download || 0) + (counts.pending || 0);
    var notice;
    if (bad || errs) {
        notice = '<div class="notice bad">' + (bad ? bad + ' input file ' +
            'parameter(s) point at local files that are not on disk' : '') +
            (bad && errs ? '; ' : '') + (errs ? errs + ' could not be ' +
            'checked' : '') + '.</div>';
    } else if (fetch) {
        notice = '<div class="notice warn">' + fetch + ' input file ' +
            'parameter(s) are not retrieved yet - <code>pogos_run</code> ' +
            'downloads them at the start of the run (a batch job needs ' +
            'internet access on its node).</div>';
    } else {
        notice = '<div class="notice ok">All input files of the enabled ' +
            'steps are ready.</div>';
    }
    var rows = files.map(function (f, it) {
        var st = P.run.fileStates[f.status] || ['', f.status];
        var nfile = f.files.length;
        var nok = nfile - f.nmissing;
        var detail = '';
        if (nfile) {
            detail = '<details><summary class="small">' + nok + ' / ' +
                nfile + ' on disk' + '</summary><ul class="run-files">' +
                f.files.map(function (item) {
                    return '<li class="' + (item.exists ? 'ok' : 'bad') +
                        '"><span class="run-file-mark">' + (item.exists ?
                        '&#10004;' : (item.cached ? '&#8635;' : '&#10008;')) +
                        '</span><code title="' + GUI.esc(item.path) + '">' +
                        GUI.esc(item.name) + '</code>' + (item.link ?
                        ' <span class="muted small">(link)</span>' : '') +
                        (!item.exists && item.cached ? ' <span class="muted' +
                         ' small">in download cache</span>' : '') + '</li>';
                }).join('') + '</ul></details>';
        } else if (f.status === 'pending') {
            detail = '<span class="muted small">file list comes from the ' +
                'source</span>';
        }
        return '<tr class="run-file-row ' + GUI.esc(f.status) + '"><td>' +
            '<span class="mono small" data-param="' + GUI.esc(f.key) + '">' +
            GUI.esc(f.key) + '</span></td><td class="small">' +
            GUI.esc(f.label || (f.set ? f.source : '')) + '</td><td>' +
            '<span class="pill ' + st[0] + '">' + GUI.esc(st[1]) +
            '</span>' + (f.error ? '<div class="small st-error">' +
            GUI.esc(f.error) + '</div>' : '') + '</td><td>' + detail +
            '</td><td class="mono small run-dir">' + GUI.esc(f.directory ||
            '') + '</td></tr>';
    }).join('');
    html += tile('Input files (' + files.length + ' parameter(s) of the ' +
                 'enabled steps)', notice + (files.length ? '<div ' +
                 'class="table-wrap"><table class="run-files-table"><thead>' +
                 '<tr><th>Parameter</th><th>Source</th><th>Status</th>' +
                 '<th>Files</th><th>Directory</th></tr></thead><tbody>' +
                 rows + '</tbody></table></div>' : ''), true);
    html += '</div></div>';
    holder.innerHTML = html;
    P.$('run-info-refresh').onclick = P.run.loadInfo;
};

P.run.checkFiles = function () {
    // resolve true to go ahead (asks first if local files are missing)
    var info = P.run.info;
    if (!info || P.run.infoFor !== P.run.yaml() || !info.counts ||
        !info.counts.missing) {
        return Promise.resolve(true);
    }
    return GUI.confirm('Input files missing', info.counts.missing +
                       ' input file parameter(s) point at local files ' +
                       'that are not on disk - the run will probably ' +
                       'fail. Run anyway?', 'Run anyway');
};

P.run.browse = function () {
    P.browseYaml('run-select').then(function () { P.run.selected(); });
};

P.run.openInEdit = function () {
    if (P.run.yaml()) { P.edit.open(P.run.yaml()); }
};

P.run.form = function () {
    return {yaml: P.run.yaml(), accept_old: P.$('run-accept-old').checked,
            stream_plots: P.$('run-stream-plots').checked};
};

P.run.updateCli = function () {
    if (!P.path) { return; }
    GUI.post('api/pogos/preview', {action: 'run', form: P.run.form()})
        .then(function (res) { GUI.setCli('cli-run', res.display ||
                                          res.error); })
        .catch(function () { return null; });
    P.run.previewBatch();
};

P.run.runLocal = function () {
    if (!P.run.yaml()) { GUI.toast('Choose a yaml first', 'bad'); return; }
    if (P.run.loading) { GUI.toast('Still checking the yaml', 'bad'); return; }
    P.run.checkFiles().then(function (ok) {
        if (!ok) { return; }
        if (P.run.batchOnly()) {
            P.run.doBatch(P.run.batchForm({submit: true}));
            return;
        }
        GUI.startJob('api/pogos/run', P.run.form(), GUI.consoles.run);
    });
};

P.run.batchForm = function (extra) {
    var form = P.run.form();
    form.template = P.$('batch-template').value;
    form.submit = P.$('batch-submit').checked;
    Object.keys(extra || {}).forEach(function (k) { form[k] = extra[k]; });
    return form;
};

P.run.previewBatch = P.debounce(function () {
    if (!P.path || !P.run.yaml()) {
        P.$('batch-preview').textContent = '(choose a yaml)';
        return;
    }
    GUI.post('api/pogos/batch', P.run.batchForm({preview: true}))
        .then(function (res) { P.$('batch-preview').textContent = res.text; })
        .catch(function (err) {
            P.$('batch-preview').textContent = err.message; });
}, 300);

P.run.batch = function () {
    if (!P.run.yaml()) { GUI.toast('Choose a yaml first', 'bad'); return; }
    if (P.run.loading) { GUI.toast('Still checking the yaml', 'bad'); return; }
    P.run.checkFiles().then(function (ok) { if (ok) { P.run.doBatch(); } });
};

P.run.doBatch = function (form) {
    GUI.post('api/pogos/batch', form || P.run.batchForm()).then(function (res) {
        var box = P.$('batch-result');
        box.style.display = '';
        box.className = 'notice ' + (res.success ? 'ok' : 'bad');
        box.innerHTML = GUI.esc(res.message) + (res.script ?
            '<br><code>' + GUI.esc(res.script) + '</code> <button ' +
            'class="small" id="batch-view">View script</button>' : '') +
            (res.job_id ? ' <button class="small" id="batch-procs">' +
             'Processes</button>' : '');
        if (P.$('batch-view')) {
            P.$('batch-view').onclick = function () {
                GUI.viewText(res.script); };
        }
        if (P.$('batch-procs')) {
            P.$('batch-procs').onclick = function () {
                GUI.setTab('processes'); };
        }
    }).catch(GUI.fail);
};

/* ---- batch templates ---------------------------------------------------- */
P.tpl = {fields: []};

P.tpl.refreshNames = function () {
    return GUI.get('api/templates').then(function (data) {
        P.tpl.fields = data.fields;
        P.$('batch-no-sbatch').style.display = data.sbatch ? 'none' : '';
        if (!data.sbatch) { P.$('batch-submit').checked = false; }
        ['batch-template', 'tpl-load'].forEach(function (id) {
            var select = P.$(id);
            var current = select.value;
            select.innerHTML = data.names.map(function (name) {
                return '<option>' + GUI.esc(name) + '</option>';
            }).join('');
            if (current && data.names.indexOf(current) >= 0) {
                select.value = current;
            }
        });
        P.tpl.load(P.$('tpl-load').value);
        P.run.previewBatch();
    }).catch(GUI.fail);
};

P.tpl.load = function (name) {
    return GUI.get('api/template', {name: name}).then(function (tpl) {
        P.$('tpl-name').value = name || 'default';
        P.$('tpl-fields').innerHTML = P.tpl.fields.map(function (field) {
            return '<div class="field"><label class="field-label">' +
                GUI.esc(field.replace(/_/g, ' ')) + '</label><input ' +
                'type="text" data-tpl="' + field + '" value="' +
                GUI.esc(tpl[field] === undefined ? '' : tpl[field]) +
                '"></div>';
        }).join('');
        P.$('tpl-activation').value = (tpl.activation || []).join('\n');
    }).catch(GUI.fail);
};

P.tpl.save = function () {
    var form = {name: P.$('tpl-name').value.trim() || 'default',
                activation: P.$('tpl-activation').value};
    document.querySelectorAll('[data-tpl]').forEach(function (input) {
        form[input.getAttribute('data-tpl')] = input.value;
    });
    GUI.post('api/template', form).then(function (res) {
        P.$('tpl-saved').textContent = res.message;
        GUI.toast(res.message, 'ok');
        P.tpl.refreshNames().then(function () {
            P.$('batch-template').value = form.name;
            P.$('tpl-load').value = form.name;
            P.run.previewBatch();
        });
    }).catch(GUI.fail);
};

/* ==========================================================================
   Actions
   ========================================================================== */
P.act = {snapshot: null, preview: null};

P.act.yaml = function () { return P.$('act-select').value; };

P.act.selected = function () {
    var path = P.act.yaml();
    if (path) { GUI.store('yaml-act-select', path); }
    P.$('act-summary').innerHTML = path ? P.pills(P.summaryOf(path)) : '';
    P.$('reset-preview').style.display = 'none';
    P.act.preview = null;
    P.act.updateCli();
    P.act.loadBackups();
    // the Developer cli chip shows the gui path until a path is typed
    GUI.setCli('cli-alldemos', P.dev.cli());
};

P.act.browse = function () {
    P.browseYaml('act-select').then(function () { P.act.selected(); });
};

P.act.updateCli = function () {
    if (!P.path) { return; }
    var form = {yaml: P.act.yaml(),
                accept_old: P.$('reset-accept-old').checked};
    [['config_check', 'cli-config-check'], ['config_fix', 'cli-config-fix'],
     ['reset', 'cli-reset']].forEach(function (pair) {
        GUI.post('api/pogos/preview', {action: pair[0], form: form})
            .then(function (res) { GUI.setCli(pair[1], res.display ||
                                              res.error); })
            .catch(function () { return null; });
    });
};

P.act.loadBackups = function () {
    var select = P.$('act-backups');
    var path = P.act.yaml();
    if (!path) { select.innerHTML = '<option value="">(no yaml)</option>';
                 return; }
    GUI.get('api/pogos/backups', {path: path}).then(function (data) {
        select.innerHTML = data.backups.length ? data.backups.map(
            function (b) {
                return '<option value="' + GUI.esc(b.path) + '">' +
                    GUI.fmtTime(b.mtime) + ' (' + GUI.fmtAge(b.mtime) +
                    ')</option>';
            }).join('') : '<option value="">(no backups yet)</option>';
    }).catch(GUI.fail);
};

P.act.need = function () {
    if (!P.act.yaml()) { GUI.toast('Choose a yaml first', 'bad');
                         return false; }
    return true;
};

P.act.config = function (fix) {
    if (!P.act.need()) { return; }
    GUI.post('api/pogos/config', {yaml: P.act.yaml(), fix: fix})
        .then(function (res) {
            if (res.started === false || res.error) {
                GUI.toast(res.message || res.error, 'bad');
                return;
            }
            P.act.snapshot = fix ? {before: res.snapshot,
                                    after: P.act.yaml()} : null;
            GUI.toast(res.message, 'ok');
            GUI.consoles.actions.focus();
        }).catch(GUI.fail);
};

P.act.done = function (job) {
    // pogos_config (fix) finished: show what changed
    P.loadYamls();
    P.act.loadBackups();
    var snap = P.act.snapshot;
    P.act.snapshot = null;
    if (!snap || job.kind !== 'config') { return; }
    GUI.post('api/diff', {left: snap.before, right: snap.after, any: 1,
                          context: 4}).then(function (data) {
        if (data.identical) {
            GUI.toast('pogos_config made no changes to the yaml', 'ok');
            return;
        }
        GUI.showDiff({left: snap.before, right: snap.after, any: true,
                      title: 'Changes made by pogos_config',
                      leftLabel: 'before pogos_config',
                      rightLabel: 'after: ' + snap.after});
    }).catch(GUI.fail);
};

P.act.diffBackup = function () {
    var backup = P.$('act-backups').value;
    if (!backup || !P.act.yaml()) { GUI.toast('No backup chosen', 'bad');
                                    return; }
    GUI.showDiff({left: backup, right: P.act.yaml(), any: true,
                  title: 'Backup vs current', leftLabel: 'backup ' +
                  GUI.basename(backup), rightLabel: 'current ' +
                  P.act.yaml()});
};

P.act.pickDiff = function (side) {
    GUI.pickFile({title: 'Choose the ' + side + ' file', any: true,
                  start: P.$('diff-' + side).value || (P.path || '')})
        .then(function (path) { if (path) { P.$('diff-' + side).value = path;
                                            } });
};

P.act.resetGui = function () {
    // wipe everything the gui made (projects / downloads / yamls kept)
    GUI.confirmTyped({
        title: 'Reset POGOS gui',
        html: 'Delete <code>' + GUI.esc(P.path + '/pogos_gui') + '</code> ' +
            '(logs, run records, streamed plots, batch scripts, yaml ' +
            'backups, process registry), clear the activity logs and the ' +
            'settings this browser remembers?<br><b>Kept:</b> project ' +
            'data, downloaded source data, yaml files and the POGOS path.',
        word: 'RESET', label: 'Reset gui'
    }).then(function (ok) {
        if (!ok) { return; }
        GUI.post('api/pogos/gui_reset', {confirm: 'RESET'})
            .then(function (res) {
                if (!res.success) {
                    GUI.toast(res.message, 'bad');
                    return;
                }
                // forget this browser's settings (except the POGOS path)
                try {
                    var prefix = GUI.config.storagePrefix + '-';
                    Object.keys(localStorage).forEach(function (key) {
                        if (key.indexOf(prefix) === 0 &&
                            key !== prefix + 'path') {
                            localStorage.removeItem(key);
                        }
                    });
                } catch (err) { /* storage disabled */ }
                GUI.toast(res.message, 'ok');
                setTimeout(function () { location.reload(); }, 800);
            }).catch(GUI.fail);
    });
};

P.act.diffFiles = function () {
    var left = P.$('diff-left').value.trim();
    var right = P.$('diff-right').value.trim();
    if (!left || !right) { GUI.toast('Choose both files', 'bad'); return; }
    GUI.showDiff({left: left, right: right, any: true,
                  title: 'Compare files'});
};

P.act.runsAction = function (kind) {
    // the actions on every run: retry all failed / stop all running /
    //   reset run records (dry run: report only)
    var spec = {
        retry: {url: 'api/pogos/retry_failed', dry: 'runs-retry-dry',
                title: 'Retry all failed', label: 'Retry',
                html: 'Run every failed / stopped / lost run again?'},
        stop: {url: 'api/pogos/stop_all', dry: 'runs-stop-dry',
               title: 'Stop all running', label: 'Stop all',
               html: 'Stop every run and command started from this gui?'},
        reset: {url: 'api/pogos/runs_reset', dry: 'runs-reset-dry',
                title: 'Reset run records', label: 'Remove records',
                html: null}
    }[kind];
    var dry = P.$(spec.dry).checked;
    var form = {dry_run: dry};
    if (kind === 'retry') { form.batch_only = P.run.batchOnly(); }
    if (kind === 'reset') {
        form.state = P.$('runs-reset-state').value;
        spec.html = 'Remove the <b>' + GUI.esc(form.state === 'all' ?
            'finished' : form.state) + '</b> run records from the Status ' +
            'and Processes tabs?';
    }
    var go = function () {
        return GUI.post(spec.url, form).then(function (res) {
            GUI.toast(res.message, res.success === false ? 'bad' : 'ok',
                      8000);
            if (kind === 'retry') {
                P.$('runs-retry-list').textContent = (res.runs || []).length ?
                    (dry ? 'Would retry: ' : 'Retried: ') +
                    res.runs.join(', ') : '';
                if (!dry && res.local) { GUI.consoles.run.focus(); }
            }
            if (!dry) { P.status.refresh(); GUI.refreshState(); }
        }).catch(GUI.fail);
    };
    if (dry) { go(); return; }
    GUI.confirm(spec.title, spec.html, spec.label).then(function (ok) {
        if (ok) { go(); }
    });
};

P.act.renderPreview = function (data) {
    var box = P.$('reset-preview');
    box.style.display = '';
    var rows = '';
    Object.keys(data.targets).forEach(function (step) {
        data.targets[step].forEach(function (target) {
            rows += '<tr><td>' + GUI.esc(step) + '</td><td>' +
                GUI.esc(target.path) + '</td><td class="num">' +
                target.nfiles + '</td><td class="num">' +
                GUI.fmtBytes(target.size) + '</td></tr>';
        });
    });
    box.innerHTML = '<h3>Reset preview: ' + GUI.esc(GUI.basename(data.yaml)) +
        '</h3>' + (data.version_ok ? '' : '<div class="notice warn">This ' +
        'yaml is from another POGOS version - tick "accept older yaml" to ' +
        'reset it.</div>') + (data.ndirs === 0 ? '<div class="notice ok">' +
        'Nothing to reset - no output / plot / temporary / other ' +
        'directories exist for this yaml.</div>' : '<p>' + data.ndirs +
        ' directories (' + data.nfiles + ' files, ' +
        GUI.fmtBytes(data.size) + ') will be deleted and recreated empty:' +
        '</p><div class="table-wrap"><table class="reset-table"><thead><tr>' +
        '<th>Step</th><th>Directory</th><th class="num">Files</th>' +
        '<th class="num">Size</th></tr></thead><tbody>' + rows +
        '</tbody></table></div>') + (data.warnings.length ? '<div ' +
        'class="notice warn">' + data.warnings.map(GUI.esc).join('<br>') +
        '</div>' : '');
};

P.act.resetPreview = function () {
    if (!P.act.need()) { return Promise.resolve(null); }
    var box = P.$('reset-preview');
    box.style.display = '';
    box.innerHTML = '<p class="muted">Working out what pogos_reset would ' +
        'delete (loads the POGOS constants - a few seconds)...</p>';
    return GUI.post('api/pogos/reset_preview', {yaml: P.act.yaml()}, 300000)
        .then(function (data) {
            P.act.preview = data;
            P.act.renderPreview(data);
            return data;
        }).catch(function (err) {
            box.innerHTML = '<div class="notice bad">' + GUI.esc(err.message) +
                '</div>';
            return null;
        });
};

P.act.reset = function () {
    if (!P.act.need()) { return; }
    var go = function (data) {
        if (!data) { return; }
        if (data.ndirs === 0) { GUI.toast('Nothing to reset', 'ok'); return; }
        GUI.confirmTyped({title: 'Reset project outputs', word: 'RESET',
                          label: 'Reset',
                          html: '<p>This permanently deletes <b>' +
                                data.ndirs + ' directories</b> (' +
                                data.nfiles + ' files, ' +
                                GUI.fmtBytes(data.size) + ') of <code>' +
                                GUI.esc(GUI.basename(data.yaml)) +
                                '</code> and recreates them empty.</p><p ' +
                                'class="muted">Raw inputs and calibration ' +
                                'files are not touched.</p>'})
            .then(function (ok) {
                if (!ok) { return; }
                GUI.startJob('api/pogos/reset', {
                    yaml: P.act.yaml(), confirm: 'RESET',
                    accept_old: P.$('reset-accept-old').checked
                }, GUI.consoles.actions);
                P.act.preview = null;
            });
    };
    if (P.act.preview && P.act.preview.yaml === P.act.yaml()) {
        go(P.act.preview);
    } else { P.act.resetPreview().then(go); }
};

/* ==========================================================================
   Actions > Update demo from yaml (pogos_update_demo)
   ========================================================================== */
P.up = {seq: 0, analysis: null, selected: null};

P.up.open = function () {
    P.$('act-main').style.display = 'none';
    P.$('act-update-demo').style.display = '';
    P.fillYamlSelect('update-demo-yaml');
    P.up.cli();
    window.scrollTo(0, 0);
};

P.up.close = function () {
    P.$('act-update-demo').style.display = 'none';
    P.$('act-main').style.display = '';
};

P.up.browse = function () {
    GUI.pickFile({title: 'Choose a POGOS yaml', any: true,
                  ext: ['.yaml', '.yml'],
                  start: P.path ? P.path + '/yamls' : ''})
        .then(function (path) {
            if (!path) { return; }
            return GUI.get('api/pogos/yaml', {path: path}).then(function (data) {
                if (!P.summaryOf(data.path)) { P.extraYamls.push(data.summary); }
                P.fillYamlSelect('update-demo-yaml');
                P.$('update-demo-yaml').value = data.path;
                P.up.changed();
            });
        }).catch(GUI.fail);
};

P.up.changed = function () {
    P.up.analysis = null;
    P.up.selected = null;
    P.$('update-demo-candidate').disabled = true;
    P.$('update-demo-candidate').innerHTML =
        '<option>Analyse a yaml first</option>';
    P.$('update-demo-proposals').innerHTML = '';
    P.$('update-demo-count').textContent = 'No changes analysed.';
    P.$('update-demo-result').textContent = '';
    P.$('update-demo-apply').disabled = true;
    P.up.cli();
};

P.up.cli = function () {
    var yaml = P.$('update-demo-yaml').value.trim();
    var candidate = P.up.selected;
    var args = ['pogos_update_demo', yaml || '<yaml>'];
    if (candidate) { args.push('--demo=' + candidate.key);
                     args.push('--analyse'); }
    var quote = function (text) {
        return /^[\w@%+=:,.\/-]+$/.test(text) ? text :
            "'" + text.replace(/'/g, "'\"'\"'") + "'";
    };
    GUI.setCli('cli-update-demo', args.map(quote).join(' '));
};

P.up.analyse = function () {
    var yaml = P.$('update-demo-yaml').value.trim();
    if (!yaml) { GUI.toast('Choose a yaml file first', 'bad'); return; }
    var seq = ++P.up.seq;
    P.$('update-demo-note').textContent = 'Ranking registered demos...';
    GUI.post('api/pogos/update_demo_analyse', {yaml: yaml})
        .then(function (result) {
            if (seq !== P.up.seq) { return; }
            P.up.renderCandidates(result.candidates || []);
            P.$('update-demo-note').textContent = (result.candidates || [])
                .length + ' registered demo candidate(s).';
            if (result.candidates && result.candidates.length) {
                P.up.analyseSelected();
            }
        }).catch(GUI.fail);
};

P.up.renderCandidates = function (candidates) {
    var select = P.$('update-demo-candidate');
    select.innerHTML = candidates.map(function (candidate) {
        var reasons = (candidate.reasons || []).join('; ') || 'registered';
        return '<option value="' + GUI.esc(candidate.key) + '" data-mode="' +
            GUI.esc(candidate.instmode) + '">' + GUI.esc(candidate.key) +
            ' - ' + GUI.esc(candidate.object) + ' (score ' +
            candidate.score + ': ' + GUI.esc(reasons) + ')</option>';
    }).join('') || '<option>No matching demos</option>';
    select.disabled = !candidates.length;
    P.up.selected = candidates.length ? candidates[0] : null;
    if (P.up.selected) { select.value = P.up.selected.key; }
    P.up.cli();
};

P.up.analyseSelected = function () {
    var yaml = P.$('update-demo-yaml').value.trim();
    var select = P.$('update-demo-candidate');
    var option = select.options[select.selectedIndex];
    if (!yaml || !option || !option.value) { return; }
    var mode = option.getAttribute('data-mode') || '';
    var seq = ++P.up.seq;
    P.$('update-demo-note').textContent = 'Comparing portable parameters...';
    return GUI.post('api/pogos/update_demo_analyse', {
        yaml: yaml, demo: option.value, instmode: mode})
        .then(function (result) {
            if (seq !== P.up.seq) { return; }
            P.up.analysis = result;
            P.up.selected = result.selected;
            var selected = result.selected || {};
            P.$('update-demo-score').textContent = selected.source || '';
            P.$('update-demo-note').textContent = 'Analysed ' +
                (selected.class_name || option.value) + '.';
            P.up.renderProposals(result.proposals || []);
            P.up.cli();
        }).catch(GUI.fail);
};

P.up.valueHtml = function (value) {
    var text = JSON.stringify(value, null, 2);
    return '<code>' + GUI.esc(text === undefined ? String(value) : text) +
        '</code>';
};

P.up.renderProposals = function (proposals) {
    var body = P.$('update-demo-proposals');
    body.innerHTML = proposals.map(function (item) {
        return '<tr><td><input type="checkbox" data-update-id="' +
            GUI.esc(item.id) + '" onchange="P.up.changeCount()"></td><td>' +
            '<div class="update-demo-key mono">' + GUI.esc(item.key) +
            '</div><div class="small muted">' + GUI.esc(item.description) +
            '</div></td><td><div class="mono">' + GUI.esc(item.method) +
            '</div><span class="pill run">' + GUI.esc(item.step) +
            '</span></td><td class="update-demo-value">' +
            P.up.valueHtml(item.old) + '</td><td class="update-demo-value">' +
            P.up.valueHtml(item.new) + '</td></tr>';
    }).join('') || '<tr><td colspan="5" class="muted">No portable ' +
        'parameter changes are needed.</td></tr>';
    P.$('update-demo-count').textContent = proposals.length + ' proposal(s)';
    P.up.changeCount();
};

P.up.changeIds = function () {
    return Array.prototype.slice.call(document.querySelectorAll(
        '[data-update-id]:checked')).map(function (box) {
            return box.getAttribute('data-update-id');
        });
};

P.up.changeCount = function () {
    var count = P.up.changeIds().length;
    P.$('update-demo-apply').disabled = !count;
    P.$('update-demo-result').textContent = count ?
        count + ' selected change(s), pending confirmation.' :
        'Tick each parameter change to confirm it.';
};

P.up.selectAll = function (on) {
    document.querySelectorAll('[data-update-id]').forEach(function (box) {
        box.checked = on;
    });
    P.up.changeCount();
};

P.up.apply = function () {
    var changes = P.up.changeIds();
    var analysis = P.up.analysis;
    if (!analysis || !analysis.selected || !changes.length) {
        GUI.toast('Select at least one proposed change', 'bad'); return;
    }
    var selected = analysis.selected;
    var rows = changes.map(function (id) {
        var item = (analysis.proposals || []).filter(function (proposal) {
            return proposal.id === id;
        })[0];
        return item ? '<li><code>' + GUI.esc(item.key) + '</code></li>' : '';
    }).join('');
    GUI.confirm('Apply demo changes?', '<p>Update <code>' +
        GUI.esc(selected.source) + '</code> for <b>' + GUI.esc(selected.key) +
        '</b>.</p><ul>' + rows + '</ul><p>Each ticked change is applied as ' +
        'one source edit. Local paths and file definitions are not included.' +
        '</p>', 'Apply ' + changes.length).then(function (ok) {
        if (!ok) { return; }
        P.$('update-demo-apply').disabled = true;
        return GUI.post('api/pogos/update_demo_apply', {
            yaml: analysis.yaml, demo: selected.key,
            instmode: selected.instmode, changes: changes
        }).then(function (result) {
            var outcome = result.outcome || {};
            P.$('update-demo-result').textContent = 'Applied ' +
                (outcome.applied || 0) + ' change(s) to ' +
                (outcome.source || selected.source) + '.';
            GUI.toast('Demo source updated', 'ok');
            P.up.analyseSelected();
        });
    }).catch(GUI.fail);
};

/* ==========================================================================
   Actions > Run all demos page (pogos_run_demos - set up and run every
   demo)
   ========================================================================== */
P.dev = {tasks: null, res: null, seq: 0, timer: null, levels: null};

P.dev.open = function () {
    // the Run all demos page (inside the Actions tab)
    P.$('act-main').style.display = 'none';
    P.$('act-demos').style.display = '';
    window.scrollTo(0, 0);
    P.dev.renderSteps();
    P.dev.coresNote();
    GUI.setCli('cli-alldemos', P.dev.cli());
    if (!P.dev.res) { P.dev.list(); }
};

P.dev.close = function () {
    P.$('act-demos').style.display = 'none';
    P.$('act-main').style.display = '';
};

P.dev.stepLevels = function () {
    // every reduction level and its steps over all instrument modes (level
    // order, then step order) - from the setup choices
    var choices = P.setup.choices;
    if (!choices) { return null; }
    var levels = [];
    choices.instruments.forEach(function (inst) {
        inst.modes.forEach(function (mode) {
            mode.levels.forEach(function (level) {
                var have = levels.filter(function (lvl) {
                    return lvl.name === level.name; })[0];
                if (!have) { have = {name: level.name, steps: []};
                             levels.push(have); }
                level.steps.forEach(function (step) {
                    if (have.steps.indexOf(step.name) < 0) {
                        have.steps.push(step.name); }
                });
            });
        });
    });
    return levels;
};

P.dev.renderSteps = function () {
    // one card per level, a check box per step (all ticked by default)
    var holder = P.$('dev-steps');
    if (P.dev.levels) { return; }
    var levels = P.dev.stepLevels();
    if (!levels) {
        GUI.get('api/pogos/setup_choices').then(function (data) {
            P.setup.choices = P.setup.choices || data;
            P.dev.renderSteps();
        }).catch(GUI.fail);
        return;
    }
    P.dev.levels = levels;
    var off = GUI.recall('dev-steps-off', []);
    holder.innerHTML = levels.map(function (level, lit) {
        return '<div class="dev-level" data-dev-level="' + lit + '"><h4>' +
            GUI.esc(level.name) + '<span class="dev-level-btns">' +
            '<button onclick="P.dev.levelSteps(' + lit + ', true)" ' +
            'title="Tick every ' + GUI.esc(level.name.toLowerCase()) +
            ' step">All</button><button onclick="P.dev.levelSteps(' + lit +
            ', false)" title="No ' + GUI.esc(level.name.toLowerCase()) +
            ' step (skip this level)">None</button></span></h4>' +
            '<div class="dev-level-steps">' +
            level.steps.map(function (step) {
                return '<label class="inline"><input type="checkbox" ' +
                    'data-dev-step="' + GUI.esc(step) + '"' +
                    (off.indexOf(step) >= 0 ? '' : ' checked') +
                    ' onchange="P.dev.changed()"> ' + GUI.esc(step) +
                    '</label>';
            }).join('') + '</div></div>';
    }).join('');
    P.dev.markLevels();
};

P.dev.stepBoxes = function () {
    return Array.prototype.slice.call(
        document.querySelectorAll('#dev-steps [data-dev-step]'));
};

P.dev.levelSteps = function (index, on) {
    // tick / untick every step of one level (None = skip the level)
    document.querySelectorAll('#dev-steps [data-dev-level="' + index +
                              '"] [data-dev-step]')
        .forEach(function (box) { box.checked = on; });
    P.dev.changed();
};

P.dev.markLevels = function () {
    // a level with nothing ticked is shown as skipped
    document.querySelectorAll('#dev-steps [data-dev-level]')
        .forEach(function (card) {
            var any = card.querySelector('[data-dev-step]:checked');
            card.classList.toggle('dev-level-off', !any);
        });
};

P.dev.setCores = function (number) {
    P.$('dev-cores').value = number;
    P.dev.changed();
};

P.dev.coresNote = function () {
    // say plainly what the cores value means (1 = one after another)
    var cores = P.dev.form().cores;
    var note = P.$('dev-cores-note');
    note.textContent = cores === 1 ?
        'One task at a time: every demo runs one after another (slow) - ' +
        'raise this to run several at once.' :
        cores + ' tasks run at the same time; the next starts when one ' +
        'finishes. Each task is one pogos_setup + pogos_run.';
    note.classList.toggle('dev-cores-warn', cores === 1);
};

P.dev.confirmCores = function (value) {
    // the cores box of the confirmation (copied to the options box)
    var cores = Math.max(1, parseInt(value, 10) || 1);
    P.$('dev-cores').value = cores;
    P.dev.coresNote();
    GUI.setCli('cli-alldemos', P.dev.cli());
    var note = P.$('dev-confirm-cores-note');
    if (!note) { return; }
    var ntask = P.dev.confirmRes ? P.dev.confirmRes.nrun : 0;
    note.textContent = cores === 1 ? 'Only ONE task at a time: the ' +
        ntask + ' tasks run one after another. Raise this to run ' +
        'several at once.' : cores + ' of the ' + ntask + ' tasks run at ' +
        'the same time; the next starts when one finishes.';
    note.classList.toggle('dev-cores-warn', cores === 1);
};

P.dev.allSteps = function (on) {
    P.dev.stepBoxes().forEach(function (box) { box.checked = on; });
    P.dev.changed();
};

P.dev.steps = function () {
    // the ticked steps ([] = every step, null = none ticked)
    var boxes = P.dev.stepBoxes();
    var on = boxes.filter(function (box) { return box.checked; })
        .map(function (box) { return box.getAttribute('data-dev-step'); });
    if (boxes.length && on.length === 0) { return null; }
    return on.length === boxes.length ? [] : on;
};

P.dev.form = function () {
    return {path: P.$('dev-path').value.trim(),
            cores: parseInt(P.$('dev-cores').value, 10) || 1,
            only: P.$('dev-only').value, exclude: P.$('dev-exclude').value,
            steps: P.dev.steps() || [],
            full_chains: P.$('dev-full').checked,
            setup_only: P.$('dev-setup-only').checked,
            reset: P.$('dev-reset').checked, all: P.$('dev-all').checked,
            stream_plots: P.$('dev-stream').checked,
            messlocal: P.$('dev-messlocal').checked,
            external_data: P.$('dev-external-data').value.trim()};
};

P.dev.toggleMessy = function () {
    P.$('dev-messlocal-row').style.display =
        P.$('dev-messlocal').checked ? '' : 'none';
    P.dev.changed();
};

P.dev.browseExternal = function () {
    GUI.pickFile({title: 'External demo data directory', any: true,
                  dirs: true}).then(function (path) {
        if (path) {
            P.$('dev-external-data').value = path;
            P.dev.changed();
        }
    });
};

P.dev.cli = function () {
    // the cli equivalent (same arguments as the gui sends)
    var form = P.dev.form();
    var quote = function (text) {
        return /^[\w@%+=:,.\/-]+$/.test(text) ? text :
            "'" + text.replace(/'/g, "'\"'\"'") + "'"; };
    var args = ['pogos_run_demos', quote(form.path || P.path || ''),
                '--cores=' + form.cores];
    ['only', 'exclude'].forEach(function (key) {
        form[key].split(',').forEach(function (item) {
            if (item.trim()) { args.push(quote('--' + key + '=' +
                                               item.trim())); }
        });
    });
    if (form.steps.length) { args.push(quote('--steps=' +
                                             form.steps.join(','))); }
    if (form.full_chains) { args.push('--full_chains'); }
    if (form.setup_only) { args.push('--setup_only'); }
    if (form.reset) { args.push('--reset'); }
    if (form.all) { args.push('--all'); }
    if (form.messlocal && form.external_data) {
        args.push(quote('--demolocal=' + form.external_data));
    }
    if (form.stream_plots) {
        args.push('--stream_dir=' + quote((P.path || '') +
                                          '/pogos_gui/plot_stream'));
    }
    return args.join(' ');
};

P.dev.changed = function (typing) {
    // re-list (the demos are cached by the server, so this is quick) -
    // typing waits for a pause
    if (P.dev.levels) {
        GUI.store('dev-steps-off', P.dev.stepBoxes().filter(function (box) {
            return !box.checked; }).map(function (box) {
            return box.getAttribute('data-dev-step'); }));
    }
    P.dev.markLevels();
    P.dev.coresNote();
    GUI.setCli('cli-alldemos', P.dev.cli());
    clearTimeout(P.dev.timer);
    P.dev.timer = setTimeout(function () { P.dev.list(); },
                             typing ? 600 : 50);
};

P.dev.list = function (refresh) {
    // the tasks this run would try (refresh: find the demos again)
    if (!P.path) { GUI.toast('Set the POGOS path first', 'bad');
                   return Promise.resolve(null); }
    var note = P.$('dev-list-note');
    if (P.dev.steps() === null) {
        P.dev.res = {tasks: [], nrun: 0, path: P.dev.form().path || P.path,
                     include_all: false};
        P.dev.renderList();
        note.textContent = 'No reduction step ticked.';
        return Promise.resolve(P.dev.res);
    }
    var seq = ++P.dev.seq;
    var slow = !P.dev.res || !!refresh;
    note.textContent = slow ? 'Finding the demos...' : 'Updating...';
    P.dev.loading(seq, slow);
    return GUI.post('api/pogos/alldemos_list',
                    {form: P.dev.form(), refresh: !!refresh})
        .then(function (res) {
            if (seq !== P.dev.seq) { return null; }
            P.dev.loading(null);
            if (res.success === false || res.error) {
                note.textContent = res.message || res.error;
                return null;
            }
            P.dev.res = res;
            P.dev.tasks = res.tasks;
            P.dev.renderList();
            return res;
        }).catch(function (error) {
            if (seq === P.dev.seq) { note.textContent = '';
                                     P.dev.loading(null); }
            GUI.fail(error);
            return null;
        });
};

P.dev.loading = function (seq, slow) {
    // a loading row in the table (after 0.4 s, so quick updates do not
    // flash) with the time so far; seq null = done. The Run button waits.
    clearInterval(P.dev.loadTimer);
    clearTimeout(P.dev.loadDelay);
    var button = P.$('dev-run-btn');
    button.disabled = seq !== null;
    if (seq === null) { return; }
    var start = Date.now();
    var show = function () {
        if (seq !== P.dev.seq) { return; }
        var secs = Math.round((Date.now() - start) / 1000);
        var html = '<tr class="dev-loading"><td colspan="20"><span ' +
            'class="dev-spinner"></span> ' + (slow ? 'Finding every ' +
            'demo and reduction step combination (pogos_run_demos ' +
            '--list, about 20 s the first time)' : 'Updating the list') +
            '... <span class="muted">' + secs + ' s</span></td></tr>';
        var body = P.$('dev-list');
        var row = body.querySelector('tr.dev-loading');
        if (row) { row.outerHTML = html; }
        else { body.insertAdjacentHTML('afterbegin', html); }
        body.classList.add('dev-busy');
        P.$('dev-run-note').textContent = 'Waiting for the list of ' +
            'demos...';
    };
    P.dev.loadDelay = setTimeout(function () {
        show();
        P.dev.loadTimer = setInterval(show, 1000);
    }, 400);
};

P.dev.renderList = function () {
    // the table of demo tasks (one row per demo x step combination)
    var res = P.dev.res;
    var body = P.$('dev-list');
    body.classList.remove('dev-busy');
    if (!res) { body.innerHTML = ''; return; }
    var levels = (P.dev.levels || []).map(function (lvl) {
        return lvl.name; });
    res.tasks.forEach(function (task) {
        Object.keys(task.selection || {}).forEach(function (level) {
            if (levels.indexOf(level) < 0) { levels.push(level); }
        });
    });
    P.$('dev-table').querySelector('thead').innerHTML = '<tr><th>#</th>' +
        '<th>Demo</th><th>Instrument mode</th>' + levels.map(function (lvl) {
            return '<th>' + GUI.esc(lvl) + '</th>'; }).join('') +
        '<th>Runs</th></tr>';
    var filter = P.$('dev-filter').value.trim().toLowerCase();
    var number = 0;
    var shown = 0;
    var nbad = 0;
    var rows = res.tasks.map(function (task) {
        var runs = task.runnable || res.include_all;
        var index = runs ? ++number : null;
        if (!task.runnable) { nbad++; }
        var text = [task.name, task.title, task.instmode, task.demo]
            .concat(task.steps).join(' ').toLowerCase();
        if (filter && text.indexOf(filter) < 0) { return ''; }
        shown++;
        var state = task.runnable ? '<span class="pill ok">yes</span>' :
            res.include_all ? '<span class="pill warn">tried (no ' +
            'inputs)</span>' : '<span class="pill bad">no: no inputs' +
            '</span>';
        if (!task.runnable) {
            state += '<div class="small muted dev-problems">' +
                task.problems.map(GUI.esc).join('<br>') + '</div>';
        }
        return '<tr class="' + (runs ? '' : 'dev-skip') + '"><td>' +
            (index === null ? '&ndash;' : index) + '</td><td><div ' +
            'class="dev-title">' + GUI.esc(task.title || task.demo) +
            '</div><div class="small muted mono">' + GUI.esc(task.name) +
            '</div></td><td class="small">' + GUI.esc(task.instmode) +
            '</td>' + levels.map(function (lvl) {
                var steps = (task.selection || {})[lvl] || [];
                return '<td>' + (steps.length ? steps.map(function (step) {
                    return '<span class="pill run">' + GUI.esc(step) +
                        '</span>'; }).join(' ') : '<span class="muted">' +
                    '&ndash;</span>') + '</td>';
            }).join('') + '<td>' + state + '</td></tr>';
    }).join('');
    body.innerHTML = rows || '<tr><td colspan="' + (levels.length + 4) +
        '" class="muted">No demos match the selection.</td></tr>';
    var summary = res.nrun + ' task(s) to run (' + res.tasks.length +
        ' found, ' + nbad + ' without input files' + (nbad ?
        (res.include_all ? ' - tried anyway' : ' - not run') : '') + ')';
    P.$('dev-list-note').textContent = summary + (filter ? ' - ' + shown +
        ' shown' : '') + ' in ' + res.path;
    var cores = P.dev.form().cores;
    P.$('dev-run-note').textContent = summary + ' - ' + (cores === 1 ?
        '1 at a time (one after another)' : cores + ' at a time') + '.';
};

P.dev.run = function () {
    if (!P.path) { GUI.toast('Set the POGOS path first', 'bad'); return; }
    var form = P.dev.form();
    var go = function (res) {
        if (!res) { return; }
        if (!res.nrun) { GUI.toast('No runnable demos match', 'bad');
                         return; }
        var nbad = res.tasks.length - res.nrun;
        P.dev.confirmRes = res;
        setTimeout(function () { P.dev.confirmCores(form.cores); }, 0);
        GUI.confirmTyped({
            title: 'Run all demos', word: 'ALLDEMOS', label: 'Run all demos',
            html: '<p>This sets up and runs <b>' + res.nrun +
                ' demo tasks</b> in <code>' + GUI.esc(res.path) +
                '</code>.</p>' +
                // the cores (kept in sync with the options box)
                '<div class="dev-cores-box"><label class="dev-cores-label" ' +
                'for="dev-confirm-cores">Tasks at once</label>' +
                '<input id="dev-confirm-cores" type="number" min="1" ' +
                'value="' + form.cores + '" oninput="P.dev.confirmCores(' +
                'this.value)"><span id="dev-confirm-cores-note" class="' +
                'small dev-cores-note"></span></div>' +
                (form.steps.length ? '<p>Steps: ' + form.steps.map(
                    GUI.esc).join(', ') + '</p>' : '') +
                (form.full_chains ? '<p>Full chains only.</p>' : '') +
                (nbad ? '<p>' + nbad + ' demo(s) without input files are ' +
                'not run (see the table).</p>' : '') + '<p>It can take ' +
                'many hours, downloads every demo input that is not ' +
                'cached yet and overwrites the yaml files of these demos ' +
                'in that path.</p>' +
                '<p class="muted">Progress: the Status tab (every task ' +
                'is listed, pending until it starts) and the console ' +
                'below.</p>' +
                // the plot choice (kept in sync with the options)
                '<p><label class="inline"><input type="checkbox" ' +
                'id="dev-confirm-stream"' +
                (P.$('dev-stream').checked ? ' checked' : '') +
                ' onchange="P.$(\'dev-stream\').checked = this.checked;' +
                ' GUI.setCli(\'cli-alldemos\', P.dev.cli())"> <b>Stream ' +
                'plots</b> of every run to the Plots / Status tabs ' +
                '(untick: no plots)</label></p>'
        }).then(function (ok) {
            if (!ok) { return; }
            // the form as confirmed (the cores / plots may have changed)
            form = P.dev.form();
            GUI.startJob('api/pogos/alldemos', {form: form,
                                                confirm: 'alldemos'},
                         GUI.consoles.developer);
        });
    };
    if (P.dev.steps() === null) {
        GUI.toast('Tick at least one reduction step', 'bad'); return; }
    // always list again first (the run uses exactly what is confirmed)
    clearTimeout(P.dev.timer);
    P.dev.list().then(go);
};

/* ==========================================================================
   Status (pogos_run progress)
   ========================================================================== */
P.status = {runs: [], run: null, current: null, checked: {}, loading: false,
            open: {}, figs: {stream: null, list: []}};

// the log viewer also follows run logs ("run:{run id}")
P.baseLogUrl = GUI.logUrl;
GUI.logUrl = function (tab) {
    if (tab.id.indexOf('run:') === 0) {
        return 'api/pogos/run_log?id=' + encodeURIComponent(tab.id.substring(4)) +
            '&offset=' + tab.offset;
    }
    return P.baseLogUrl(tab);
};

P.status.init = function () {
    GUI.onTab('status', P.status.refresh);
    setInterval(function () {
        if (GUI.currentTab === 'status' && !document.hidden) {
            P.status.refresh();
        }
    }, 3000);
    P.$('status-all').onclick = function () {
        var on = this.checked;
        P.status.visible().forEach(function (run) {
            P.status.checked[run.id] = on; });
        P.status.renderRuns();
    };
};

P.status.refresh = function () {
    if (!P.path || P.status.loading) { return; }
    P.status.loading = true;
    var done = function () { P.status.loading = false; };
    if (P.status.current) {
        GUI.get('api/pogos/run', {id: P.status.current}).then(function (run) {
            P.status.run = run;
            // the streamed figures (for the Plots buttons of every step)
            return P.status.loadFigs(run).then(function () {
                done();
                P.status.renderRun();
            });
        }).catch(function (err) { done(); P.status.back(); GUI.fail(err); });
        return;
    }
    GUI.get('api/pogos/runs').then(function (data) {
        done();
        P.status.runs = data.runs;
        P.status.renderRuns();
    }).catch(function () { done(); });
};

P.status.duration = function (start, end) {
    // "3 min 20 s" from two unix times (end = now if running)
    if (!start) { return ''; }
    var sec = Math.max(0, (end || Date.now() / 1000) - start);
    if (sec < 60) { return Math.round(sec) + ' s'; }
    if (sec < 3600) { return Math.floor(sec / 60) + ' min ' +
                      Math.round(sec % 60) + ' s'; }
    return Math.floor(sec / 3600) + ' h ' + Math.round((sec % 3600) / 60) +
        ' min';
};

P.status.bar = function (done, total, detail) {
    // a small progress bar (done / total) with a detail text
    if (!total) {
        return detail ? '<span class="muted small">' + GUI.esc(detail) +
            '</span>' : '';
    }
    var pct = Math.max(0, Math.min(100, Math.round(100 * (done || 0) /
                                                   total)));
    return '<div class="pbar"><div class="pbar-fill" style="width:' + pct +
        '%"></div><span class="pbar-text">' + (done || 0) + ' / ' + total +
        '</span></div>' + (detail ? '<div class="muted small">' +
        GUI.esc(detail) + '</div>' : '');
};

// the run states of the summary buttons (always shown / only if any)
P.status.STATES = ['pending', 'running', 'complete', 'failed', 'stopped'];
P.status.EXTRA_STATES = ['lost', 'not run', 'unknown'];
// the state picked in the summary ('' = all)
P.status.state = '';

P.status.visible = function (ignoreState) {
    // the runs that pass the state, active-only, flavour and text filters
    //   (ignoreState: not the state / active-only ones - summary counts)
    var active = P.$('status-active-only').checked;
    var flavour = P.$('status-flavour').value;
    var words = P.$('status-filter').value.toLowerCase().split(/\s+/)
        .filter(function (w) { return w; });
    return P.status.runs.filter(function (run) {
        if (!ignoreState && P.status.state &&
                run.status !== P.status.state) {
            return false;
        }
        if (!ignoreState && active && run.status !== 'running' &&
                run.status !== 'unknown') {
            return false;
        }
        if (flavour && (run.flavours || []).indexOf(flavour) < 0) {
            return false;
        }
        if (words.length === 0) { return true; }
        var text = [run.status, run.yaml_name, run.project, run.instmode,
                    run.current, run.error, run.host, run.slurm_job,
                    (run.flavours || []).join(' '), GUI.fmtTime(run.started)]
            .join(' ').toLowerCase();
        return words.every(function (w) { return text.indexOf(w) >= 0; });
    });
};

P.status.fillFlavours = function () {
    // the flavour dropdown: every flavour seen in the runs (keeps the pick)
    var sel = P.$('status-flavour');
    var seen = {};
    P.status.runs.forEach(function (run) {
        (run.flavours || []).forEach(function (f) { seen[f] = true; });
    });
    var cur = sel.value;
    if (cur) { seen[cur] = true; }
    var names = Object.keys(seen).sort();
    var key = names.join('|');
    if (sel.getAttribute('data-key') === key) { return; }
    sel.setAttribute('data-key', key);
    sel.innerHTML = '<option value="">All flavours</option>' +
        names.map(function (f) {
            return '<option value="' + GUI.esc(f) + '">' + GUI.esc(f) +
                '</option>'; }).join('');
    sel.value = cur;
};

P.status.renderSummary = function () {
    // count buttons per run state (shared aperocore GUI.summary, as in
    //   apero_queue) of the runs passing the flavour / text filters - a
    //   click shows only that state, a second click (or ALL) every run
    var runs = P.status.visible(true);
    var counts = {};
    runs.forEach(function (run) {
        counts[run.status] = (counts[run.status] || 0) + 1; });
    var states = ['all'].concat(P.status.STATES).concat(
        P.status.EXTRA_STATES.filter(function (st) { return counts[st]; }));
    GUI.summary('status-summary', [{label: 'Runs', states: states,
                                    counts: counts, total: runs.length,
                                    unit: 'run'}],
                {active: P.status.state || 'all',
                 onPick: function (state) {
                     P.status.state = (state === 'all' ||
                                       state === P.status.state) ? '' : state;
                     P.status.renderRuns();
                 }});
};

P.status.renderRuns = function () {
    P.$('status-runs-view').style.display = '';
    P.$('status-run-view').style.display = 'none';
    var body = P.$('status-runs');
    P.status.fillFlavours();
    P.status.renderSummary();
    var runs = P.status.visible();
    var nrun = P.status.runs.filter(function (r) {
        return r.status === 'running'; }).length;
    P.$('status-note').textContent = P.status.runs.length + ' run(s), ' +
        nrun + ' running' + (runs.length < P.status.runs.length ? ', ' +
        runs.length + ' shown' : '');
    if (runs.length === 0 && P.status.runs.length > 0) {
        body.innerHTML = '<tr><td colspan="11" class="muted">No runs ' +
            'match the filters.</td></tr>';
        return;
    }
    if (runs.length === 0) {
        body.innerHTML = '<tr><td colspan="11" class="muted">No runs ' +
            'recorded yet - start one on the Run tab (runs from a ' +
            'terminal or batch job appear here too).</td></tr>';
        return;
    }
    body.innerHTML = runs.map(function (run) {
        return '<tr class="clickable" data-id="' + GUI.esc(run.id) + '">' +
            '<td><input type="checkbox"' + (P.status.checked[run.id] ?
            ' checked' : '') + '></td><td><span class="badge ' +
            GUI.esc(run.status) + '">' + GUI.esc(run.status) + '</span></td>' +
            '<td class="nowrap small">' + GUI.fmtTime(run.started) + '</td>' +
            '<td class="mono small">' + GUI.esc(run.yaml_name) + '</td>' +
            '<td class="small">' + GUI.esc(run.project) + '</td>' +
            '<td class="small">' + GUI.esc(run.instmode) + '</td>' +
            '<td style="min-width:120px">' + P.status.bar(run.ndone,
            run.nstages, 'stages') + '</td><td class="small">' +
            GUI.esc(run.current || (run.error ? run.error : '')) +
            '</td><td class="nowrap small">' + P.status.duration(
                run.started, run.ended) + '</td><td class="small">' +
            GUI.esc(run.slurm_job ? 'slurm ' + run.slurm_job :
                    run.host + ' pid ' + run.pid) + '</td>' +
            P.status.runActionsHtml(run) + '</tr>';
    }).join('');
    body.querySelectorAll('tr').forEach(function (tr) {
        var id = tr.getAttribute('data-id');
        tr.querySelector('input').onclick = function (ev) {
            ev.stopPropagation();
            P.status.checked[id] = this.checked;
        };
        var action = tr.querySelector('.status-run-action');
        if (action) {
            action.onclick = function (ev) { ev.stopPropagation(); };
            action.onchange = function () {
                P.status.runAction(id, this.value, this);
            };
        }
        tr.onclick = function () { P.status.show(id); };
    });
};

P.status.runActionsHtml = function (run) {
    var active = ['running', 'pending', 'unknown'].indexOf(run.status) >= 0;
    var options = [];
    if (run.yaml && (!active || (run.controllable && !run.kind))) {
        options.push('<option value="restart">Restart once' +
                     (P.run.batchOnly() ? ' (batch)' : '') + '</option>');
    }
    if (active && run.controllable && !run.kind) {
        options.push('<option value="stop">Stop</option>');
    }
    if (!active) {
        options.push('<option value="remove">Remove from list</option>');
    }
    if (!options.length) {
        return '<td class="row-actions"><span class="muted small">' +
            'Not controllable</span></td>';
    }
    return '<td class="row-actions"><select class="status-run-action" ' +
        'aria-label="Actions for ' + GUI.esc(run.yaml_name) + '">' +
        '<option value="">Actions...</option>' + options.join('') +
        '</select></td>';
};

P.status.runAction = function (id, action, select) {
    if (!action) { return; }
    var run = P.status.runs.filter(function (item) {
        return item.id === id;
    })[0];
    if (!run) { return; }
    var batch = action === 'restart' && P.run.batchOnly();
    var title = action === 'stop' ? 'Stop run' :
        (action === 'remove' ? 'Remove run record' :
         (batch ? 'Restart once via batch' : 'Restart once'));
    var verb = action === 'stop' ? 'Stop' :
        (action === 'remove' ? 'Remove' : 'Restart');
    var html = verb + ' <b>' + GUI.esc(run.yaml_name) + '</b>' +
        (action === 'restart' ? ' as one run' +
         (batch ? ' submitted to Slurm' : ' on this machine') : '') + '?';
    if (action === 'remove') {
        html += ' Project outputs are not deleted.';
    }
    GUI.confirm(title, html, verb).then(function (ok) {
        if (!ok) { select.value = ''; return; }
        GUI.post('api/pogos/run_action', {id: id, action: action,
                                         batch_only: batch})
            .then(function (res) {
                GUI.toast(res.message, 'ok', 7000);
                if (action === 'restart' && !batch) {
                    GUI.consoles.run.focus();
                }
                P.status.checked[id] = false;
                P.status.refresh();
                GUI.refreshState();
            }).catch(function (err) {
                select.value = '';
                GUI.fail(err);
            });
    });
};

P.status.show = function (id) {
    P.status.current = id;
    P.status.open = {};
    P.status.run = null;
    P.status.figs = {stream: null, list: []};
    P.$('status-runs-view').style.display = 'none';
    P.$('status-run-view').style.display = '';
    P.$('status-steps').innerHTML = '<tr><td colspan="7" class="muted">' +
        'Loading...</td></tr>';
    P.status.refresh();
};

P.status.back = function () {
    P.status.current = null;
    P.status.run = null;
    P.status.refresh();
};

P.status.openLog = function (search) {
    // open the run log (optionally at a step marker)
    var run = P.status.run;
    GUI.openLog('run:' + run.id, {label: 'run: ' + run.yaml_name,
                                  subtitle: run.project,
                                  search: search || null});
};

P.status.nodeKey = function (stage, path) {
    // a stable key of a tree row (for the expand / collapse state)
    return stage.level + '|' + stage.flavour + '|' + path.join('␟');
};

P.status.isOpen = function (stage, node) {
    // rows are open unless the user closed them; finished branches start
    //   closed (the running path and pending steps stay visible)
    var key = P.status.nodeKey(stage, node.path || []);
    if (P.status.open[key] !== undefined) { return P.status.open[key]; }
    return ['complete', 'not run'].indexOf(node.status) < 0;
};

P.status.stepProgress = function (node) {
    // the progress cell: reported done / total, else the finished leaf
    //   steps below it
    if (node.total || node.done !== null && node.done !== undefined) {
        return P.status.bar(node.done, node.total, node.detail);
    }
    if (node.leaves_total) {
        return P.status.bar(node.leaves_done, node.leaves_total, null);
    }
    // only a detail text (e.g. which file is being downloaded)
    if (node.detail && node.status === 'running') {
        return P.status.bar(null, null, node.detail);
    }
    return '';
};

P.status.treeRows = function (stage, nodes, depth, rows) {
    // one row per step (children indented below their parent)
    nodes.forEach(function (node) {
        var hasKids = node.children && node.children.length > 0;
        var open = hasKids && P.status.isOpen(stage, node);
        var key = P.status.nodeKey(stage, node.path);
        var marker = 'POGOS PROGRESS | ' + stage.level + ' | ' +
            stage.flavour + ' | ' + node.path.join(' / ');
        var started = node.status !== 'pending' && node.status !== 'not run';
        P.status.rowNodes.push({stage: stage, node: node, marker: started ?
                                marker : null});
        rows.push('<tr class="status-row st-step ' + GUI.esc(node.status) +
            '"><td><span class="st-name" ' +
            'style="padding-left:' + (depth * 20 + 6) + 'px">' + (hasKids ?
            '<span class="st-toggle" data-key="' + GUI.esc(key) + '">' +
            (open ? '&#9662;' : '&#9656;') + '</span>' : '<span ' +
            'class="st-toggle-space"></span>') + (node.item ? '<span ' +
            'class="st-item">' + GUI.esc(node.name) + '</span>' :
            GUI.esc(node.name)) + (node.loop ? ' <span class="muted ' +
            'small">(' + (node.children.length ? node.children.length +
            ' item(s)' : 'items not known yet') + ')</span>' : '') +
            (node.error ? '<div class="small st-error">' +
             GUI.esc(node.error) + '</div>' : '') + '</span></td>' +
            '<td class="nowrap small">' + GUI.fmtTime(node.started) +
            '</td><td class="nowrap small">' + (node.started ?
            P.status.duration(node.started, node.ended) : '') + '</td>' +
            '<td><span class="badge ' + GUI.esc(node.status) + '">' +
            GUI.esc(node.status) + '</span></td><td style="min-width:180px">' +
            P.status.stepProgress(node) + '</td>' + P.status.actionsCell(
                P.status.rowNodes.length - 1, started, node) + '</tr>');
        if (open) { P.status.treeRows(stage, node.children, depth + 1, rows); }
    });
};

P.status.renderRun = function () {
    var run = P.status.run;
    if (!run) { return; }
    var head = P.$('status-run-head');
    head.innerHTML = '<div class="status-head-row"><button ' +
        'id="status-back">&larr; All runs</button><span class="badge ' +
        GUI.esc(run.status) + '">' + GUI.esc(run.status) + '</span><b ' +
        'class="mono">' + GUI.esc(run.yaml_name) + '</b><span ' +
        'class="muted small">' + GUI.esc(run.project) + ' &middot; ' +
        GUI.esc(run.instmode) + ' &middot; started ' +
        GUI.fmtTime(run.started) + ' &middot; ' +
        P.status.duration(run.started, run.ended) + ' &middot; ' +
        GUI.esc(run.slurm_job ? 'slurm ' + run.slurm_job : run.host +
                ' pid ' + run.pid) + '</span><span class="grow"></span>' +
        '<button id="status-expand">Expand all</button><button ' +
        'id="status-collapse">Collapse finished</button><button ' +
        'id="status-log"' + (run.log ? '' : ' disabled title="no ' +
        'log recorded (run started outside the gui)"') + '>Open log' +
        '</button>' + (run.plot_stream ? '<button id="status-plots">' +
        'Streamed plots</button>' : '') + '</div>' + (run.error ?
        '<div class="notice bad">' + GUI.esc(run.error) + '</div>' : '') +
        (run.current ? '<div class="small st-now">Now: <b>' +
         GUI.esc(run.current) + '</b></div>' : '');
    P.$('status-back').onclick = P.status.back;
    P.$('status-log').onclick = function () { P.status.openLog(null); };
    P.$('status-expand').onclick = function () { P.status.setAll(true); };
    P.$('status-collapse').onclick = function () {
        P.status.open = {};
        P.status.renderRun();
    };
    if (P.$('status-plots')) {
        P.$('status-plots').onclick = function () {
            P.stream.show(GUI.basename(run.plot_stream));
        };
    }
    var rows = [];
    var lastLevel = null;
    // the stage / step of every row (for the row buttons)
    P.status.rowNodes = [];
    run.steps.forEach(function (stage) {
        // a band per reduction level, a header row per flavour
        if (stage.level !== lastLevel) {
            rows.push('<tr class="st-level-row"><td colspan="6">' +
                      GUI.esc(stage.level) + '</td></tr>');
            lastLevel = stage.level;
        }
        P.status.rowNodes.push({stage: stage, node: null, marker:
            stage.started ? 'POGOS PROGRESS | ' + stage.level + ' | ' +
            stage.flavour + ' | start' : null});
        var stageRow = P.status.rowNodes.length - 1;
        var blocked = stage.status === 'not run' && stage.rerun &&
            stage.rerun.reason;
        rows.push('<tr class="status-row st-flavour-row ' +
            GUI.esc(stage.status) + '"><td><b>' +
            GUI.esc(stage.flavour) + '</b>' + (stage.error ? '<div ' +
            'class="small st-error">' + GUI.esc(stage.error) + '</div>' :
            '') + (blocked ? '<div class="small st-error">' +
            GUI.esc(stage.rerun.reason) + '</div>' : '') +
            (stage.children.length ? '' : ' <span class="muted ' +
            'small">' + (stage.status === 'pending' &&
            run.status === 'running' ? '(its steps are listed once the ' +
            'preamble has planned them)' : '(no steps declared for this ' +
            'flavour)') + '</span>') +
            '</td><td class="nowrap small">' + GUI.fmtTime(stage.started) +
            '</td><td class="nowrap small">' + (stage.started ?
            P.status.duration(stage.started, stage.ended) : '') + '</td>' +
            '<td><span class="badge ' + GUI.esc(stage.status) + '">' +
            GUI.esc(stage.status) + '</span></td><td style="min-width:' +
            '180px">' + (stage.leaves_total ? P.status.bar(
                stage.leaves_done, stage.leaves_total, null) : '') +
            '</td>' + P.status.actionsCell(stageRow, !!stage.started, null) +
            '</tr>');
        P.status.treeRows(stage, stage.children, 1, rows);
    });
    var body = P.$('status-steps');
    body.innerHTML = rows.join('') || '<tr><td colspan="6" ' +
        'class="muted">No stages planned.</td></tr>';
    body.querySelectorAll('.st-toggle').forEach(function (el) {
        el.onclick = function (ev) {
            ev.stopPropagation();
            var key = el.getAttribute('data-key');
            var open = el.innerHTML.charCodeAt(0) === 9662;
            P.status.open[key] = !open;
            P.status.renderRun();
        };
    });
    body.querySelectorAll('[data-row-act]').forEach(function (btn) {
        btn.onclick = function (ev) {
            ev.stopPropagation();
            var row = P.status.rowNodes[Number(btn.getAttribute('data-row'))];
            var act = btn.getAttribute('data-row-act');
            if (act === 'log') {
                if (!run.log) {
                    GUI.toast('No log recorded for this run', 'bad');
                    return;
                }
                P.status.openLog(row.marker);
            } else if (act === 'code') {
                P.status.showCode(row.stage, row.node);
            } else if (act === 'doc') {
                P.status.showDoc(row.stage, row.node);
            } else if (act === 'plots') {
                P.status.showPlots(row.stage, row.node);
            } else if (act === 'rerun' || act === 'rerun_from') {
                P.status.rerunStage(row.stage, act);
            }
        };
    });
};

P.status.actionsCell = function (index, started, node) {
    // the Log / Code / Doc buttons of one row (only those that apply)
    var btn = function (act, label, title) {
        return '<button class="small" data-row-act="' + act + '" ' +
            'data-row="' + index + '" title="' + GUI.esc(title) + '">' +
            label + '</button>';
    };
    // a missing button keeps its slot (the columns stay aligned)
    var none = function (label) {
        return '<button class="small st-slot" disabled>' + label +
            '</button>';
    };
    var row = P.status.rowNodes[index];
    var rerun = '';
    if (!node && row && row.stage && row.stage.rerun) {
        var enabled = row.stage.rerun.available;
        var reason = row.stage.rerun.reason || 'Run this flavour only';
        rerun = '<button class="small" data-row-act="rerun" data-row="' +
            index + '"' + (enabled ? '' : ' disabled') + ' title="' +
            GUI.esc(enabled ? reason : reason) + '">Run this</button>' +
            '<button class="small" data-row-act="rerun_from" data-row="' +
            index + '"' + (enabled ? '' : ' disabled') + ' title="' +
            GUI.esc(enabled ? 'Run this and following planned flavours' :
                     reason) + '">From here</button>';
    }
    var html = (started ? btn('log', 'Log', 'Open the log at this step') :
                none('Log')) +
        (node && (node.src_file || node.func) ?
         btn('code', 'Code', 'The code of this step') : none('Code')) +
        (node && (node.desc || node.func) ?
         btn('doc', 'Doc', 'What this step does') : none('Doc')) +
        P.status.plotsButton(index) + rerun;
    return '<td class="st-actions nowrap">' + html + '</td>';
};

P.status.rerunStage = function (stage, action) {
    var run = P.status.run;
    var fromHere = action === 'rerun_from';
    var batch = P.run.batchOnly();
    var scope = fromHere ? ' and every following planned flavour' : '';
    var title = 'Run flavour' + (batch ? ' via batch' : '');
    var body = 'Run <b>' + GUI.esc(stage.level) + ' / ' +
        GUI.esc(stage.flavour) + '</b>' + scope + '?<br><span class="muted">' +
        'Earlier flavours are not rerun. The project paths and edited yaml ' +
        'remain unchanged, and the existing run record is updated.</span>';
    GUI.confirm(title, body, 'Run').then(function (ok) {
        if (!ok) { return; }
        GUI.post('api/pogos/run_action', {
            id: run.id, action: action, level: stage.level,
            flavour: stage.flavour, batch_only: batch
        }).then(function (res) {
            GUI.toast(res.message, 'ok', 7000);
            if (!batch) { GUI.consoles.run.focus(); }
            P.status.refresh();
            GUI.refreshState();
        }).catch(GUI.fail);
    });
};

/* ---- the figures of a step (Plots buttons) ---- */
P.status.loadFigs = function (run) {
    // fetch the figures this run streamed (only the new ones)
    var figs = P.status.figs;
    var name = run.plot_stream ? GUI.basename(run.plot_stream) : null;
    if (name !== figs.stream) {
        P.status.figs = figs = {stream: name, list: []};
    }
    if (!name) { return Promise.resolve(); }
    return GUI.get('api/pogos/stream', {name: name, since: figs.list.length})
        .then(function (res) {
            if (res.name === P.status.figs.stream) {
                P.status.figs.list = P.status.figs.list.concat(res.figures);
            }
        }).catch(function () { return null; });
};

P.status.figsOf = function (stage, node) {
    // the figures shown inside a stage (node null) or a step and the
    //   steps below it (the figure's step path starts with the node path)
    var path = node ? node.path : [];
    return P.status.figs.list.filter(function (fig) {
        var step = fig.step;
        if (!fig.path || !step || step.level !== stage.level ||
            step.flavour !== stage.flavour) { return false; }
        var fpath = step.path || [];
        if (fpath.length < path.length) { return false; }
        for (var i = 0; i < path.length; i++) {
            if (String(fpath[i]) !== String(path[i])) { return false; }
        }
        return true;
    });
};

P.status.plotsButton = function (index) {
    // Plots: active with figures; light grey while they may still come
    //   (pending / running); dark grey once the step ended without any
    var row = P.status.rowNodes[index];
    var run = P.status.run;
    if (!row || !run) { return ''; }
    var count = P.status.figsOf(row.stage, row.node).length;
    if (count > 0) {
        return '<button class="small st-plots" data-row-act="plots" ' +
            'data-row="' + index + '" title="The ' + count + ' figure(s) ' +
            'shown in this ' + (row.node ? 'step' : 'stage') + '">Plots (' +
            count + ')</button>';
    }
    var item = row.node || row.stage;
    var open = run.status === 'running' &&
        ['pending', 'running'].indexOf(item.status) >= 0;
    var title = !run.plot_stream ? 'Figures were not streamed (the run ' +
        'was not started from the gui)' : open ? 'No figures yet - ' +
        'they appear here as this step shows them' : 'No figures were ' +
        'shown in this ' + (row.node ? 'step' : 'stage');
    return '<button class="small st-plots ' + (open && run.plot_stream ?
        'st-plots-wait' : 'st-plots-none') + '" disabled title="' +
        GUI.esc(title) + '">Plots</button>';
};

P.status.showPlots = function (stage, node) {
    // an overlay with the figures of a stage / step (click: full size,
    //   zoom / pan for interactive figures)
    var figures = P.status.figsOf(stage, node);
    var label = [stage.level, stage.flavour].concat(node ? node.path : [])
        .join(' / ');
    var items = figures.map(P.stream.lbItem);
    var body = '<div class="plots-gallery small st-plots-gallery">' +
        figures.map(function (fig, index) {
            var where = (fig.step && fig.step.path || []).slice(
                node ? node.path.length : 0).join(' / ');
            return '<div class="plot-card" data-index="' + index + '"><img ' +
                'loading="lazy" src="' + GUI.rawUrl(fig.path) + '" alt="">' +
                '<div class="pc-title">' + GUI.esc(fig.title || fig.file) +
                '</div>' + (where ? '<div class="pc-name">' +
                GUI.esc(where) + '</div>' : '') + '<div class="pc-meta">#' +
                (fig.number || '') + ' &middot; ' + GUI.fmtTime(fig.time) +
                (fig.figure ? ' &middot; zoom / pan' : '') + '</div></div>';
        }).join('') + '</div>';
    var dlg = GUI.dialog({id: 'status-plots-dlg', wide: true,
                          title: 'Plots: ' + label, body: body});
    dlg.querySelectorAll('.plot-card').forEach(function (card) {
        card.onclick = function () {
            GUI.lightbox(items, Number(card.getAttribute('data-index')));
        };
    });
};

P.status.codeHtml = function (data, mark) {
    // numbered source lines (mark: the line to highlight)
    if (data.error) {
        return '<div class="notice warn small">' + GUI.esc(data.error) +
            '</div>';
    }
    return '<div class="code-path mono small">' + GUI.esc(data.file) + ':' +
        data.line + ' <button class="small" data-copy="' +
        GUI.esc(data.file + ':' + data.line) + '">Copy</button></div>' +
        '<pre class="code-view">' + data.lines.map(function (pair) {
            return '<span class="code-line' + (pair[0] === mark ?
                ' mark' : '') + '"><span class="code-no">' + pair[0] +
                '</span>' + P.status.pyHtml(pair[1]) + '</span>';
        }).join('') + '</pre>';
};

P.status.pyHtml = function (text) {
    // a light python highlight: comments, strings and keywords
    var out = '';
    var rest = text;
    var re = /(#.*$)|('''|"""|'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")|\b(def|class|return|if|elif|else|for|while|in|not|and|or|import|from|as|with|try|except|finally|raise|yield|lambda|None|True|False|self)\b/g;
    var last = 0;
    var match;
    while ((match = re.exec(rest)) !== null) {
        out += GUI.esc(rest.substring(last, match.index));
        var cls = match[1] ? 'c' : (match[2] ? 's' : 'k');
        out += '<span class="py-' + cls + '">' + GUI.esc(match[0]) +
            '</span>';
        last = match.index + match[0].length;
        if (match[0].length === 0) { re.lastIndex++; }
    }
    return out + GUI.esc(rest.substring(last));
};

P.status.wireCopy = function (box) {
    box.querySelectorAll('[data-copy]').forEach(function (btn) {
        btn.onclick = function () {
            GUI.copyText(btn.getAttribute('data-copy'), btn);
        };
    });
};

P.status.showCode = function (stage, node) {
    // where the step is marked in the code and the function doing it
    var parts = [];
    if (node.src_file) {
        parts.push({title: 'Where this step starts', id: 'code-src',
                    url: 'api/code', args: {file: node.src_file,
                                            line: node.src_line},
                    mark: node.src_line});
    }
    if (node.func) {
        parts.push({title: 'Function: ' + node.func, id: 'code-func',
                    url: 'api/code', args: {func: node.func}});
    }
    var body = parts.map(function (part) {
        return '<h3>' + GUI.esc(part.title) + '</h3><div id="' + part.id +
            '"><p class="muted">Loading...</p></div>';
    }).join('');
    GUI.dialog({id: 'status-code', wide: true, title: 'Code: ' +
                [stage.flavour].concat(node.path).join(' / '), body: body,
                buttons: [{label: 'Close'}]});
    parts.forEach(function (part) {
        GUI.get(part.url, part.args).then(function (data) {
            var box = P.$(part.id);
            box.innerHTML = P.status.codeHtml(data, part.mark || data.line);
            P.status.wireCopy(box);
            var marked = box.querySelector('.code-line.mark');
            if (marked && part.id === 'code-src') {
                marked.scrollIntoView({block: 'nearest'});
            }
        }).catch(function (err) {
            P.$(part.id).innerHTML = '<div class="notice bad">' +
                GUI.esc(err.message) + '</div>';
        });
    });
};

P.status.showDoc = function (stage, node) {
    // the step description (XXXX_DESC) or the docstring of XXXX_FUNC
    var title = [stage.flavour].concat(node.path).join(' / ');
    var head = '<div class="muted small">' + GUI.esc(stage.level) + ' / ' +
        GUI.esc(title) + '</div>' + (node.func ? '<div class="mono small" ' +
        'style="margin:4px 0">' + GUI.esc(node.func) + '</div>' : '');
    var show = function (text, source) {
        return head + (source ? '<div class="muted small">' + source +
            '</div>' : '') + '<pre class="doc-text">' + GUI.esc(text) +
            '</pre>';
    };
    if (node.desc) {
        GUI.dialog({id: 'status-doc', title: 'Doc: ' + node.name,
                    body: show(node.desc, null), buttons: [{label: 'Close'}]});
        return;
    }
    GUI.dialog({id: 'status-doc', title: 'Doc: ' + node.name,
                body: head + '<p class="muted">Loading...</p>',
                buttons: [{label: 'Close'}]});
    GUI.get('api/code', {func: node.func}).then(function (data) {
        var box = document.querySelector('#status-doc .gui-dialog-body');
        box.innerHTML = data.error ? head + '<div class="notice warn ' +
            'small">' + GUI.esc(data.error) + '</div>' : show(data.doc ||
            '(no docstring)', 'From the docstring of the function (no ' +
            'description written for this step):');
    }).catch(GUI.fail);
};

P.status.setAll = function (open) {
    // open (or close) every row with children
    var walk = function (stage, nodes) {
        nodes.forEach(function (node) {
            if (node.children.length) {
                P.status.open[P.status.nodeKey(stage, node.path)] = open;
                walk(stage, node.children);
            }
        });
    };
    (P.status.run ? P.status.run.steps : []).forEach(function (stage) {
        walk(stage, stage.children);
    });
    P.status.renderRun();
};

P.status.removeSelected = function () {
    var ids = Object.keys(P.status.checked).filter(function (id) {
        return P.status.checked[id]; });
    if (ids.length === 0) { GUI.toast('Select runs first'); return; }
    GUI.post('api/pogos/run_remove', {ids: ids}).then(function (res) {
        GUI.toast(res.message, 'ok');
        P.status.checked = {};
        P.status.refresh();
    }).catch(GUI.fail);
};

/* ==========================================================================
   Plot stream (figures runs show, streamed instead of plot windows)
   ========================================================================== */
/* ---- Plots home: one row per project (Stream / On disk buttons) ---- */
P.plotsHome = {loading: false, key: null,
              sort: {key: null, asc: true}, filters: {}};
// the key of streams without a project (yaml without PROJECT_NAME)
P.plotsHome.NONE = '';

P.plotsHome.active = function () {
    return P.$('plotstab-home').classList.contains('active');
};

P.plotsHome.label = function (project) {
    return project ? project : '(no project)';
};

P.plotsHome.show = function () {
    GUI.setSubTab('plotstab', 'home');
};

P.plotsHome.open = function (project, which) {
    // open the stream or the on disk browser of one project
    project = project || P.plotsHome.NONE;
    document.querySelectorAll('.plots-project-name').forEach(function (el) {
        el.textContent = P.plotsHome.label(project);
    });
    if (which === 'stream') {
        if (project !== P.stream.project) {
            P.stream.project = project;
            P.stream.selected = {};
        }
        P.stream.name = null;
        P.stream.figures = [];
        P.$('stream-follow').checked = false;
        P.stream.setView('list');
        P.stream.listKey = null;
        P.stream.renderList();
        // a single run: straight to its plots
        var own = P.stream.projStreams();
        if (own.length === 1) {
            GUI.setSubTab('plotstab', which);
            P.stream.select(own[0].name);
            return;
        }
    } else {
        P.plots.select(project, P.plots.sel.project === project ?
                       P.plots.sel.module : null);
    }
    GUI.setSubTab('plotstab', which);
};

P.plotsHome.refresh = function () {
    if (!P.path || P.plotsHome.loading) { return; }
    P.plotsHome.loading = true;
    Promise.all([GUI.get('api/pogos/streams'), GUI.get('api/pogos/plots')])
        .then(function (res) {
            P.plotsHome.loading = false;
            P.stream.streams = res[0].streams;
            P.plots.data = res[1];
            P.plotsHome.render();
        }).catch(function (err) {
            P.plotsHome.loading = false;
            GUI.fail(err);
        });
};

P.plotsHome.clearStreams = function () {
    // delete every stream of every project (plots on disk are kept)
    GUI.get('api/pogos/streams').then(function (data) {
        var names = data.streams.map(function (st) { return st.name; });
        if (!names.length) {
            GUI.toast('No streamed plots to clear', 'ok');
            return;
        }
        var nfig = data.streams.reduce(function (sum, st) {
            return sum + st.count; }, 0);
        GUI.confirm('Clear all streams', 'Delete the streamed plots of ' +
                    '<b>every</b> run of every project (' + names.length +
                    ' run(s), ' + nfig + ' plot(s))? Plots saved on disk ' +
                    'are kept.', 'Delete all')
            .then(function (ok) {
                if (!ok) { return; }
                GUI.post('api/pogos/stream_remove', {names: names})
                    .then(function (res) {
                        GUI.toast(res.message, res.success ? 'ok' : 'bad');
                        P.stream.selected = {};
                        P.stream.name = null;
                        P.stream.figures = [];
                        P.plotsHome.key = null;
                        P.plotsHome.refresh();
                    }).catch(GUI.fail);
            });
    }).catch(GUI.fail);
};

P.plotsHome.rows = function () {
    // every project with streams and / or plots on disk
    var rows = {};
    var row = function (name) {
        if (!rows[name]) {
            rows[name] = {name: name, streams: 0, figures: 0, disk: 0,
                          modules: [], latest: null};
        }
        return rows[name];
    };
    var later = function (r, t) {
        if (t && (r.latest === null || t > r.latest)) { r.latest = t; }
    };
    P.stream.streams.forEach(function (st) {
        var r = row(st.project || P.plotsHome.NONE);
        r.streams += 1;
        r.figures += st.count;
        (st.flavours || []).forEach(function (flavour) {
            if (r.modules.indexOf(flavour) < 0) { r.modules.push(flavour); }
        });
        later(r, st.newest || st.started);
    });
    ((P.plots.data || {}).projects || []).forEach(function (proj) {
        var r = row(proj.name);
        r.disk = proj.count;
        proj.modules.forEach(function (m) {
            if (r.modules.indexOf(m.name) < 0) { r.modules.push(m.name); }
        });
        proj.modules.forEach(function (m) {
            m.dirs.forEach(function (d) {
                d.images.forEach(function (img) { later(r, img.mtime); });
            });
        });
    });
    return Object.keys(rows).map(function (k) { return rows[k]; })
        .sort(function (a, b) { return (b.latest || 0) - (a.latest || 0); });
};

P.plotsHome.filterValue = function (row, key) {
    if (key === 'name') { return P.plotsHome.label(row.name); }
    if (key === 'flavours') { return row.modules; }
    if (key === 'streams') { return row.streams; }
    if (key === 'disk') { return row.disk; }
    if (key === 'latest') {
        return row.latest ? GUI.fmtTime(row.latest) + ' ' +
            GUI.fmtAge(row.latest) : '';
    }
    return '';
};

P.plotsHome.sortValue = function (row, key) {
    if (key === 'latest') { return row.latest || 0; }
    if (key === 'streams' || key === 'disk') { return row[key]; }
    if (key === 'flavours') { return row.modules.join(' '); }
    return P.plotsHome.label(row.name);
};

P.plotsHome.resetTable = function () {
    P.plotsHome.sort = {key: null, asc: true};
    P.plotsHome.filters = {};
    P.$('plots-home-filter').value = '';
    document.querySelectorAll('[data-plots-filter]').forEach(function (el) {
        el.value = '';
    });
    P.plotsHome.key = null;
    P.plotsHome.render();
};

P.plotsHome.render = function () {
    var holder = P.$('plots-home-list');
    var rows = P.plotsHome.rows();
    var flavour = P.$('plots-home-filter-flavours');
    var flavours = [];
    rows.forEach(function (row) { flavours = flavours.concat(row.modules); });
    P.fillSelectFilter(flavour, flavours,
                       P.plotsHome.filters.flavours || '');
    P.plotsHome.filters.flavours = flavour.value;
    var filter = P.$('plots-home-filter').value.trim().toLowerCase();
    var shown = rows.filter(function (r) {
        return !filter || P.plotsHome.label(r.name).toLowerCase()
            .indexOf(filter) >= 0;
    });
    shown = P.filteredTableRows(shown, P.plotsHome.filters,
                                P.plotsHome.filterValue);
    shown = P.sortTableRows(shown, P.plotsHome.sort,
                            P.plotsHome.sortValue);
    var sorted = P.plotsHome.sort.key ? ', sorted by ' +
        P.plotsHome.sort.key : ', newest first';
    P.$('plots-home-note').textContent = (filter ||
        Object.keys(P.plotsHome.filters).some(function (key) {
            return P.plotsHome.filters[key];
        }) ? shown.length + ' of ' : '') + rows.length +
        ' project(s) with plots' + sorted;
    P.updateSortHeads('[data-plots-sort]', P.plotsHome.sort);
    var key = JSON.stringify(shown);
    if (key === P.plotsHome.key) { return; }
    P.plotsHome.key = key;
    if (shown.length === 0) {
        holder.innerHTML = '<div class="pm-empty muted">' + (rows.length ?
            'No project rows match the filters.' : 'No plots yet - they appear ' +
            'here ' +
            'while POGOS runs (streamed figures for runs started from the ' +
            'Run tab).') + '</div>';
        return;
    }
    holder.innerHTML = shown.map(function (r) {
        return '<div class="pm-row plots-home-row" data-name="' +
            GUI.esc(r.name) + '"><span class="pm-name">' +
            GUI.esc(P.plotsHome.label(r.name)) + '</span><span ' +
            'class="pm-mods">' + r.modules.map(function (m) {
                return '<span class="pill">' + GUI.esc(m) + '</span>';
            }).join('') + '</span><span class="num">' + r.streams +
            (r.streams ? '<br><span class="muted small">' + r.figures +
             ' figure(s)</span>' : '') + '</span><span class="num">' +
            r.disk + '</span><span class="small">' + (r.latest ?
            GUI.fmtTime(r.latest) + '<br><span class="muted">' +
            GUI.fmtAge(r.latest) + '</span>' : '') + '</span>' +
            '<span class="row-actions"><button class="small" data-open=' +
            '"stream"' + (r.streams ? '' : ' disabled') + '>Streamed (' +
            r.streams + ' run' + (r.streams === 1 ? '' : 's') + ')</button> <button class="small" data-open="disk"' +
            (r.disk ? '' : ' disabled') + '>On disk (' + r.disk +
            ')</button></span></div>';
    }).join('');
    holder.querySelectorAll('.pm-row').forEach(function (el) {
        var name = el.getAttribute('data-name');
        el.querySelectorAll('[data-open]').forEach(function (btn) {
            btn.onclick = function (ev) {
                ev.stopPropagation();
                P.plotsHome.open(name, btn.getAttribute('data-open'));
            };
        });
        el.onclick = function () {
            // the row: its streams if any, else the plots on disk
            var stream = el.querySelector('[data-open="stream"]');
            P.plotsHome.open(name, stream.disabled ? 'disk' : 'stream');
        };
    });
};

/* ---- Plot stream of one project ---- */
P.stream = {streams: [], name: null, figures: [], loading: false,
            view: 'list', selected: {}, listKey: null, project: '',
            flavour: ''};

P.stream.init = function () {
    P.$('stream-size').onchange = P.stream.renderGallery;
    P.$('stream-flavour').onchange = function () {
        P.stream.flavour = this.value;
        P.stream.renderGallery();
    };
    P.$('stream-follow').onchange = function () {
        if (this.checked) { P.stream.refresh(); }
    };
    P.$('plots-home-filter').oninput = P.debounce(P.plotsHome.render, 150);
    document.querySelectorAll('[data-plots-sort]').forEach(function (button) {
        button.onclick = function () {
            var key = button.getAttribute('data-plots-sort');
            P.plotsHome.sort = P.cycleTableSort(P.plotsHome.sort, key);
            P.plotsHome.key = null;
            P.plotsHome.render();
        };
    });
    document.querySelectorAll('[data-plots-filter]').forEach(function (input) {
        var update = function () {
            var key = input.getAttribute('data-plots-filter');
            P.plotsHome.filters[key] = input.value;
            P.plotsHome.key = null;
            P.plotsHome.render();
        };
        input.addEventListener(input.tagName === 'SELECT' ? 'change' :
                               'input', P.debounce(update, 100));
    });
    GUI.onTab('plots', function () {
        if (P.stream.active()) { P.stream.refresh(); }
        else if (P.plotsHome.active()) { P.plotsHome.refresh(); }
        else { P.plots.refresh(); }
    });
    GUI.onTab('plotstab:home', P.plotsHome.refresh);
    GUI.onTab('plotstab:stream', P.stream.refresh);
    GUI.onTab('plotstab:disk', P.plots.refresh);
    setInterval(function () {
        if (GUI.currentTab !== 'plots' || document.hidden) { return; }
        if (P.stream.active()) { P.stream.refresh(); }
    }, 3000);
    setInterval(function () {
        if (GUI.currentTab === 'plots' && P.plotsHome.active() &&
            !document.hidden) { P.plotsHome.refresh(); }
    }, 15000);
    // always start on the projects
    GUI.setSubTab('plotstab', 'home');
};

P.stream.projStreams = function () {
    // the streams of the open project (newest first)
    return P.stream.streams.filter(function (st) {
        return (st.project || P.plotsHome.NONE) === P.stream.project;
    });
};

P.stream.active = function () {
    return P.$('plotstab-stream').classList.contains('active');
};

P.stream.label = function (st) {
    // the readable name of a stream (its yaml file name)
    return GUI.basename(st.yaml || st.name).replace(/\.ya?ml$/i, '');
};

P.stream.setView = function (view) {
    P.stream.view = view;
    P.$('stream-listview').style.display = view === 'list' ? '' : 'none';
    P.$('stream-detail').style.display = view === 'detail' ? '' : 'none';
};

P.stream.show = function (name) {
    // open one stream (e.g. from the Status tab) in its project
    GUI.get('api/pogos/streams').then(function (data) {
        P.stream.streams = data.streams;
        var st = P.stream.find(name);
        GUI.setTab('plots');
        P.plotsHome.open(st ? st.project : P.plotsHome.NONE, 'stream');
        P.stream.select(name);
    }).catch(GUI.fail);
};

P.stream.select = function (name) {
    // open the figures of one stream (detail view)
    if (name !== P.stream.name) {
        P.stream.name = name;
        P.stream.figures = [];
        P.stream.flavour = '';
    }
    P.stream.setView('detail');
    P.stream.renderTitle();
    P.stream.renderGallery();
    P.stream.refresh();
};

P.stream.single = function () {
    // whether the open project has just one run (no runs list)
    return P.stream.projStreams().length <= 1;
};

P.stream.back = function () {
    // back to the runs of the project (the projects if just one run)
    if (P.stream.single()) {
        P.stream.name = null;
        P.stream.figures = [];
        P.stream.setView('list');
        P.plotsHome.show();
        return;
    }
    P.$('stream-follow').checked = false;
    P.stream.name = null;
    P.stream.figures = [];
    P.stream.setView('list');
    P.stream.listKey = null;
    P.stream.renderList();
    P.stream.refresh();
};

P.stream.refresh = function () {
    if (!P.path || P.stream.loading) { return; }
    P.stream.loading = true;
    GUI.get('api/pogos/streams').then(function (data) {
        P.stream.streams = data.streams;
        var names = {};
        data.streams.forEach(function (st) {
            if ((st.project || P.plotsHome.NONE) === P.stream.project) {
                names[st.name] = true;
            }
        });
        // forget selections of streams that are gone
        Object.keys(P.stream.selected).forEach(function (name) {
            if (!names[name]) { delete P.stream.selected[name]; }
        });
        if (P.stream.view === 'detail') {
            var own = P.stream.projStreams();
            if (P.$('stream-follow').checked && own.length &&
                own[0].name !== P.stream.name) {
                P.stream.name = own[0].name;
                P.stream.figures = [];
                P.stream.flavour = '';
            }
            if (P.stream.name && !names[P.stream.name]) {
                // the open stream was deleted
                P.stream.loading = false;
                P.stream.back();
                return;
            }
        }
        P.stream.renderList();
        if (P.stream.view !== 'detail' || !P.stream.name) {
            P.stream.loading = false;
            return;
        }
        P.stream.renderTitle();
        return GUI.get('api/pogos/stream', {name: P.stream.name,
                                            since: P.stream.figures.length})
            .then(function (res) {
                if (res.name === P.stream.name && res.figures.length) {
                    P.stream.figures = P.stream.figures.concat(res.figures);
                    P.stream.renderGallery();
                } else if (!P.stream.figures.length) {
                    P.stream.renderGallery();
                }
                P.stream.loading = false;
            });
    }).catch(function () { P.stream.loading = false; });
};

P.stream.find = function (name) {
    return P.stream.streams.filter(function (st) {
        return st.name === name; })[0] || null;
};

P.stream.renderTitle = function () {
    // project - run started ... (the back button: runs or projects)
    var st = P.stream.find(P.stream.name);
    var title = P.$('stream-title');
    title.textContent = P.plotsHome.label(P.stream.project) + ' · run ' +
        (st ? GUI.fmtTime(st.started) : P.stream.name || '');
    title.title = st ? (st.yaml || '') + '\n' + st.name : '';
    P.$('stream-back').innerHTML = P.stream.single() ? '&larr; Projects' :
        '&larr; Runs';
};

P.stream.renderList = function () {
    // one row per run (stream) of the project, newest first
    var holder = P.$('stream-list');
    var streams = P.stream.projStreams();
    // only redraw when something changed (keeps hover / focus stable)
    var key = JSON.stringify([streams, P.stream.selected]);
    if (key === P.stream.listKey) { return; }
    P.stream.listKey = key;
    var nsel = Object.keys(P.stream.selected).length;
    var total = streams.length;
    P.$('stream-list-note').textContent = total + ' run(s)' +
        (nsel ? ', ' + nsel + ' selected' : '');
    P.$('stream-all').checked = total > 0 && nsel === total;
    P.$('stream-all').indeterminate = nsel > 0 && nsel < total;
    if (total === 0) {
        holder.innerHTML = '<div class="pm-empty muted">No streamed plots ' +
            'for this project - figures of runs started from the Run tab ' +
            'appear here.</div>';
        return;
    }
    holder.innerHTML = streams.map(function (st) {
        var sel = !!P.stream.selected[st.name];
        var yamlName = P.stream.label(st);
        return '<div class="pm-row stream-row' + (sel ? ' selected' : '') +
            '" data-name="' + GUI.esc(st.name) + '" title="' +
            GUI.esc((st.yaml || '') + '\n' + st.name) + '">' +
            '<span><input type="checkbox" class="sr-pick"' +
            (sel ? ' checked' : '') + ' title="Select"></span>' +
            '<span><b>' + GUI.esc(GUI.fmtTime(st.started)) + '</b>' +
            '<br><span class="muted small">' + GUI.esc(GUI.fmtAge(
                st.started)) + (yamlName !== P.stream.project ?
            ' &middot; ' + GUI.esc(yamlName) : '') + '</span></span>' +
            '<span>' + GUI.esc(st.kind || '') + '</span>' +
            '<span class="num">' + st.count + '</span>' +
            '<span class="small">' + (st.newest && st.count ?
            GUI.fmtTime(st.newest) : '<span class="muted">none yet</span>') +
            '</span><span class="row-actions"><button class="small" ' +
            'data-act="open">Show plots</button> <button class="small ' +
            'danger" data-act="del" title="Delete the plots of this run">' +
            'Delete</button></span></div>';
    }).join('');
    holder.querySelectorAll('.stream-row').forEach(function (row) {
        var name = row.getAttribute('data-name');
        var pick = row.querySelector('.sr-pick');
        pick.onclick = function (ev) { ev.stopPropagation(); };
        pick.onchange = function () {
            if (this.checked) { P.stream.selected[name] = true; }
            else { delete P.stream.selected[name]; }
            P.stream.renderList();
        };
        row.querySelector('[data-act="del"]').onclick = function (ev) {
            ev.stopPropagation();
            P.stream.remove([name]);
        };
        row.onclick = function () {
            P.$('stream-follow').checked = false;
            P.stream.select(name);
        };
    });
};

P.stream.selectAll = function (on) {
    P.stream.selected = {};
    if (on) {
        P.stream.projStreams().forEach(function (st) {
            P.stream.selected[st.name] = true; });
    }
    P.stream.renderList();
};

P.stream.remove = function (names, what) {
    // delete plot streams (after asking)
    if (!names.length) {
        GUI.toast('No stream selected', 'bad');
        return;
    }
    var shown = names.slice(0, 8).map(function (name) {
        var st = P.stream.find(name);
        return '<li>' + GUI.esc(st ? GUI.fmtTime(st.started) : name) +
            ' <span class="muted small">' + GUI.esc(st ? st.count +
            ' plot(s)' : '') + '</span></li>';
    }).join('') + (names.length > 8 ? '<li>... and ' + (names.length - 8) +
                   ' more</li>' : '');
    GUI.confirm('Delete run plots',
                'Delete the streamed plots of ' + (what || names.length +
                ' run(s)') + '?<ul>' + shown + '</ul>', 'Delete')
        .then(function (ok) {
            if (!ok) { return; }
            GUI.post('api/pogos/stream_remove', {names: names})
                .then(function (res) {
                    GUI.toast(res.message, res.success ? 'ok' : 'bad');
                    names.forEach(function (name) {
                        delete P.stream.selected[name]; });
                    if (names.indexOf(P.stream.name) >= 0) {
                        P.stream.back();
                    } else {
                        P.stream.refresh();
                    }
                }).catch(GUI.fail);
        });
};

P.stream.removeSelected = function () {
    P.stream.remove(Object.keys(P.stream.selected));
};

P.stream.removeAll = function () {
    var names = P.stream.projStreams().map(function (st) {
        return st.name; });
    P.stream.remove(names, '<b>every</b> run of ' + GUI.esc(
        P.plotsHome.label(P.stream.project)) + ' (' + names.length + ')');
};

P.stream.renderGallery = function () {
    var gallery = P.$('stream-gallery');
    gallery.className = 'plots-gallery ' + P.$('stream-size').value;
    var all = P.stream.figures.filter(function (f) { return f.path; });
    P.stream.renderFlavours(all);
    var figures = all.filter(function (f) {
        return !P.stream.flavour || P.stream.stepKey(f) === P.stream.flavour;
    }).reverse();
    P.$('stream-note').textContent = P.stream.name ? (P.stream.flavour ?
        figures.length + ' of ' : '') + all.length +
        ' figure(s), newest first' : '';
    if (figures.length === 0) {
        gallery.innerHTML = '<div class="plots-empty">' + (all.length ?
            'No figures of this flavour.' : P.stream.name ?
            'No figures yet - they appear here as the run shows them.' :
            'Choose a stream.') + '</div>';
        return;
    }
    gallery.innerHTML = figures.map(function (fig, index) {
        return '<div class="plot-card" data-index="' + index + '"><img ' +
            'loading="lazy" src="' + GUI.rawUrl(fig.path) + '" alt="">' +
            '<div class="pc-title">' + GUI.esc(fig.title || fig.file) +
            '</div>' + (fig.name ? '<div class="pc-name">' +
            GUI.esc(fig.name) + '</div>' : '') + '<div class="pc-meta">#' + (fig.number || '') + ' &middot; ' +
            GUI.fmtTime(fig.time) + '</div></div>';
    }).join('');
    var items = figures.map(P.stream.lbItem);
    gallery.querySelectorAll('.plot-card').forEach(function (card) {
        card.onclick = function () {
            GUI.lightbox(items, Number(card.getAttribute('data-index')));
        };
    });
};

P.stream.stepKey = function (fig) {
    // the flavour (stage: level / flavour) a figure was shown in
    var step = fig.step || {};
    return [step.level, step.flavour].filter(function (p) { return p; })
        .join(' / ') || '(no step)';
};

P.stream.renderFlavours = function (figures) {
    // the flavour (step) filter of the open stream
    var counts = {}, order = [];
    figures.forEach(function (fig) {
        var key = P.stream.stepKey(fig);
        if (!counts[key]) { counts[key] = 0; order.push(key); }
        counts[key] += 1;
    });
    if (P.stream.flavour && !counts[P.stream.flavour]) {
        P.stream.flavour = '';
    }
    var sel = P.$('stream-flavour');
    sel.innerHTML = '<option value="">All flavours (' + figures.length +
        ')</option>' + order.map(function (key) {
            return '<option value="' + GUI.esc(key) + '"' +
                (key === P.stream.flavour ? ' selected' : '') + '>' +
                GUI.esc(key) + ' (' + counts[key] + ')</option>';
        }).join('');
    sel.disabled = order.length === 0;
};

P.stream.lbItem = function (fig) {
    // a streamed figure as a lightbox item (interactive when pickled)
    var details = [['Figure', '#' + (fig.number || '') + ' - ' +
                    GUI.fmtTime(fig.time)]];
    if (fig.step && (fig.step.level || (fig.step.path || []).length)) {
        details.push(['Step', [fig.step.level, fig.step.flavour]
            .concat(fig.step.path || []).filter(function (part) {
                return part; }).join(' / ')]);
    }
    if (fig.name) { details.push(['Plot name', fig.name]); }
    if (fig.func) { details.push(['Function', fig.func]); }
    if (!fig.figure && fig.static_reason) {
        details.push(['Not interactive', fig.static_reason]);
    }
    return {path: fig.path, name: fig.title || fig.file,
            title: fig.title || fig.file, figure: fig.figure_path || null,
            description: fig.description, details: details,
            info: (fig.title || '') + ' - ' + GUI.fmtTime(fig.time) +
                (fig.figure_path ? '   |   interactive: matplotlib ' +
                 'toolbar (zoom / pan / home), keys inside the figure ' +
                 'are matplotlib\'s' : '')};
};

P.stream.removeCurrent = function () {
    if (P.stream.name) { P.stream.remove([P.stream.name]); }
};

/* ==========================================================================
   Plots
   ========================================================================== */
P.plots = {data: null, sel: {project: null, module: null}, loading: false};

P.plots.init = function () {
    P.$('plots-filter').oninput = P.debounce(P.plots.render, 200);
    P.$('plots-sort').onchange = P.plots.render;
    P.$('plots-size').onchange = function () {
        GUI.store('plots-size', this.value);
        P.plots.render();
    };
    P.$('plots-size').value = GUI.recall('plots-size', 'medium');
    P.$('plots-module').onchange = function () {
        P.plots.select(P.plots.sel.project, this.value || null);
    };
    P.plots.sel = GUI.recall('plots-sel', {project: null, module: null});
    setInterval(function () {
        if (GUI.currentTab === 'plots' && P.$('plots-auto').checked &&
            P.$('plotstab-disk').classList.contains('active') &&
            !document.hidden) { P.plots.refresh(); }
    }, 15000);
};

P.plots.seen = function () { return GUI.recall('plots-seen-' + P.path, 0); };

P.plots.markSeen = function () {
    GUI.store('plots-seen-' + P.path, Date.now() / 1000);
    P.plots.render();
};

P.plots.refresh = function () {
    if (!P.path || P.plots.loading) { return; }
    P.plots.loading = true;
    GUI.get('api/pogos/plots').then(function (data) {
        P.plots.loading = false;
        var before = P.plots.data ? P.plots.data.total + ':' +
            P.plots.data.newest : null;
        P.plots.data = data;
        if (before !== data.total + ':' + data.newest) { P.plots.render(); }
    }).catch(function (err) { P.plots.loading = false; GUI.fail(err); });
};

P.plots.images = function () {
    // every image with its project / module (flavour) / dir
    var out = [];
    (P.plots.data ? P.plots.data.projects : []).forEach(function (proj) {
        proj.modules.forEach(function (mod) {
            mod.dirs.forEach(function (dir) {
                dir.images.forEach(function (img) {
                    out.push({path: img.path, name: img.name,
                              mtime: img.mtime, size: img.size,
                              title: img.title,
                              description: img.description,
                              func: img.func, project: proj.name,
                              module: mod.name, dir: dir.dir});
                });
            });
        });
    });
    return out;
};

P.plots.select = function (project, module) {
    P.plots.sel = {project: project, module: module};
    GUI.store('plots-sel', P.plots.sel);
    P.plots.render();
};

P.plots.renderPickers = function (all, seen) {
    // the flavours (modules) of the open project
    var sel = P.plots.sel;
    var proj = P.plots.data.projects.filter(function (p) {
        return p.name === sel.project; })[0];
    if (sel.module && !(proj && proj.modules.some(function (m) {
        return m.name === sel.module; }))) { sel.module = null; }
    var label = function (items) {
        var fresh = items.filter(function (i) { return i.mtime > seen; })
            .length;
        return ' (' + items.length + (fresh ? ', ' + fresh + ' new' : '') +
            ')';
    };
    var msel = P.$('plots-module');
    var mods = proj ? proj.modules : [];
    msel.innerHTML = '<option value="">All flavours' + label(
        all.filter(function (i) { return i.project === sel.project; })) +
        '</option>' + mods.map(function (m) {
            return '<option value="' + GUI.esc(m.name) + '"' +
                (m.name === sel.module ? ' selected' : '') + '>' +
                GUI.esc(m.name) + label(all.filter(function (i) {
                    return i.project === proj.name && i.module === m.name;
                })) + '</option>';
        }).join('');
    msel.disabled = mods.length === 0;
};

P.plots.render = function () {
    var gallery = P.$('plots-gallery');
    if (!P.plots.data) { gallery.innerHTML = ''; return; }
    var all = P.plots.images();
    var seen = P.plots.seen();
    P.plots.renderPickers(all, seen);
    var sel = P.plots.sel;
    var filter = P.$('plots-filter').value.toLowerCase();
    var inSel = all.filter(function (i) {
        return i.project === sel.project &&
            (!sel.module || i.module === sel.module);
    });
    var items = inSel.filter(function (i) {
        return !filter || [i.name, i.dir, i.title, i.description].join(' ')
            .toLowerCase().indexOf(filter) >= 0;
    });
    var sort = P.$('plots-sort').value;
    if (sort === 'new') { items.sort(function (a, b) {
        return b.mtime - a.mtime; }); }
    else if (sort === 'old') { items.sort(function (a, b) {
        return a.mtime - b.mtime; }); }
    gallery.className = 'plots-gallery ' + P.$('plots-size').value;
    P.$('plots-note').textContent = items.length + ' of ' + inSel.length +
        ' plot(s)' + (P.plots.data.newest ? ' - newest (any project) ' +
                      GUI.fmtAge(P.plots.data.newest) : '');
    if (items.length === 0) {
        gallery.innerHTML = '<div class="plots-empty">' + (inSel.length ?
            'No plots match.' : 'No plots yet - they appear here while ' +
            'POGOS runs.') + '</div>';
        return;
    }
    var html = '';
    var lastGroup = null;
    items.forEach(function (img, index) {
        // group by flavour / sub directory (the project is the dropdown)
        var group = img.module + (img.dir ? ' / ' + img.dir : '');
        if (sort === 'name' && group !== lastGroup) {
            html += '<div class="plots-dir">' + GUI.esc(group) + '</div>';
            lastGroup = group;
        }
        html += '<div class="plot-card" data-index="' + index + '"><img ' +
            'loading="lazy" src="' + GUI.rawUrl(img.path, '&t=' +
                                                Math.round(img.mtime)) +
            '" alt="">' + (img.title ? '<div class="pc-title">' +
            GUI.esc(img.title) + '</div>' : '') + '<div class="pc-name">' +
            GUI.esc(img.name) + '</div>' + '<div class="pc-meta">' +
            GUI.esc(sort === 'name' ? '' : group + ' - ') +
            GUI.fmtTime(img.mtime) + ' - ' + GUI.fmtBytes(img.size) +
            '</div>' + (img.mtime > seen ? '<span class="pill warn ' +
            'pc-new">new</span>' : '') + '</div>';
    });
    gallery.innerHTML = html;
    var lbItems = items.map(function (img) {
        var details = [['File', img.name],
                       ['Project / flavour', img.project + ' / ' +
                        img.module + (img.dir ? ' / ' + img.dir : '')],
                       ['Saved', GUI.fmtTime(img.mtime)]];
        if (img.func) { details.push(['Function', img.func]); }
        return {path: img.path, name: img.name,
                title: img.title || img.name,
                description: img.description, details: details,
                info: img.project + ' / ' + img.module + ' - ' +
                      GUI.fmtTime(img.mtime)};
    });
    gallery.querySelectorAll('.plot-card').forEach(function (card) {
        card.onclick = function () {
            GUI.lightbox(lbItems, Number(card.getAttribute('data-index')));
        };
    });
};

/* ==========================================================================
   Project manager (Files tab)
   ========================================================================== */
P.files = {root: null, rootLabel: '', project: null, dir: null, data: null,
           projects: null, checked: {}, sort: {key: 'name', asc: true},
           projectSort: {key: null, asc: true}, projectFilters: {},
           stats: {}, view: 'home', downloads: null, dlChecked: {},
           dlSort: {key: 'downloaded', asc: false}};

P.files.init = function () {
    GUI.onTab('files', P.files.refresh);
    P.$('files-filter').oninput = P.debounce(P.files.render, 150);
    P.$('pm-filter').oninput = P.debounce(function () {
        if (P.files.view === 'downloads') { P.files.renderDownloads(); }
        else { P.files.renderProjects(); }
    }, 120);
    document.querySelectorAll('[data-project-sort]').forEach(function (button) {
        button.onclick = function () {
            var key = button.getAttribute('data-project-sort');
            P.files.projectSort = P.cycleTableSort(P.files.projectSort, key);
            P.files.renderProjects();
        };
    });
    document.querySelectorAll('[data-project-filter]').forEach(function (input) {
        var update = function () {
            var key = input.getAttribute('data-project-filter');
            P.files.projectFilters[key] = input.value;
            P.files.renderProjects();
        };
        input.addEventListener(input.tagName === 'SELECT' ? 'change' :
                               'input', P.debounce(update, 100));
    });
    document.querySelectorAll('#tab-files th[data-sort]').forEach(function (th) {
        th.onclick = function () {
            var key = th.getAttribute('data-sort');
            P.files.sort = {key: key, asc: P.files.sort.key === key ?
                            !P.files.sort.asc : true};
            P.files.render();
        };
    });
    document.querySelectorAll('#tab-files th[data-dlsort]').forEach(
        function (th) {
            th.onclick = function () {
                var key = th.getAttribute('data-dlsort');
                P.files.dlSort = {key: key, asc: P.files.dlSort.key === key ?
                                  !P.files.dlSort.asc : true};
                P.files.renderDownloads();
            };
        });
    // the home page cards open their page
    document.querySelectorAll('#pm-home .pm-card').forEach(function (card) {
        var open = function () {
            P.files.openView(card.getAttribute('data-view'));
        };
        card.onclick = open;
        card.onkeydown = function (ev) {
            if (ev.key === 'Enter' || ev.key === ' ') { open(); }
        };
    });
    GUI.onDataChange(function () {
        if (GUI.currentTab === 'files') { P.files.refresh(); }
    });
};

P.files.refresh = function () {
    if (!P.path) { return; }
    var view = P.files.view;
    GUI.get('api/pogos/projects').then(function (data) {
        P.files.projects = data;
        if (view === 'browse') {
            // the open project may have been deleted
            if (P.files.project && !data.projects.some(function (p) {
                return p.name === P.files.project.name; })) {
                P.files.openView('projects');
                return;
            }
            P.files.list(P.files.dir || P.files.root);
        } else if (view === 'projects') {
            P.files.renderProjects();
        } else if (view === 'home') {
            P.files.renderHome();
        }
    }).catch(GUI.fail);
    // the download list (home card counts / downloads page)
    if (view === 'home' || view === 'downloads') {
        P.files.loadDownloads();
    }
};

P.files.showView = function (view, title) {
    // show one page of the project manager (home / projects / downloads /
    //   browse)
    P.files.view = view;
    var home = view === 'home';
    P.$('pm-home').style.display = home ? '' : 'none';
    P.$('pm-bar').style.display = home ? 'none' : '';
    P.$('pm-projects').style.display = view === 'projects' ? '' : 'none';
    P.$('pm-downloads').style.display = view === 'downloads' ? '' : 'none';
    P.$('pm-browser').style.display = view === 'browse' ? '' : 'none';
    var filtered = view === 'projects' || view === 'downloads';
    P.$('pm-filter').style.display = filtered ? '' : 'none';
    P.$('pm-count').style.display = filtered ? '' : 'none';
    P.$('pm-filter').placeholder = view === 'downloads' ?
        'Filter downloads by file, type, project or parameter' :
        'Filter projects by name';
    if (title) { P.$('pm-title').textContent = title; }
    // the back button goes up one level
    P.$('pm-back').innerHTML = view === 'browse' && P.files.project ?
        '&larr; All projects' : '&larr; Project manager';
};

P.files.home = function () {
    // back to the four cards
    P.files.root = null;
    P.files.project = null;
    P.files.dir = null;
    P.files.showView('home');
    P.files.refresh();
};

P.files.back = function () {
    if (P.files.view === 'browse' && P.files.project) {
        P.files.openView('projects');
    } else {
        P.files.home();
    }
};

P.files.openView = function (view) {
    // open a page from the home cards
    var data = P.files.projects;
    P.$('pm-filter').value = '';
    if (view === 'projects') {
        P.files.root = null;
        P.files.project = null;
        P.files.showView('projects', 'Project data');
        P.files.renderProjects();
    } else if (view === 'downloads') {
        P.files.showView('downloads', 'Downloaded source data');
        P.files.loadDownloads();
    } else if (view === 'yamls' && data) {
        P.files.openRoot(data.yaml_dir, 'Project setup yaml files');
    } else if (view === 'state' && data) {
        P.files.openRoot(data.state_dir, 'GUI files (clean up only)');
    }
};

P.files.renderHome = function () {
    // the counts shown on the home cards
    var data = P.files.projects;
    if (data) {
        P.$('pm-card-projects').textContent = data.projects.length +
            ' project(s)';
        P.$('pm-card-yamls').textContent = data.yamls.length +
            ' yaml file(s)';
        P.$('pm-card-state').textContent = data.state_dir;
    }
    var dl = P.files.downloads;
    P.$('pm-card-downloads').textContent = dl ? dl.nfiles + ' file(s) ' +
        '\u00b7 ' + GUI.fmtBytes(dl.size) + ' \u00b7 ' + dl.nlinks +
        ' link(s) in projects' : '...';
};

P.files.statsText = function (stats) {
    return stats ? stats.nfiles + ' files &middot; ' +
        GUI.fmtBytes(stats.size) : '...';
};

P.files.projectFilterValue = function (project, key) {
    if (key === 'name') { return project.name; }
    if (key === 'flavours') { return project.modules; }
    if (key === 'yamls') { return project.yamls.map(GUI.basename); }
    if (key === 'size') {
        var stats = P.files.stats[project.name];
        return stats ? stats.nfiles + ' ' + GUI.fmtBytes(stats.size) : '';
    }
    if (key === 'modified') { return GUI.fmtTime(project.mtime); }
    return '';
};

P.files.projectSortValue = function (project, key) {
    if (key === 'size') {
        var stats = P.files.stats[project.name];
        return stats ? stats.size : -1;
    }
    if (key === 'modified') { return project.mtime || 0; }
    if (key === 'flavours') { return project.modules.join(' '); }
    if (key === 'yamls') { return project.yamls.join(' '); }
    return project.name;
};

P.files.resetProjectsTable = function () {
    P.files.projectSort = {key: null, asc: true};
    P.files.projectFilters = {};
    P.$('pm-filter').value = '';
    document.querySelectorAll('[data-project-filter]').forEach(function (el) {
        el.value = '';
    });
    P.files.renderProjects();
};

P.files.renderProjects = function () {
    // one row per project (sizes are counted in the background)
    var data = P.files.projects;
    var holder = P.$('pm-list');
    if (!data) { return; }
    if (data.projects.length === 0) {
        holder.innerHTML = '<div class="pm-empty muted">No projects yet - ' +
            'create one on the Setup tab.</div>';
        P.$('pm-count').textContent = '';
        return;
    }
    var flavour = P.$('pm-project-filter-flavours');
    var flavours = [];
    data.projects.forEach(function (project) {
        flavours = flavours.concat(project.modules);
    });
    P.fillSelectFilter(flavour, flavours,
                       P.files.projectFilters.flavours || '');
    P.files.projectFilters.flavours = flavour.value;
    var filter = P.$('pm-filter').value.trim().toLowerCase();
    var shown = data.projects.filter(function (proj) {
        return !filter || proj.name.toLowerCase().indexOf(filter) >= 0;
    });
    shown = P.filteredTableRows(shown, P.files.projectFilters,
                                P.files.projectFilterValue);
    shown = P.sortTableRows(shown, P.files.projectSort,
                            P.files.projectSortValue);
    var filtered = filter || Object.keys(P.files.projectFilters).some(
        function (key) { return P.files.projectFilters[key]; });
    P.$('pm-count').textContent = (filtered ? shown.length + ' of ' : '') +
        data.projects.length + ' project(s)';
    P.updateSortHeads('[data-project-sort]', P.files.projectSort);
    if (shown.length === 0) {
        holder.innerHTML = '<div class="pm-empty muted">No project rows ' +
            'match the filters.</div>';
        return;
    }
    holder.innerHTML = shown.map(function (proj) {
        return '<div class="pm-row" data-name="' + GUI.esc(proj.name) +
            '"><span class="pm-name" title="' + GUI.esc(proj.path) + '">' +
            '&#128193; ' + GUI.esc(proj.name) + '</span><span ' +
            'class="pm-mods">' + (proj.modules.map(function (m) {
                return '<span class="pill">' + GUI.esc(m) + '</span>';
            }).join(' ') || '<span class="muted">none</span>') + '</span>' +
            '<span class="pm-yamls small">' + (proj.yamls.map(function (y) {
                return '<span class="mono">' + GUI.esc(GUI.basename(y)) +
                    '</span>';
            }).join('<br>') || '<span class="muted">none</span>') +
            '</span><span class="num small nowrap" data-stats="' +
            GUI.esc(proj.name) + '">' +
            P.files.statsText(P.files.stats[proj.name]) + '</span><span ' +
            'class="small nowrap muted">' + GUI.fmtTime(proj.mtime) +
            '</span><span class="row-actions nowrap"><button ' +
            'class="small" data-act="open">Open</button><button ' +
            'class="small danger" data-act="delete">Delete / reset...' +
            '</button></span></div>';
    }).join('');
    var byName = function (name) {
        return data.projects.filter(function (p) {
            return p.name === name; })[0];
    };
    holder.querySelectorAll('.pm-row').forEach(function (row) {
        var proj = byName(row.getAttribute('data-name'));
        row.onclick = function () { P.files.openProject(proj); };
        row.querySelector('[data-act="delete"]').onclick = function (ev) {
            ev.stopPropagation();
            P.files.deleteProject(proj);
        };
    });
    var todo = shown.filter(function (p) { return !P.files.stats[p.name]; });
    var rerenderAfterStats = P.files.projectSort.key === 'size' &&
        todo.length > 0;
    var next = function () {
        var proj = todo.shift();
        if (!proj) {
            if (rerenderAfterStats) { P.files.renderProjects(); }
            return;
        }
        GUI.get('api/pogos/project_stats', {name: proj.name})
            .then(function (stats) {
                P.files.stats[proj.name] = stats;
                holder.querySelectorAll('[data-stats]').forEach(function (el) {
                    if (el.getAttribute('data-stats') === proj.name) {
                        el.innerHTML = P.files.statsText(stats);
                    }
                });
                next();
            }).catch(function () { next(); });
    };
    next();
};

P.files.openRoot = function (root, label, project) {
    // browse one project / data folder (never above it)
    P.files.root = root;
    P.files.rootLabel = label;
    P.files.project = project || null;
    P.files.showView('browse', label);
    P.files.list(root);
};

P.files.openProject = function (proj) {
    P.files.openRoot(proj.path, 'Project: ' + proj.name, proj);
};

P.files.list = function (dir) {
    return GUI.get('api/fs/list', {path: dir}).then(function (data) {
        P.files.dir = data.path;
        P.files.data = data;
        P.files.checked = {};
        P.$('files-all').checked = false;
        var root = P.files.root;
        P.$('files-up').disabled = !root || data.path === root;
        // bread crumbs relative to the project / data folder
        var rel = root && data.path.indexOf(root) === 0 ?
            data.path.substring(root.length) : data.path;
        var html = '<a data-p="' + GUI.esc(root) + '">' +
            GUI.esc(GUI.basename(root)) + '</a>';
        var acc = root;
        rel.split('/').filter(Boolean).forEach(function (part) {
            acc += '/' + part;
            html += ' / <a data-p="' + GUI.esc(acc) + '">' + GUI.esc(part) +
                '</a>';
        });
        var crumbEl = P.$('files-crumbs');
        crumbEl.innerHTML = html;
        crumbEl.querySelectorAll('a').forEach(function (a) {
            a.onclick = function () { P.files.list(a.getAttribute('data-p')); };
        });
        P.files.renderProjectHead();
        P.files.render();
    }).catch(GUI.fail);
};

P.files.up = function () {
    if (P.files.data && P.files.data.parent &&
        P.files.dir !== P.files.root) {
        P.files.list(P.files.data.parent);
    }
};

P.files.renderProjectHead = function () {
    var proj = P.files.project;
    var head = P.$('files-project-head');
    if (!proj) { head.innerHTML = ''; return; }
    var stats = P.files.stats[proj.name];
    head.innerHTML = '<div class="project-head"><b>' + GUI.esc(proj.name) +
        '</b><span class="muted small grow">' + proj.modules.length +
        ' module(s)' + (stats ? ' &middot; ' + stats.nfiles + ' files ' +
        '&middot; ' + GUI.fmtBytes(stats.size) : '') + ' &middot; used by ' +
        proj.yamls.length + ' yaml(s)' + (proj.yamls.length ? ': ' +
        proj.yamls.map(function (y) {
            return GUI.esc(GUI.basename(y)); }).join(', ') : '') +
        '</span><button class="small danger" id="files-del-project">Delete ' +
        '/ reset project...</button></div>';
    P.$('files-del-project').onclick = function () {
        P.files.deleteProject(proj);
    };
};

P.files.render = function () {
    var data = P.files.data;
    var body = P.$('files-body');
    if (!data) { body.innerHTML = ''; return; }
    var filter = P.$('files-filter').value.toLowerCase();
    var sort = P.files.sort;
    var entries = data.entries.filter(function (ent) {
        return !filter || ent.name.toLowerCase().indexOf(filter) >= 0;
    });
    entries.sort(function (a, b) {
        if ((a.kind === 'dir') !== (b.kind === 'dir')) {
            return a.kind === 'dir' ? -1 : 1;
        }
        var va = a[sort.key] || 0;
        var vb = b[sort.key] || 0;
        if (sort.key === 'name') { va = a.name.toLowerCase();
                                   vb = b.name.toLowerCase(); }
        var cmp = va < vb ? -1 : (va > vb ? 1 : 0);
        return sort.asc ? cmp : -cmp;
    });
    P.$('files-note').textContent = entries.length + ' item(s)' +
        (data.truncated ? ' (listing truncated)' : '') +
        (data.error ? ' - ' + data.error : '');
    if (entries.length === 0) {
        body.innerHTML = '<tr><td colspan="6" class="muted">Empty ' +
            'directory.</td></tr>';
        return;
    }
    body.innerHTML = entries.map(function (ent, index) {
        var actions = '';
        if (ent.kind === 'fits') {
            actions += '<button data-act="view">Header / data</button>';
        } else if (ent.kind !== 'dir') {
            actions += '<button data-act="view">View</button>';
        }
        if (/\.ya?ml$/.test(ent.name)) {
            actions += '<button data-act="edit">Edit</button>';
        }
        if (ent.kind !== 'dir') {
            actions += '<a href="' + GUI.rawUrl(ent.path, '&download=1') +
                '"><button>Download</button></a>';
        }
        actions += '<button class="danger" data-act="delete">Delete</button>';
        return '<tr data-index="' + index + '"><td><input type="checkbox">' +
            '</td><td class="fb-icon">' + GUI.FILE_ICONS[ent.kind] + '</td>' +
            '<td class="fb-name">' + GUI.esc(ent.name) + '</td><td ' +
            'class="num small">' + GUI.fmtBytes(ent.size) + '</td><td ' +
            'class="small nowrap muted">' + GUI.fmtTime(ent.mtime) + '</td>' +
            '<td class="row-actions">' + actions + '</td></tr>';
    }).join('');
    body.querySelectorAll('tr').forEach(function (tr) {
        var ent = entries[Number(tr.getAttribute('data-index'))];
        tr.querySelector('input').onchange = function () {
            P.files.checked[ent.path] = this.checked;
        };
        tr.querySelector('.fb-name').onclick = function () {
            if (ent.kind === 'dir') { P.files.list(ent.path); }
            else { GUI.viewFile(ent.path); }
        };
        tr.querySelectorAll('[data-act]').forEach(function (btn) {
            btn.onclick = function () {
                var act = btn.getAttribute('data-act');
                if (act === 'view') { GUI.viewFile(ent.path); }
                if (act === 'edit') { P.edit.open(ent.path); }
                if (act === 'delete') { P.files.remove([ent.path]); }
            };
        });
    });
};

P.files.selectAll = function (on) {
    document.querySelectorAll('#files-body input[type=checkbox]')
        .forEach(function (box) { box.checked = on;
                                  box.dispatchEvent(new Event('change')); });
};

P.files.selected = function () {
    return Object.keys(P.files.checked).filter(function (path) {
        return P.files.checked[path]; });
};

P.files.remove = function (paths) {
    if (paths.length === 0) { GUI.toast('Select files first'); return; }
    var list = paths.slice(0, 12).map(function (p) {
        return '<li><code>' + GUI.esc(p) + '</code></li>'; }).join('') +
        (paths.length > 12 ? '<li>... and ' + (paths.length - 12) +
         ' more</li>' : '');
    GUI.confirm('Delete ' + paths.length + ' item(s)', '<p>Permanently ' +
                'delete (directories with everything inside):</p><ul>' +
                list + '</ul>', 'Delete').then(function (ok) {
        if (!ok) { return; }
        GUI.post('api/fs/delete', {paths: paths}).then(function (res) {
            GUI.toast(res.message, res.success ? 'ok' : 'bad');
            P.files.stats = {};
            P.files.refresh();
        }).catch(GUI.fail);
    });
};

P.files.deleteSelected = function () { P.files.remove(P.files.selected()); };

P.files.diffSelected = function () {
    var paths = P.files.selected();
    if (paths.length !== 2) { GUI.toast('Select exactly 2 files', 'bad');
                              return; }
    GUI.showDiff({left: paths[0], right: paths[1], title: 'Compare files'});
};

P.files.deleteProject = function (proj) {
    // overlay: reset the project (pogos_reset - keeps inputs) or delete
    //   all of its data
    var stats = P.files.stats[proj.name];
    var yamls = proj.yamls;
    var canReset = yamls.length > 0;
    var body = '<p>What do you want to do with project <code>' +
        GUI.esc(proj.name) + '</code>' + (stats ? ' (' + stats.nfiles +
        ' files, ' + GUI.fmtBytes(stats.size) + ')' : '') + '?</p>' +
        '<div class="pm-del-choices">' +
        '<div class="pm-del-choice' + (canReset ? '' : ' disabled') + '">' +
        '<h4>&#8634; Just reset</h4><p>Runs <code>pogos_reset</code>: ' +
        'deletes (and recreates empty) the output / plot / temporary / ' +
        'other directories of the steps enabled in the yaml. Raw inputs ' +
        'and calibration files are kept, so the project can be run ' +
        'again.</p>' + (canReset ? (yamls.length > 1 ? '<label ' +
        'class="field-label" for="pm-reset-yaml">Yaml to reset with' +
        '</label><select id="pm-reset-yaml">' + yamls.map(function (y) {
            return '<option value="' + GUI.esc(y) + '">' +
                GUI.esc(GUI.basename(y)) + '</option>';
        }).join('') + '</select>' : '<p class="small muted">Uses <code>' +
        GUI.esc(GUI.basename(yamls[0])) + '</code>.</p>') +
        '<button id="pm-do-reset">Reset project...</button>' :
        '<p class="notice warn small">No yaml in <code>yamls/</code> uses ' +
        'this project, so POGOS cannot tell its inputs from its outputs - ' +
        'only deleting everything is possible.</p>') + '</div>' +
        '<div class="pm-del-choice danger"><h4>&#128465; Delete all ' +
        'data</h4><p>Permanently deletes <code>' + GUI.esc(proj.path) +
        '</code>: inputs, outputs and plots of every flavour.</p>' +
        (yamls.length ? '<label class="inline small"><input ' +
        'type="checkbox" id="pm-del-yamls"> Also delete the ' +
        yamls.length + ' yaml file(s) using it</label>' : '') +
        '<button class="danger" id="pm-do-delete">Delete all data...' +
        '</button></div></div>';
    GUI.dialog({id: 'pm-delete', title: 'Delete or reset ' + proj.name,
                body: body, buttons: [{label: 'Cancel'}]});
    var resetBtn = P.$('pm-do-reset');
    if (resetBtn) {
        resetBtn.onclick = function () {
            var choice = P.$('pm-reset-yaml');
            var yaml = choice ? choice.value : yamls[0];
            GUI.closeDialog('pm-delete');
            P.files.resetProject(yaml);
        };
    }
    P.$('pm-do-delete').onclick = function () {
        var box = P.$('pm-del-yamls');
        var alsoYamls = !!(box && box.checked);
        GUI.closeDialog('pm-delete');
        P.files.deleteAll(proj, alsoYamls);
    };
};

P.files.resetProject = function (yaml) {
    // reset through the Actions tab (preview, type RESET, console)
    P.selectYaml('act-select', yaml);
    P.act.selected();
    GUI.setTab('actions');
    P.act.reset();
};

P.files.deleteAll = function (proj, alsoYamls) {
    var stats = P.files.stats[proj.name];
    GUI.confirmTyped({
        title: 'Delete all data of ' + proj.name, word: proj.name,
        label: 'Delete project',
        html: '<p>Permanently delete <code>' + GUI.esc(proj.path) +
              '</code>' + (stats ? ' (' + stats.nfiles + ' files, ' +
              GUI.fmtBytes(stats.size) + ')' : '') + ' - inputs, outputs ' +
              'and plots of every flavour' + (alsoYamls ? ', and the ' +
              proj.yamls.length + ' yaml file(s) using it' : '') +
              '.</p><p class="muted">This cannot be undone.</p>'
    }).then(function (ok) {
        if (!ok) { return; }
        GUI.post('api/pogos/project_delete', {
            name: proj.name, confirm: proj.name, yamls: alsoYamls
        }).then(function (res) {
            GUI.toast(res.message, res.success ? 'ok' : 'bad');
            delete P.files.stats[proj.name];
            P.loadYamls();
            P.files.openView('projects');
            P.files.refresh();
        }).catch(GUI.fail);
    });
};

/* ---- Downloaded data (the shared download cache) ---- */
P.files.loadDownloads = function () {
    return GUI.get('api/pogos/downloads').then(function (data) {
        P.files.downloads = data;
        // forget ticked files that are gone
        var have = {};
        data.files.forEach(function (f) { have[f.path] = true; });
        Object.keys(P.files.dlChecked).forEach(function (path) {
            if (!have[path]) { delete P.files.dlChecked[path]; }
        });
        if (P.files.view === 'downloads') { P.files.renderDownloads(); }
        if (P.files.view === 'home') { P.files.renderHome(); }
    }).catch(GUI.fail);
};

P.files.dlLinkText = function (link) {
    // "project: KEY" (or the link path if it is outside the projects)
    return (link.project ? link.project : '(outside projects)') + ': ' +
        (link.key || 'unknown parameter');
};

P.files.dlShown = function () {
    // the downloads matching the filter, sorted
    var data = P.files.downloads;
    if (!data) { return []; }
    var filter = P.$('pm-filter').value.trim().toLowerCase();
    var shown = data.files.filter(function (f) {
        if (!filter) { return true; }
        var text = [f.rel, f.source, f.product || '', f.origin || '']
            .concat(f.links.map(P.files.dlLinkText)).join(' ').toLowerCase();
        return text.indexOf(filter) >= 0;
    });
    var sort = P.files.dlSort;
    shown.sort(function (a, b) {
        var va = a[sort.key], vb = b[sort.key];
        if (typeof va === 'string' || typeof vb === 'string') {
            va = String(va || '').toLowerCase();
            vb = String(vb || '').toLowerCase();
        } else { va = va || 0; vb = vb || 0; }
        var cmp = va < vb ? -1 : (va > vb ? 1 : 0);
        return sort.asc ? cmp : -cmp;
    });
    return shown;
};

P.files.renderDownloads = function () {
    var data = P.files.downloads;
    var body = P.$('dl-body');
    if (!data) { body.innerHTML = ''; return; }
    var shown = P.files.dlShown();
    P.$('pm-count').textContent = (shown.length !== data.files.length ?
        shown.length + ' of ' : '') + data.files.length + ' file(s) \u00b7 ' +
        GUI.fmtBytes(data.size);
    P.$('dl-note').innerHTML = 'Stored in <code>' + GUI.esc(data.path) +
        '</code>';
    P.$('dl-all').checked = false;
    if (data.files.length === 0) {
        body.innerHTML = '<tr><td colspan="8" class="muted">Nothing ' +
            'downloaded yet - online inputs (MAST / POGOS server) are ' +
            'stored here the first time a project needs them.</td></tr>';
        return;
    }
    if (shown.length === 0) {
        body.innerHTML = '<tr><td colspan="8" class="muted">No download ' +
            'matches the filter.</td></tr>';
        return;
    }
    body.innerHTML = shown.map(function (f, index) {
        var links = f.links.length ? f.links.map(function (link) {
            return '<div class="dl-link" title="' + GUI.esc(link.path) +
                '">' + (link.project ? '<span class="pill">' +
                GUI.esc(link.project) + '</span>' : '<span class="muted">' +
                '(outside projects)</span>') + ' <code>' +
                GUI.esc(link.key || 'unknown parameter') + '</code></div>';
        }).join('') : '<span class="muted">not used</span>';
        return '<tr data-index="' + index + '"><td><input type="checkbox"' +
            (P.files.dlChecked[f.path] ? ' checked' : '') + '></td>' +
            '<td class="dl-name" title="' + GUI.esc(f.path) + '"><span ' +
            'class="mono">' + GUI.esc(f.name) + '</span><div class="muted ' +
            'small">' + GUI.esc(f.rel) +
            '</div></td><td class="small nowrap">' +
            GUI.fmtTime(f.downloaded) + '</td><td><span class="pill dl-src-' +
            GUI.esc(f.source) + '">' + GUI.esc(f.source) + '</span></td>' +
            '<td class="mono small">' + GUI.esc(f.product || '-') + '</td>' +
            '<td class="num small nowrap">' + GUI.fmtBytes(f.size) + '</td>' +
            '<td class="dl-links small">' + links + '</td><td class="row-' +
            'actions nowrap"><button class="small" data-act="view">View' +
            '</button><button class="small danger" data-act="delete">' +
            'Delete...</button></td></tr>';
    }).join('');
    body.querySelectorAll('tr').forEach(function (tr) {
        var f = shown[Number(tr.getAttribute('data-index'))];
        tr.querySelector('input').onchange = function () {
            P.files.dlChecked[f.path] = this.checked;
        };
        tr.querySelector('[data-act="view"]').onclick = function () {
            GUI.viewFile(f.path);
        };
        tr.querySelector('[data-act="delete"]').onclick = function () {
            P.files.dlDelete([f]);
        };
    });
};

P.files.dlSelectAll = function (on) {
    P.files.dlShown().forEach(function (f) { P.files.dlChecked[f.path] = on; });
    document.querySelectorAll('#dl-body input[type=checkbox]')
        .forEach(function (box) { box.checked = on; });
};

P.files.dlDeleteSelected = function () {
    var data = P.files.downloads;
    var chosen = data ? data.files.filter(function (f) {
        return P.files.dlChecked[f.path]; }) : [];
    if (chosen.length === 0) { GUI.toast('Select downloaded files first');
                               return; }
    P.files.dlDelete(chosen);
};

P.files.dlLinksHtml = function (files, limit) {
    // the symlinks that break when these files are deleted (grouped by
    //   project)
    var links = [];
    files.forEach(function (f) { links = links.concat(f.links); });
    if (links.length === 0) {
        return {count: 0, html: '<p class="muted">No project links to ' +
                'these files - nothing breaks.</p>'};
    }
    var projects = {};
    links.forEach(function (link) {
        projects[link.project || '(outside projects)'] = true; });
    var names = Object.keys(projects).sort();
    var shown = links.slice(0, limit);
    var html = '<p class="notice warn small"><b>This breaks ' +
        names.length + ' project(s)</b> (' + names.map(GUI.esc).join(', ') +
        '): these ' + links.length + ' link(s) will point to missing files ' +
        'until the data are downloaded again (the next pogos_run of each ' +
        'project downloads them).</p><ul class="dl-break-list">' +
        shown.map(function (link) {
            return '<li><code>' + GUI.esc(link.path) + '</code><br><span ' +
                'class="muted small">' + GUI.esc(P.files.dlLinkText(link)) +
                '</span></li>';
        }).join('') + (links.length > shown.length ? '<li>... and ' +
        (links.length - shown.length) + ' more</li>' : '') + '</ul>';
    return {count: links.length, html: html};
};

P.files.dlDelete = function (files) {
    var size = files.reduce(function (sum, f) { return sum + f.size; }, 0);
    var list = files.slice(0, 8).map(function (f) {
        return '<li><code>' + GUI.esc(f.rel) + '</code></li>'; }).join('') +
        (files.length > 8 ? '<li>... and ' + (files.length - 8) +
         ' more</li>' : '');
    var broken = P.files.dlLinksHtml(files, 40);
    var html = '<p>Permanently delete ' + files.length + ' downloaded ' +
        'file(s) (' + GUI.fmtBytes(size) + '):</p><ul>' + list + '</ul>' +
        broken.html;
    var post = function () {
        GUI.post('api/pogos/downloads_delete', {
            files: files.map(function (f) { return f.path; }), confirm: true
        }).then(function (res) {
            GUI.toast(res.message, res.success ? 'ok' : 'bad');
            P.files.stats = {};
            P.files.loadDownloads();
        }).catch(GUI.fail);
    };
    var title = 'Delete ' + files.length + ' downloaded file(s)';
    if (broken.count === 0) {
        GUI.confirm(title, html, 'Delete').then(function (ok) {
            if (ok) { post(); } });
        return;
    }
    // breaking projects needs the word typed
    GUI.confirmTyped({title: title, word: 'DELETE', label: 'Delete',
                      html: html}).then(function (ok) {
        if (ok) { post(); } });
};

P.files.dlReset = function () {
    var data = P.files.downloads;
    if (!data || data.files.length === 0) {
        GUI.toast('Nothing downloaded');
        return;
    }
    var broken = P.files.dlLinksHtml(data.files, 60);
    GUI.confirmTyped({
        title: 'RESET: remove all downloaded data', word: 'RESET',
        label: 'Remove all downloaded data',
        html: '<p class="notice bad"><b>This deletes everything in</b> ' +
              '<code>' + GUI.esc(data.path) + '</code>: ' + data.nfiles +
              ' file(s), ' + GUI.fmtBytes(data.size) + '. Every project ' +
              'using downloaded data is broken until it is downloaded ' +
              'again.</p>' + broken.html +
              '<p class="muted">This cannot be undone.</p>'
    }).then(function (ok) {
        if (!ok) { return; }
        GUI.post('api/pogos/downloads_reset', {confirm: 'RESET'})
            .then(function (res) {
                GUI.toast(res.message, res.success ? 'ok' : 'bad');
                P.files.dlChecked = {};
                P.files.stats = {};
                P.files.loadDownloads();
            }).catch(GUI.fail);
    });
};

/* ==========================================================================
   Docs (full constant descriptions)
   ========================================================================== */
P.docs = {key: null, section: null, flavours: [], demoCatalog: null,
          demoOpen: {}};

P.docs.init = function () {
    P.$('docs-filter').oninput = P.debounce(P.docs.renderList, 150);
    P.$('docs-files-only').onchange = P.docs.renderList;
    ['docs-demo-object', 'docs-demo-search'].forEach(function (id) {
        P.$(id).oninput = P.debounce(P.docs.renderDemoCatalog, 120);
    });
    P.$('docs-demo-instrument').onchange = function () {
        P.docs.renderDemoModes();
        P.docs.renderDemoCatalog();
    };
    P.$('docs-demo-mode').onchange = P.docs.renderDemoCatalog;
    P.$('docs-mode').onchange = function () {
        P.docs.mode = this.value;
        P.docs.key = null;
        P.docs.renderList();
    };
    GUI.onTab('docs', P.docs.renderList);
    GUI.onTab('demos', function () {
        P.docs.loadDemoCatalog();
        if (P.docs.demoCatalog) { P.docs.renderDemoCatalog(); }
    });
};

P.docs.group = function (key) {
    // the list group of a key: the first two parts (e.g. SOSSISSE.GENERAL)
    var parts = key.split('.');
    return parts.length > 2 ? parts.slice(0, 2).join('.') : parts[0];
};

P.docs.inPrefixes = function (key, prefixes) {
    return prefixes.some(function (pre) {
        return key === pre || key.indexOf(pre + '.') === 0; });
};

P.docs.flavourKeys = function (name) {
    // the keys of one flavour ('' = all, '_other' = keys of no flavour)
    var keys = Object.keys(P.params).sort();
    var flavours = P.docs.flavours;
    if (!name) { return keys; }
    if (name === '_other') {
        return keys.filter(function (key) {
            return !flavours.some(function (fl) {
                return P.docs.inPrefixes(key, fl.prefixes); });
        });
    }
    var fl = flavours.filter(function (f) { return f.name === name; })[0];
    return fl ? keys.filter(function (key) {
        return P.docs.inPrefixes(key, fl.prefixes); }) : keys;
};

P.docs.renderFlavours = function () {
    // the flavour dropdown (grouped by reduction level)
    var select = P.$('docs-flavour');
    var flavours = P.docs.flavours;
    var current = P.docs.constFlavour();
    var levels = [];
    flavours.forEach(function (fl) {
        if (levels.indexOf(fl.level) < 0) { levels.push(fl.level); }
    });
    var opt = function (value, label, count) {
        return '<option value="' + GUI.esc(value) + '"' + (value === current ?
            ' selected' : '') + '>' + GUI.esc(label) + ' (' + count +
            ')</option>';
    };
    var html = opt('', 'All flavours', Object.keys(P.params).length);
    levels.forEach(function (level) {
        var opts = flavours.filter(function (fl) {
            return fl.level === level; }).map(function (fl) {
                var n = P.docs.flavourKeys(fl.name).length;
                return n ? opt(fl.name, fl.name === 'GENERAL' ?
                               'General (GLOBAL / RUN)' : fl.name, n) : '';
            }).join('');
        if (opts) { html += '<optgroup label="' + GUI.esc(level) + '">' +
                    opts + '</optgroup>'; }
    });
    var other = P.docs.flavourKeys('_other').length;
    if (flavours.length && other) {
        html += '<optgroup label="Other">' + opt('_other', 'Shared / other',
                                                 other) + '</optgroup>';
    }
    select.innerHTML = html;
    if (select.value !== current) { select.value = ''; }
};

P.docs.matches = function () {
    // the keys shown in the list (flavour + search + file only), by group
    var filter = P.$('docs-filter').value.toLowerCase();
    var filesOnly = P.$('docs-files-only').checked;
    var groups = {};
    P.docs.flavourKeys(P.$('docs-flavour').value).forEach(function (key) {
        var info = P.params[key];
        if (filesOnly && !info.file) { return; }
        if (filter && (key + ' ' + P.paramDescription(info, true))
            .toLowerCase().indexOf(filter) < 0) { return; }
        (groups[P.docs.group(key)] = groups[P.docs.group(key)] || [])
            .push(key);
    });
    return groups;
};

P.docs.renderConstList = function () {
    var holder = P.$('docs-list');
    if (Object.keys(P.params).length === 0) {
        holder.innerHTML = '<p class="muted">Loading the constant ' +
            'descriptions...</p>';
        return;
    }
    P.docs.renderFlavours();
    var groups = P.docs.matches();
    var names = Object.keys(groups).sort();
    P.$('docs-count').textContent = names.reduce(function (n, g) {
        return n + groups[g].length; }, 0) + ' constant(s) in ' +
        names.length + ' section(s)';
    holder.innerHTML = names.map(function (group) {
        return '<div class="doc-group' + (group === P.docs.section &&
            !P.docs.key ? ' active' : '') + '" data-group="' +
            GUI.esc(group) + '" title="Show every constant of ' +
            GUI.esc(group) + '"><span>' + GUI.esc(group) + '</span><span ' +
            'class="doc-group-n">' + groups[group].length + '</span></div>' +
            groups[group].map(function (key) {
                var info = P.params[key];
                return '<div class="doc-item' + (key === P.docs.key ?
                    ' active' : '') + '" data-key="' + GUI.esc(key) + '">' +
                    GUI.esc(key.substring(group.length + 1) || key) +
                    (info.file ? ' <span class="pill">file</span>' : '') +
                    '</div>';
            }).join('');
    }).join('') || '<p class="muted">No constants match.</p>';
    holder.querySelectorAll('.doc-item').forEach(function (el) {
        el.onclick = function () { P.docs.render(el.getAttribute('data-key'));
                                   P.docs.markActive(); };
    });
    holder.querySelectorAll('.doc-group').forEach(function (el) {
        el.onclick = function () {
            P.docs.renderGroup(el.getAttribute('data-group'));
            P.docs.markActive();
        };
    });
};

P.docs.markActive = function () {
    document.querySelectorAll('#docs-list .doc-item').forEach(function (el) {
        el.classList.toggle('active', el.getAttribute('data-key') ===
                            P.docs.key);
    });
    document.querySelectorAll('#docs-list .doc-group').forEach(function (el) {
        el.classList.toggle('active', !P.docs.key &&
                            el.getAttribute('data-group') === P.docs.section);
    });
};

P.docs.constHtml = function (key, level) {
    // one constant: name, pills, type / default line, description
    var info = P.params[key];
    var tag = level === 3 ? 'h3' : 'h2';
    return '<' + tag + ' class="mono doc-key">' + GUI.esc(key) + '</' + tag +
        '><div class="yaml-summary"><span class="pill">' +
        GUI.esc(info.kind || '') + '</span>' + (info.file ?
        '<span class="pill run">file constant</span>' : '') +
        (info.user ? '<span class="pill ok">user setting</span>' : '') +
        '</div><div class="yf-meta" style="margin:8px 0">' +
        GUI.esc(P.paramMeta(info)) + '</div><pre class="doc-text">' +
        GUI.esc(P.paramDescription(info, true)) + '</pre>';
};

P.docs.renderGroup = function (group) {
    // every constant of one section (e.g. EUREKA.GENERAL)
    P.docs.key = null;
    P.docs.section = group;
    var keys = P.docs.matches()[group] || Object.keys(P.params).filter(
        function (key) { return P.docs.group(key) === group; }).sort();
    var box = P.$('docs-detail');
    box.innerHTML = '<h2 class="mono">' + GUI.esc(group) + '</h2><div ' +
        'class="muted small">' + keys.length + ' constant(s) - click a ' +
        'name to show it on its own.</div>' + keys.map(function (key) {
            return '<div class="doc-entry" data-key="' + GUI.esc(key) + '">' +
                P.docs.constHtml(key, 3) + '</div>';
        }).join('');
    box.querySelectorAll('.doc-entry .doc-key').forEach(function (el) {
        el.onclick = function () {
            P.docs.render(el.parentNode.getAttribute('data-key'));
            P.docs.markActive();
        };
    });
    box.scrollTop = 0;
};

P.docs.render = function (key) {
    // the full description of one constant
    P.docs.key = key;
    P.docs.section = P.docs.group(key);
    var info = P.params[key];
    var box = P.$('docs-detail');
    if (!info) {
        box.innerHTML = '<p class="muted">Unknown constant ' + GUI.esc(key) +
            '</p>';
        return;
    }
    var inEdit = P.edit.outline && P.edit.outline.nodes.some(function (n) {
        return n.path.join('.') === key; });
    var group = P.docs.group(key);
    box.innerHTML = '<div class="doc-crumb"><a id="docs-to-group">' +
        GUI.esc(group) + '</a> &rsaquo;</div>' + P.docs.constHtml(key, 2) +
        (inEdit ? '<button class="primary" id="docs-to-edit">Show in Edit (' +
        GUI.esc(GUI.basename(P.edit.path)) + ')</button>' : '');
    P.$('docs-to-group').onclick = function () {
        P.docs.renderGroup(group);
        P.docs.markActive();
    };
    var btn = P.$('docs-to-edit');
    if (btn) {
        btn.onclick = function () {
            P.$('edit-filter').value = key;
            GUI.setTab('edit');
            P.edit.renderForm();
        };
    }
};

P.docs.popup = function (key) {
    // the full description of one constant in an overlay (the page under
    //   it stays where it was)
    if (!P.params[key]) {
        GUI.toast('No description for ' + key, 'bad');
        return;
    }
    GUI.dialog({id: 'docs-popup', title: 'Docs: ' + key,
                body: P.docs.constHtml(key, 2),
                buttons: [{label: 'Open in the Docs tab', onclick:
                           function (close) { close(); P.docs.show(key); }},
                          {label: 'Close', cls: 'primary'}]});
};

P.docs.show = function (key) {
    // open the Docs tab on one constant (in a flavour that shows it)
    GUI.setTab('docs');
    P.$('docs-filter').value = '';
    if (P.docs.menu !== 'constants') { P.docs.setMenu('constants'); }
    var flavour = P.docs.constFlavour();
    if (flavour && P.docs.flavourKeys(flavour).indexOf(key) < 0) {
        P.docs.stage = 'All';
    }
    P.docs.renderList();
    P.docs.render(key);
    P.docs.markActive();
    var el = document.querySelector('.doc-item[data-key="' +
                                    key.replace(/"/g, '\\"') + '"]');
    if (el) { el.scrollIntoView({block: 'center'}); }
};

/* ---- docs: menu (Algorithms / Constants), stage + flavour cards -------- */
// the stages of the cards (constants also have General / Other / All)
P.DOC_LEVELS = ['Pre-extraction', 'Extraction', 'Post-extraction'];

P.docs.setMenu = function (menu) {
    P.docs.menu = menu;
    GUI.store('docs-menu', menu);
    P.$('docs-menu-algorithms').classList.toggle('active',
                                                 menu === 'algorithms');
    P.$('docs-menu-constants').classList.toggle('active',
                                                menu === 'constants');
    P.$('docs-reference-view').style.display = '';
    P.$('docs-stage-row').style.display = '';
    P.$('docs-flavour-row').style.display = '';
    P.$('docs-mode-row').style.display = 'none';
    P.$('docs-files-label').style.display = menu === 'constants' ? '' :
        'none';
    P.$('docs-detail').innerHTML = '<p class="muted">Choose an entry on ' +
        'the left.</p>';
    P.docs.key = null;
    P.docs.section = null;
    if (menu === 'algorithms') { P.docs.loadAlgorithms(); }
    P.docs.renderList();
};

P.docs.openDemos = function () {
    GUI.setTab('demos');
};

P.docs.loadDemoCatalog = function (refresh) {
    if (P.docs.demoLoading) { return; }
    if (P.docs.demoCatalog && !refresh) { return; }
    P.docs.demoLoading = true;
    P.docs.demoCatalog = null;
    P.$('docs-demos-body').innerHTML = '<tr><td colspan="8" ' +
        'class="muted">Loading available demos...</td></tr>';
    var choices = P.setup.choices ? Promise.resolve(P.setup.choices) :
        GUI.get('api/pogos/setup_choices');
    Promise.all([GUI.get('api/pogos/demo_catalog',
                         refresh ? {refresh: '1'} : {}), choices])
        .then(function (results) {
            P.docs.demoLoading = false;
            P.docs.demoCatalog = results[0].demos || [];
            P.setup.choices = results[1];
            P.docs.renderDemoFilters();
            P.docs.renderDemoCatalog();
        }).catch(function (err) {
        P.docs.demoLoading = false;
        P.$('docs-demos-body').innerHTML = '<tr><td colspan="8">' +
            '<div class="notice bad">' + GUI.esc(err.message) +
            '</div></td></tr>';
    });
};

P.docs.renderDemoFilters = function () {
    var demos = P.docs.demoCatalog || [];
    var instruments = P.setup.choices ? P.setup.choices.instruments : [];
    P.$('docs-demo-instrument').innerHTML = '<option value="">All ' +
        'instruments</option>' + instruments.map(function (instrument) {
            var enabled = instrument.modes.some(function (mode) {
                return mode.enabled;
            });
            return '<option value="' + GUI.esc(instrument.name) + '"' +
                (enabled ? '' : ' disabled') + '>' + GUI.esc(instrument.name) +
                (enabled ? '' : ' (not yet supported)') + '</option>';
        }).join('');
    P.$('docs-demo-objects').innerHTML = demos.map(function (demo) {
        return '<option value="' + GUI.esc(demo.object) + '"></option>';
    }).filter(function (value, index, values) {
        return values.indexOf(value) === index;
    }).sort().join('');
    P.docs.renderDemoModes();
};

P.docs.renderDemoModes = function () {
    var instrumentName = P.$('docs-demo-instrument').value;
    var instruments = P.setup.choices ? P.setup.choices.instruments : [];
    var modes = [];
    instruments.forEach(function (instrument) {
        if (instrumentName && instrument.name !== instrumentName) { return; }
        instrument.modes.forEach(function (mode) {
            var parts = mode.name.split('.');
            var suffix = parts[parts.length - 1];
            var existing = modes.some(function (item) {
                return item.name === suffix && item.instrument ===
                    instrument.name;
            });
            if (!existing) {
                modes.push({name: suffix, fullName: mode.name,
                            label: mode.label, enabled: mode.enabled,
                            instrument: instrument.name});
            }
        });
    });
    P.$('docs-demo-mode').innerHTML = '<option value="">All modes</option>' +
        modes.map(function (mode) {
            var label = mode.label;
            if (!instrumentName && instruments.length > 1) {
                label = mode.instrument + ' / ' + label;
            }
            return '<option value="' + GUI.esc(mode.fullName) + '"' +
                (mode.enabled ? '' : ' disabled') + '>' + GUI.esc(label) +
                (mode.enabled ? '' : ' (not yet supported)') + '</option>';
        }).join('');
};

P.docs.demoSourceHtml = function (source) {
    var observation = source.source === 'mast' ? ' (PID ' + source.pid +
        ', observation ' + source.obsnumber + ')' : '';
    var files = (source.files || []).map(function (file) {
        return '<li><code>' + GUI.esc(file) + '</code></li>';
    }).join('');
    var urls = (source.urls || []).map(function (url) {
        return '<li><code>' + GUI.esc(url) + '</code></li>';
    }).join('');
    return '<div class="demo-source"><div><strong>' + GUI.esc(source.source) +
        '</strong>' + GUI.esc(observation) + (source.product ? ' <span ' +
        'class="pill">' + GUI.esc(source.product) + '</span>' : '') +
        ' <span class="mono muted small">' + GUI.esc(source.key) +
        '</span></div>' + (files ? '<ul>' + files + '</ul>' : '') +
        (urls ? '<div class="muted small">Source locations</div><ul>' +
         urls + '</ul>' : '') + '</div>';
};

P.docs.renderDemoCatalog = function () {
    var demos = P.docs.demoCatalog || [];
    var instrument = P.$('docs-demo-instrument').value;
    var mode = P.$('docs-demo-mode').value;
    var object = P.$('docs-demo-object').value.trim().toLowerCase();
    var query = P.$('docs-demo-search').value.trim().toLowerCase();
    var shown = demos.map(function (demo, index) {
        return {demo: demo, index: index};
    }).filter(function (entry) {
        var demo = entry.demo;
        var text = [demo.object, demo.instrument, demo.mode, demo.description,
                    (demo.keywords || []).join(' '),
                    (demo.flavours || []).join(' '),
                    (demo.observations || []).map(function (obs) {
                        return obs.pid + ' ' + obs.obsnumber;
                    }).join(' ')].join(' ').toLowerCase();
        return (!instrument || demo.instrument === instrument) &&
            (!mode || demo.instrument + '.' + demo.mode === mode) &&
            (!object || demo.object.toLowerCase().indexOf(object) >= 0) &&
            (!query || text.indexOf(query) >= 0);
    });
    P.$('docs-demo-count').textContent = shown.length + ' of ' + demos.length +
        ' available demo(s)';
    P.$('docs-demos-body').innerHTML = shown.map(function (entry) {
        var demo = entry.demo;
        var open = !!P.docs.demoOpen[entry.index];
        var levelFlavours = function (level, kind) {
            var selection = demo.setup_selection || {};
            var items = (selection[level] || []);
            return items.map(function (flavour) {
                return '<span class="pill demo-level-pill demo-level-' + kind +
                    '">' + GUI.esc(flavour) + '</span>';
            }).join(' ') || '<span class="muted">-</span>';
        };
        var observations = (demo.observations || []).map(function (obs) {
            return '<code>' + obs.pid + ' / ' + obs.obsnumber + '</code>';
        }).join('<br>') || '<span class="muted">-</span>';
        var row = '<tr class="demo-catalog-row"><td><strong>' +
            GUI.esc(demo.object) + '</strong><div class="muted small">' +
            GUI.esc(demo.description || '') + '</div></td><td class="mono">' +
            GUI.esc(demo.instrument) + '</td><td class="mono">' +
            GUI.esc(demo.mode) + '</td><td>' + observations +
            '</td><td><div class="demo-flavours">' +
            levelFlavours('Pre-extraction', 'pre') + '</div></td>' +
            '<td><div class="demo-flavours">' +
            levelFlavours('Extraction', 'extract') + '</div></td>' +
            '<td><div class="demo-flavours">' +
            levelFlavours('Post-extraction', 'post') + '</div></td>' +
            '<td class="demo-expand-cell"><div class="demo-row-actions">' +
            '<button class="primary small" data-demo-setup="' + entry.index +
            '">Setup POGOS</button><button class="demo-expand small" ' +
            'data-demo-index="' + entry.index + '" title="' +
            (open ? 'Hide input details' : 'Show input details') + '" ' +
            'aria-expanded="' + open + '">' + (open ? '&minus;' : '+') +
            '</button></div></td></tr>';
        if (open) {
            row += '<tr class="demo-detail-row"><td colspan="8"><div ' +
                'class="demo-detail-head">Input files and sources</div>' +
                ((demo.sources || []).map(P.docs.demoSourceHtml).join('') ||
                 '<div class="muted">No input source metadata.</div>') +
                '</td></tr>';
        }
        return row;
    }).join('');
    if (shown.length === 0) {
        var selection = mode || instrument;
        var text = selection && !object && !query ?
            'No demos are currently available for ' + selection + '.' :
            'No demos match these filters.';
        P.$('docs-demos-body').innerHTML = '<tr><td colspan="8" ' +
            'class="muted">' + GUI.esc(text) + '</td></tr>';
    }
    P.$('docs-demos-body').querySelectorAll('[data-demo-index]')
        .forEach(function (button) {
            button.onclick = function () {
                var index = this.getAttribute('data-demo-index');
                P.docs.demoOpen[index] = !P.docs.demoOpen[index];
                P.docs.renderDemoCatalog();
            };
        });
    P.$('docs-demos-body').querySelectorAll('[data-demo-setup]')
        .forEach(function (button) {
            button.onclick = function () {
                var index = Number(this.getAttribute('data-demo-setup'));
                P.setup.fromDemo(P.docs.demoCatalog[index]);
            };
        });
};

P.docs.stages = function () {
    // the stage cards of the current menu
    if (P.docs.menu === 'algorithms') { return P.DOC_LEVELS.slice(); }
    return ['All', 'General'].concat(P.DOC_LEVELS).concat(['Other']);
};

P.docs.flavourList = function (stage) {
    // the flavour cards of a stage: [{name, count, disabled}]
    if (P.docs.menu === 'algorithms') {
        var data = P.docs.algo;
        if (!data) { return []; }
        return data.flavours.filter(function (fl) {
            return fl.level === stage; }).map(function (fl) {
                return {name: fl.name, disabled: !Object.keys(fl.plans)
                        .length};
            });
    }
    if (['All', 'General', 'Other'].indexOf(stage) >= 0) { return []; }
    return P.docs.flavours.filter(function (fl) {
        return fl.level === stage; }).map(function (fl) {
            var count = P.docs.flavourKeys(fl.name).length;
            return {name: fl.name, count: count, disabled: count === 0};
        });
};

P.docs.constFlavour = function () {
    // the constants filter value of the chosen stage / flavour
    var stage = P.docs.stage;
    if (stage === 'All') { return ''; }
    if (stage === 'General') { return 'GENERAL'; }
    if (stage === 'Other') { return '_other'; }
    return P.docs.flav || '';
};

P.docs.renderPick = function () {
    // the stage and flavour cards (and the instrument mode selector)
    var stages = P.docs.stages();
    if (stages.indexOf(P.docs.stage) < 0) { P.docs.stage = stages[0]; }
    var chip = function (value, label, active, disabled, extra) {
        return '<button class="chip' + (active ? ' active' : '') + '"' +
            (disabled ? ' disabled' : '') + ' data-chip="' +
            GUI.esc(value) + '">' + GUI.esc(label) + (extra ? ' <span ' +
            'class="chip-n">' + extra + '</span>' : '') + '</button>';
    };
    P.$('docs-stages').innerHTML = stages.map(function (stage) {
        return chip(stage, stage, stage === P.docs.stage, false, null);
    }).join('');
    var flavours = P.docs.flavourList(P.docs.stage);
    var usable = flavours.filter(function (fl) { return !fl.disabled; });
    if (!flavours.some(function (fl) {
        return fl.name === P.docs.flav && !fl.disabled; })) {
        P.docs.flav = usable.length ? usable[0].name : null;
    }
    P.$('docs-flavours').innerHTML = flavours.length ? flavours.map(
        function (fl) {
            return chip(fl.name, fl.name, fl.name === P.docs.flav,
                        fl.disabled, fl.disabled ? 'none' :
                        (fl.count === undefined ? null : fl.count));
        }).join('') : '<span class="muted small">' + (P.docs.menu ===
        'algorithms' && !P.docs.algo ? 'loading...' : (P.docs.stage ===
        'All' ? 'every constant' : P.docs.stage === 'Other' ?
        'constants shared by several flavours' : P.docs.stage ===
        'General' ? 'GLOBAL / RUN' : '-')) + '</span>';
    P.$('docs-stages').querySelectorAll('[data-chip]').forEach(function (b) {
        b.onclick = function () {
            P.docs.stage = b.getAttribute('data-chip');
            GUI.store('docs-stage', P.docs.stage);
            P.docs.key = null;
            P.docs.renderList();
        };
    });
    P.$('docs-flavours').querySelectorAll('[data-chip]').forEach(function (b) {
        b.onclick = function () {
            P.docs.flav = b.getAttribute('data-chip');
            GUI.store('docs-flav', P.docs.flav);
            P.docs.key = null;
            P.docs.renderList();
        };
    });
    // instrument modes (algorithms whose steps depend on the mode)
    var row = P.$('docs-mode-row');
    var plans = P.docs.menu === 'algorithms' ? P.docs.plansOf(P.docs.flav) :
        null;
    var modes = plans ? Object.keys(plans).filter(Boolean) : [];
    row.style.display = modes.length ? '' : 'none';
    if (modes.length) {
        if (modes.indexOf(P.docs.mode) < 0) { P.docs.mode = modes[0]; }
        P.$('docs-mode').innerHTML = modes.map(function (mode) {
            return '<option' + (mode === P.docs.mode ? ' selected' : '') +
                '>' + GUI.esc(mode) + '</option>';
        }).join('');
    }
};

P.docs.renderList = function () {
    if (!P.docs.menu) {
        P.docs.menu = GUI.recall('docs-menu', 'algorithms');
        P.docs.stage = GUI.recall('docs-stage', null);
        P.docs.flav = GUI.recall('docs-flav', null);
        P.docs.setMenu(P.docs.menu);
        return;
    }
    P.docs.renderPick();
    if (P.docs.menu === 'constants') {
        P.docs.renderFlavours();
        P.$('docs-flavour').value = P.docs.constFlavour();
        P.docs.renderConstList();
    } else {
        P.docs.renderAlgoList();
    }
};

/* ---- docs: algorithms ---------------------------------------------------- */
P.docs.loadAlgorithms = function () {
    if (P.docs.algo || P.docs.algoLoading) { return; }
    P.docs.algoLoading = true;
    P.$('docs-list').innerHTML = '<p class="muted">Reading the algorithm ' +
        'steps of every flavour (loads the reduction packages - a few ' +
        'seconds the first time)...</p>';
    GUI.get('api/pogos/algorithms').then(function (data) {
        P.docs.algoLoading = false;
        P.docs.algo = data;
        if (P.docs.menu === 'algorithms') { P.docs.renderList(); }
    }).catch(function (err) {
        P.docs.algoLoading = false;
        P.$('docs-list').innerHTML = '<div class="notice bad">' +
            GUI.esc(err.message) + '</div>';
    });
};

P.docs.plansOf = function (name) {
    var data = P.docs.algo;
    if (!data || !name) { return null; }
    var fl = data.flavours.filter(function (f) { return f.name === name; })[0];
    return fl ? fl.plans : null;
};

P.docs.currentPlan = function () {
    var plans = P.docs.plansOf(P.docs.flav);
    if (!plans) { return []; }
    return plans[P.docs.mode] || plans[''] || plans[Object.keys(plans)[0]] ||
        [];
};

P.docs.algoNode = function (index) {
    // a plan node from its index path ("0.2.1")
    var nodes = P.docs.currentPlan();
    var node = null;
    var names = [];
    index.split('.').forEach(function (part) {
        node = nodes[Number(part)];
        names.push(node.name);
        nodes = node.children;
    });
    return {node: node, names: names};
};

P.docs.renderAlgoList = function () {
    var holder = P.$('docs-list');
    if (!P.docs.algo) { P.docs.loadAlgorithms(); return; }
    var filter = P.$('docs-filter').value.toLowerCase();
    var count = 0;
    var rows = [];
    var walk = function (nodes, prefix, depth) {
        nodes.forEach(function (node, it) {
            var index = prefix ? prefix + '.' + it : String(it);
            var text = (node.name + ' ' + (node.func || '') + ' ' +
                        (node.desc || '')).toLowerCase();
            var start = rows.length;
            walk(node.children, index, depth + 1);
            var inner = rows.length > start;
            if (filter && text.indexOf(filter) < 0 && !inner) { return; }
            count++;
            rows.splice(start, 0, '<div class="algo-item' +
                (node.children.length ? ' algo-group' : '') +
                (index === P.docs.key ? ' active' : '') + '" data-algo="' +
                index + '" style="padding-left:' + (depth * 14 + 8) +
                'px">' + GUI.esc(node.name) + (node.loop ? ' <span ' +
                'class="pill">each item</span>' : '') + '</div>');
        });
    };
    walk(P.docs.currentPlan(), '', 0);
    P.$('docs-count').textContent = count + ' step(s)' + (P.docs.flav ?
        ' - ' + P.docs.flav : '');
    holder.innerHTML = rows.join('') || '<p class="muted">' + (P.docs.flav ?
        'No steps match.' : 'This stage has no flavour with steps.') +
        '</p>';
    holder.querySelectorAll('[data-algo]').forEach(function (el) {
        el.onclick = function () {
            P.docs.renderAlgo(el.getAttribute('data-algo'));
        };
    });
};

P.docs.codeCache = {};

P.docs.funcInfo = function (func) {
    // the source + docstring of a function (cached promise)
    if (!func) { return Promise.resolve(null); }
    if (!P.docs.codeCache[func]) {
        P.docs.codeCache[func] = GUI.get('api/code', {func: func});
    }
    return P.docs.codeCache[func];
};

P.docs.algoEntryHtml = function (node, index, level) {
    // one step: name, function, description (filled in later), code
    var tag = level === 3 ? 'h3' : 'h2';
    return '<' + tag + ' class="algo-name' + (level === 3 ? ' link' : '') +
        '" data-algo-go="' + index + '">' + GUI.esc(node.name) + '</' + tag +
        '><div class="yaml-summary">' + (node.loop ? '<span class="pill ' +
        'run">repeated for every item</span>' : '') + (node.children.length ?
        '<span class="pill">' + node.children.length + ' sub-step(s)' +
        '</span>' : '') + (node.desc ? '<span class="pill ok">' +
        'description</span>' : '') + '</div>' + (node.func ? '<div ' +
        'class="mono small algo-func">' + GUI.esc(node.func) + '</div>' : '') +
        '<pre class="doc-text" data-algo-desc="' + index + '">' +
        (node.desc ? GUI.esc(node.desc) : '<span class="muted">' +
         (node.func ? 'Loading the docstring...' : 'No description.') +
         '</span>') + '</pre>' + (node.func ? '<details class="algo-code" ' +
        'data-algo-code="' + index + '"><summary>Code</summary><div ' +
        'class="muted small">Loading...</div></details>' : '');
};

P.docs.renderAlgo = function (index) {
    // a step (and every sub-step of it) in the detail panel
    P.docs.key = index;
    var found = P.docs.algoNode(index);
    var node = found.node;
    var box = P.$('docs-detail');
    var html = '<div class="doc-crumb">' + GUI.esc(P.docs.flav) +
        (P.docs.mode ? ' (' + GUI.esc(P.docs.mode) + ')' : '') + ' &rsaquo; ' +
        found.names.slice(0, -1).map(GUI.esc).join(' &rsaquo; ') +
        '</div>' + P.docs.algoEntryHtml(node, index, 2);
    node.children.forEach(function (child, it) {
        html += '<div class="doc-entry">' + P.docs.algoEntryHtml(
            child, index + '.' + it, 3) + '</div>';
    });
    box.innerHTML = html;
    box.scrollTop = 0;
    // descriptions: XXXX_DESC, else the docstring of XXXX_FUNC
    box.querySelectorAll('[data-algo-desc]').forEach(function (pre) {
        var item = P.docs.algoNode(pre.getAttribute('data-algo-desc')).node;
        if (item.desc || !item.func) { return; }
        P.docs.funcInfo(item.func).then(function (info) {
            pre.innerHTML = info && info.doc ? GUI.esc(info.doc) +
                '<div class="muted small algo-src">(docstring of the ' +
                'function - no description written for this step)</div>' :
                '<span class="muted">' + GUI.esc(info && info.error ?
                info.error : 'No docstring.') + '</span>';
        }).catch(function () { return null; });
    });
    // the code loads when it is opened
    box.querySelectorAll('[data-algo-code]').forEach(function (det) {
        det.addEventListener('toggle', function () {
            if (!det.open || det.getAttribute('data-loaded')) { return; }
            det.setAttribute('data-loaded', '1');
            var item = P.docs.algoNode(det.getAttribute('data-algo-code'))
                .node;
            P.docs.funcInfo(item.func).then(function (info) {
                det.querySelector('div').outerHTML = '<div>' +
                    P.status.codeHtml(info, info.line) + '</div>';
                P.status.wireCopy(det);
            }).catch(GUI.fail);
        });
    });
    box.querySelectorAll('[data-algo-go]').forEach(function (el) {
        if (el.getAttribute('data-algo-go') === index) { return; }
        el.onclick = function () {
            P.docs.renderAlgo(el.getAttribute('data-algo-go'));
        };
    });
    document.querySelectorAll('#docs-list [data-algo]').forEach(function (el) {
        el.classList.toggle('active', el.getAttribute('data-algo') === index);
    });
};

/* ==========================================================================
   start up
   ========================================================================== */
document.addEventListener('DOMContentLoaded', function () {
    // consoles (one per page) and the processes table
    new GUI.Console('setup', 'console-setup', {title: 'Console (pogos_setup)',
                                                onDone: P.setup.done});
    new GUI.Console('edit', 'console-edit', {title: 'Console (pogos_edit)',
                                              onDone: function () {
                                                  P.loadYamls(); }});
    new GUI.Console('run', 'console-run', {title: 'Console (pogos_run)'});
    new GUI.Console('actions', 'console-actions',
                    {title: 'Console (pogos_config / pogos_reset)',
                     onDone: P.act.done});
    new GUI.Console('developer', 'console-developer',
                    {title: 'Console (pogos_run_demos)'});
    new GUI.Processes('processes', {tab: 'processes'});
    P.setup.init();
    P.edit.init();
    P.plots.init();
    P.files.init();
    P.docs.init();
    P.status.init();
    P.run.init();
    P.stream.init();
    P.$('batch-submit').onchange = P.run.previewBatch;
    GUI.onDataChange(function () { if (P.path) { P.loadYamls(); } });
    // the server state tells us the POGOS path (e.g. --path)
    GUI.onState = function (state) {
        if (state.path && state.path !== P.path) {
            P.pathOpened(state.path, null);
        } else if (!state.path && P.path) {
            // the worker restarted without a path
            P.path = null;
            P.setLocked(true);
        }
    };
    P.$('pogos-path').value = POGOS_INITIAL_PATH || GUI.recall('path', '');
    P.$('pogos-path').onkeydown = function (ev) {
        if (ev.key === 'Enter') { P.applyPath(); }
    };
    P.setLocked(!POGOS_INITIAL_PATH);
    if (POGOS_INITIAL_PATH) { P.pathOpened(POGOS_INITIAL_PATH, null); }
    else { P.autoOpenPath(GUI.recall('path', '')); }
    P.$('setup-data-path').value = POGOS_INITIAL_PATH || '';
    GUI.onTab('setup', function () {
        if (!P.$('setup-data-path').value) { P.setup.useGlobalPath(); }
    });
    P.loadParams();
    // deep links: #edit:/path/to.yaml or #run:/path/to.yaml
    var link = /^#(edit|run|actions):(.+)$/.exec(location.hash);
    if (link) { history.replaceState(null, '', '#' + link[1]); }
    GUI.init('info');
    if (link && P.path) {
        var target = decodeURIComponent(link[2]);
        P.loadYamls().then(function () {
            if (link[1] === 'edit') { P.edit.open(target); }
            else {
                var id = link[1] === 'run' ? 'run-select' : 'act-select';
                P.selectYaml(id, target);
                P[link[1] === 'run' ? 'run' : 'act'].selected();
            }
        });
    }
});
