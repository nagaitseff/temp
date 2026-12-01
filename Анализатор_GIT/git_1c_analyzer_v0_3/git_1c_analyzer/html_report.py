"""Offline HTML timelines for file history and release status."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from html import escape

from git_1c_analyzer import build_analysis, display_work, parse_work, resolve_file, shell_command
from master_history import Arrival, MasterHistory, WorkNumbers, read_master_history


STYLE = """
:root{color-scheme:light;font:15px/1.5 system-ui,-apple-system,'Segoe UI',Arial,sans-serif;color:#202938}
*{box-sizing:border-box}body{background:#f6f8fb;margin:0;padding:36px 16px}
main{max-width:1120px;margin:auto}h1{font-size:30px;line-height:1.2;margin:0 0 10px}
h2{font-size:20px;margin:28px 0 10px}.sub{color:#586579;margin:0 0 18px}
.wrap{background:#fff;border:1px solid #dce2ea;border-radius:12px;overflow-x:auto}
table{width:100%;border-collapse:collapse;text-align:left}th,td{padding:12px 16px;border-bottom:1px solid #e9edf2}
th{background:#eef2f6;color:#3c4758;font-weight:650;white-space:nowrap}tr:last-child td{border:0}
td:first-child,time{white-space:nowrap;font-variant-numeric:tabular-nums}
code{font:12px/1.5 ui-monospace,'Cascadia Code',Consolas,monospace;overflow-wrap:anywhere;user-select:all}
tr.target{background:#eef4ff}tr.late{background:#fff0ef}tr:target{outline:2px solid #2263aa;outline-offset:-2px}
a{color:#155da1;text-decoration:none}a:hover{text-decoration:underline}
.note{color:#536174;font-size:13px;margin:12px 0}
pre{overflow-x:auto;padding:16px;background:#eaf0f7;border-radius:8px;font-size:12px}
.release{background:#fff;border:1px solid #dce2ea;border-left:4px solid #64748b;border-radius:10px;padding:14px 16px;margin:12px 0}
.release.found{border-left-color:#237244}.release p{margin:4px 0 0}
.release strong{font-size:16px}.release.found strong{color:#1b633b}
.file{border:1px solid #dce2ea;border-radius:10px;background:white;margin:8px 0}
.file summary{padding:12px 16px;cursor:pointer;font-weight:600;overflow-wrap:anywhere}
.file[open] summary{border-bottom:1px solid #e9edf2}.count{color:#59687a;font-size:13px;font-weight:400;margin-left:8px}
.timeline{list-style:none;margin:14px 16px 17px 28px;padding:0 0 0 16px;border-left:2px solid #dce5f0}
.timeline li{position:relative;margin:8px 0;padding:7px 10px;border-radius:7px;background:#f6f8fb}
.timeline li:before{content:"";position:absolute;left:-23px;top:15px;width:9px;height:9px;background:#798da3;border:2px solid white;border-radius:50%}
.timeline li.target{background:#edf4ff}.timeline li.target:before{background:#2067ac}
.timeline li.late{background:#fff0ef}.timeline li.late:before{background:#ae2720}
.event-top{display:flex;gap:4px 12px;flex-wrap:wrap;align-items:baseline}
.event-top time{color:#4e5d71;font-size:13px}.event-top code{font-size:12px}.route{font-weight:650}
.event-meta{font-size:13px;margin-top:3px;color:#536174}.event-meta span+span:before{content:" · "}
.ok{color:#1b683b}.late-text{color:#9d2420;font-weight:650}
@media(max-width:680px){body{padding:16px 8px}h1{font-size:24px}th,td{padding:9px 8px;font-size:13px}
.timeline{margin-left:22px;padding-left:12px}.timeline li:before{left:-19px}}
"""


def date_value(iso: str) -> datetime:
    return datetime.fromisoformat(iso)


def display_date(iso: str) -> str:
    return date_value(iso).astimezone().strftime("%d.%m.%Y %H:%M:%S")


def date_html(iso: str) -> str:
    return f'<time datetime="{escape(iso)}">{escape(display_date(iso))}</time>'


def release_text(arrival: Arrival, target: str) -> str:
    return f"→ {target} · {display_date(arrival.integration.date)} · {arrival.integration.sha[:10]}"


def render_release(number: str, target: str, master: MasterHistory) -> str:
    arrival = master.by_number.get(number)
    if not arrival:
        message = "История клона ограничена" if master.shallow else "Номер в истории ветки не найден"
        return (f'<section class="release"><strong>{escape(target)} · {escape(number)}</strong>'
                f'<p>{escape(message)}.</p></section>')
    integration = arrival.integration
    evidence = f"{arrival.match} · {arrival.evidence.sha[:10]} · {arrival.evidence.subject}"
    return (f'<section class="release found"><strong>{escape(target)} · {escape(number)} закрыт</strong>'
            f'<p>Первое попадание · {date_html(integration.date)} · <code>{integration.sha}</code></p>'
            f'<p class="note">{escape(evidence)}</p></section>')


def release_status(event, number: str | None, master: MasterHistory, target: str) -> list[tuple[str, str]]:
    status = []
    if master.late_upload(event, number):
        status.append(("late-text", "Выгрузка после закрытия номера"))
    arrival = master.by_source.get(event.sha)
    if arrival:
        status.append(("ok", release_text(arrival, target)))
    elif number in master.by_number:
        closure = master.by_number[number].integration
        status.append(("ok", f"Номер закрыт в {target} · {display_date(closure.date)}"))
    elif number:
        status.append(("", f"Номер в {target} не найден"))
    return status


def status_html(items: list[tuple[str, str]]) -> str:
    return "".join(f'<span class="{style}">{escape(text)}</span>' for style, text in items)


def row_class(event, target_shas: set[str], number: str | None, master: MasterHistory) -> str:
    if master.late_upload(event, number):
        return ' class="late"'
    return ' class="target"' if event.sha in target_shas else ""


def render_graph(groups: dict, source: str, target_shas: set[str], statuses: dict,
                 numbers: dict, master: MasterHistory) -> str:
    if not groups:
        return ""
    parts = ['<h2>Граф слияний по файлам</h2>'
             '<p class="note">Сверху вниз — порядок в истории исходной ветки. '
             'Соседние события меняли один файл.</p>']
    for i, (path, events) in enumerate(sorted(groups.items()), 1):
        opened = " open" if i == 1 else ""
        parts.append(f'<details class="file"{opened}><summary>{escape(path)}'
                     f'<span class="count">({len(events)})</span></summary><ol class="timeline">')
        for event in events:
            route = f"{event.branch} → {source}" if event.branch else source
            classes = row_class(event, target_shas, numbers.get(event.sha), master)
            labels = list(statuses[event.sha])
            if event.sha in target_shas:
                labels.insert(0, ("", "Выбранная работа"))
            if not event.branch and event.subject:
                labels.insert(0, ("", event.subject))
            parts.append(f'<li{classes}><div class="event-top"><span class="route">{escape(route)}</span>'
                         f'{date_html(event.date)}<a href="#event-{event.sha}" title="Найти полный SHA в таблице">'
                         f'<code>{event.sha[:10]}</code></a></div>'
                         f'<div class="event-meta">{status_html(labels)}</div></li>')
        parts.append('</ol></details>')
    return "".join(parts)


def render_html_report(mode: str, query: str, repo, config: dict, events) -> tuple[str, str]:
    targets = []
    related = []
    notes = []
    detail = {}
    query_number = None
    if mode in ("work", "plan"):
        query_number, names = parse_work(query, config.get("work", {}).get("patterns", []))
        targets, paths, related, detail = build_analysis(repo, events, names)
        title = ("Кандидаты на перенос" if mode == "plan" else "История работы") + f" {query}"
        notes.append(f"Выгрузок работы: {len(targets)} · Файлов: {len(paths)}")
    elif mode == "file":
        path = resolve_file(query, repo, config)
        touched = repo.events_touching({path})
        related = [e for e in events if e.sha in touched]
        detail = {e.sha: {path} for e in related}
        title = "История файла"
        notes.append(path)
    else:
        raise ValueError("Неизвестный режим")

    matcher = WorkNumbers(config)
    numbers = {e.sha: matcher.develop_number(e) for e in related}
    wanted_numbers = {number for number in numbers.values() if number}
    if query_number:
        wanted_numbers.add(query_number)
    master = read_master_history(repo, matcher, wanted_numbers, related)
    statuses = {e.sha: release_status(e, numbers[e.sha], master, repo.target) for e in related}
    late_count = sum(master.late_upload(e, numbers[e.sha]) for e in related)
    if late_count:
        notes.append(f"Выгрузок после закрытия номера: {late_count}. Для доработок используйте новый номер в fix/ или feature/.")
    if master.shallow:
        notes.append("Доступна только часть истории клона. Дата закрытия может быть неполной.")

    plan_entries = []
    if mode == "plan" and targets:
        if query_number in master.by_number:
            notes.append(f"Номер {query_number} закрыт в {repo.target}. Для переноса доработки нужен новый номер.")
        else:
            cutoff_at = max(e.index for e in targets)
            base = repo.merge_base()
            base_entry = next((e for e in events if e.sha == base), None)
            if base_entry is None:
                notes.append(f"Общий предок {repo.target}/{repo.source} за пределами выбранного списка: "
                             "автоматический план переноса не строится.")
            else:
                plan_entries = [e for e in related if base_entry.index < e.index <= cutoff_at
                                and numbers[e.sha] not in master.by_number and e.sha not in master.by_source]
                plan_entries.sort(key=lambda e: e.index)
                notes.append("Команды ниже — только кандидаты; совпадение файла не доказывает зависимость.")

    target_shas = {e.sha for e in targets}
    groups = defaultdict(list)
    for e in sorted(related, key=lambda entry: entry.index):
        for path in detail.get(e.sha, ()):
            groups[path].append(e)
    graph = render_graph(groups, repo.source, target_shas, statuses, numbers, master)

    trs = []
    for e in sorted(related, key=lambda entry: (date_value(entry.date), entry.index), reverse=True):
        label = e.branch or e.subject or display_work(e)
        classes = row_class(e, target_shas, numbers[e.sha], master)
        trs.append(f'<tr id="event-{e.sha}"{classes}><td>{date_html(e.date)}</td><td>{escape(label)}</td>'
                   f'<td><code title="Полный SHA">{e.sha}</code></td><td class="event-meta">'
                   f'{status_html(statuses[e.sha]) or "—"}</td></tr>')
    if not trs:
        trs.append('<tr><td colspan="4">За выбранный период совпадений нет.</td></tr>')

    from_date = repo.cutoff.astimezone().strftime("%d.%m.%Y") if repo.cutoff else "—"
    mode_label = "только merge-коммиты" if repo.only_merge_commits else "merge + обычные коммиты"
    period = f"{repo.source} · с {from_date} · {mode_label}"
    note_html = "".join(f'<p class="note">{escape(n)}</p>' for n in notes)
    release_html = render_release(query_number, repo.target, master) if query_number else ""
    explanation = (f"Время — дата коммиттера Git. Состояние проверено по {repo.target} "
                   f"на {master.tip[:10]}. Чтобы искать номер в объединённом релизном коммите, "
                   "укажите его в сообщении или сохраните исходный SHA.")
    plan_html = ""
    if plan_entries:
        cmds = "\n".join(shell_command(e, eligible=True) for e in plan_entries)
        plan_html = '<h2>Кандидатные команды от старых к новым</h2><pre>' + escape(cmds) + '</pre>'
    html = (f'<!doctype html><html lang="ru"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{escape(title)}</title><style>{STYLE}</style></head><body><main>'
            f'<h1>{escape(title)}</h1><p class="sub">{escape(period)}</p>'
            + release_html + note_html + graph
            + '<h2>Журнал слияний</h2><div class="wrap"><table><thead><tr><th>Дата слияния / коммита</th>'
            f'<th>Работа</th><th>SHA</th><th>{escape(repo.target)}</th></tr></thead><tbody>'
            + "".join(trs) + '</tbody></table></div>'
            + f'<p class="note">{escape(explanation)}</p>' + plan_html + '</main></body></html>')
    return html, f"Событий: {len(related)}; период: с {from_date}; only_merge_commits={str(repo.only_merge_commits).lower()}"
