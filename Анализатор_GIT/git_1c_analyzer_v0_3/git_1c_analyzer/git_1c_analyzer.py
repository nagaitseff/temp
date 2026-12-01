#!/usr/bin/env python3
"""Read-only Git first-parent integration history analyzer for 1C repositories.

Python >=3.11; Git executable must be on PATH. No third-party dependencies.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import calendar
from collections import defaultdict
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tomllib


@dataclass(frozen=True)
class Entry:
    sha: str
    parents: tuple[str, ...]
    subject: str
    date: str
    branch: str | None
    index: int

    @property
    def kind(self) -> str:
        if len(self.parents) > 1:
            return "merge"
        return "обычный/FF" if self.parents else "корневой"


class GitError(RuntimeError):
    pass


class Repo:
    def __init__(self, path: Path, source: str, target: str):
        self.path = path
        self.source = source
        self.target = target
        self.cutoff: datetime | None = None
        self.only_merge_commits = False
        if not self.path.is_dir():
            raise GitError(f"Каталог не найден: {path}")
        self.run("rev-parse", "--show-toplevel")
        self.run("rev-parse", "--verify", f"{source}^{{commit}}")
        self.run("rev-parse", "--verify", f"{target}^{{commit}}")
        actual_root = Path(self.run("rev-parse", "--show-toplevel").strip()).resolve()
        if actual_root != self.path.resolve():
            raise GitError(f"Ожидался корень репозитория {path}, фактически {actual_root}")

    def run_bytes(self, *args: str) -> bytes:
        env = os.environ.copy()
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["GIT_PAGER"] = "cat"
        cp = subprocess.run(
            ["git", "-C", str(self.path), "--no-pager", *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        if cp.returncode:
            raise GitError(f"git {' '.join(args[:5])}: {cp.stderr.decode('utf-8', 'replace').strip()}")
        return cp.stdout

    def run(self, *args: str) -> str:
        return self.run_bytes(*args).decode("utf-8", "replace")

    def mainline(self, merge_pattern: re.Pattern[str], cutoff: datetime | None = None,
                 only_merge_commits: bool = False) -> list[Entry]:
        self.cutoff = cutoff
        self.only_merge_commits = only_merge_commits
        return self.read_mainline(self.source, merge_pattern, cutoff, only_merge_commits)

    def read_mainline(self, ref: str, merge_pattern: re.Pattern[str], cutoff: datetime | None = None,
                      only_merge_commits: bool = False) -> list[Entry]:
        args = ["log", "--first-parent", "--reverse", "--format=%H%x1f%P%x1f%s%x1f%cI"]
        if cutoff is not None:
            args.append("--since=" + cutoff.isoformat())
        if only_merge_commits:
            args.append("--merges")
        raw = self.run(*args, ref)
        result = []
        for line in raw.splitlines():
            if not line.strip():
                continue
            parts = line.split("\x1f")
            if len(parts) != 4:
                raise GitError("Неожиданный формат git log")
            sha, parents, subject, date = parts
            matched = merge_pattern.search(subject)
            branch = matched.group("branch") if matched and len(parents.split()) > 1 else None
            result.append(Entry(sha, tuple(parents.split()), subject, date, branch, len(result)))
        return result

    def diff_paths(self, e: Entry, paths: list[str] | None = None) -> set[str]:
        """Tree delta against first parent (both old & new names for renames).

        Path-restricted mode intentionally disables rename detection; both deleted and
        added paths remain visible when paths are explicitly requested.
        """
        if not e.parents:
            raw = self.run_bytes("diff-tree", "--root", "--no-commit-id", "--name-only", "-r", "-z", e.sha)
        elif paths:
            raw = self.run_bytes("diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", e.parents[0], e.sha, "--", *paths)
        else:
            raw = self.run_bytes("diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", e.parents[0], e.sha)
        return {s.decode("utf-8", "replace") for s in raw.split(b"\0") if s}

    def events_touching(self, paths: set[str]) -> set[str]:
        """One path-limited `git log` per OS-safe chunk, never one Git process per file."""
        if not paths:
            return set()
        found = set()
        chunk = []
        size = 0
        for path in sorted(paths):
            if size + len(path) + 5 > 7000 and chunk:
                found.update(self._log_paths(chunk))
                chunk, size = [], 0
            chunk.append(path)
            size += len(path) + 5
        if chunk:
            found.update(self._log_paths(chunk))
        return found

    def _log_paths(self, paths: list[str]) -> set[str]:
        args = ["log", "--first-parent", "--format=%H"]
        if self.cutoff is not None:
            args.append("--since=" + self.cutoff.isoformat())
        if self.only_merge_commits:
            args.append("--merges")
        raw = self.run(*args, self.source, "--", *paths)
        return {line for line in raw.splitlines() if re.fullmatch(r"[0-9a-f]{40,64}", line)}

    def already_ancestor(self, sha: str) -> bool:
        cp = subprocess.run(
            ["git", "-C", str(self.path), "merge-base", "--is-ancestor", sha, self.target],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        if cp.returncode not in (0, 1):
            raise GitError(cp.stderr.decode("utf-8", "replace"))
        return cp.returncode == 0

    def merge_base(self) -> str:
        return self.run("merge-base", self.source, self.target).strip()

    def tracked_paths(self) -> list[str]:
        raw = self.run_bytes("ls-tree", "-r", "--name-only", "-z", self.source)
        return [x.decode("utf-8", "replace") for x in raw.split(b"\0") if x]


def config_read(path: Path) -> dict:
    with path.open("rb") as f:
        return tomllib.load(f)


def merge_re(settings: dict) -> re.Pattern[str]:
    # Configured regex needs a named 'branch' group; quote target literal.
    custom = settings.get("work", {}).get("merge_regex")
    if custom:
        reg = re.compile(custom)
        if "branch" not in reg.groupindex:
            raise ValueError("merge_regex должен содержать (?P<branch>...)")
        return reg
    return re.compile(r"^Merge branch '(?P<branch>[^']+)' into '[^']+'$")


def parse_work(raw: str, patterns: list[str]) -> tuple[str, set[str]]:
    if re.fullmatch(r"\d+", raw):
        if not patterns:
            raise ValueError("В config.toml не заданы work.patterns")
        return raw, {t.replace("{number}", raw) for t in patterns}
    for template in patterns:
        parts = template.split("{number}")
        if len(parts) != 2:
            continue
        left, right = parts
        if raw.startswith(left) and raw.endswith(right):
            number = raw[len(left):len(raw)-len(right) if right else None]
            if re.fullmatch(r"\d+", number):
                return number, {raw}
    raise ValueError("Введите номер, feature/1234 или fix/1234 (маски задаются в config.toml)")


def display_work(e: Entry) -> str:
    return e.branch or ("Слияние без распознанного номера" if len(e.parents) > 1 else "Обычный коммит / возможный FF")


def display_path(path: str, cf: str, cfe: str) -> str:
    if path == cf or path.startswith(cf + "/"):
        return "конфигурация"
    if path == cfe or path.startswith(cfe + "/"):
        return "расширения"
    return "прочее"


def md_escape(s: str) -> str:
    return s.replace("|", "\\|").replace("\n", " ").replace("\r", " ").replace("`", "'")


def shell_command(e: Entry, eligible: bool) -> str:
    if not eligible or len(e.parents) > 2 or not e.parents:
        return "# Требуется ручная проверка структуры коммита"
    if len(e.parents) == 2:
        return f"git cherry-pick -x -m 1 {e.sha}"
    return f"git cherry-pick -x {e.sha}"


def months_ago(now: datetime, months: int) -> datetime:
    """Subtract calendar months, preserving local timezone and time of day."""
    if not isinstance(months, int) or isinstance(months, bool) or not 1 <= months <= 3:
        raise ValueError("analysis.history_months должен быть целым числом от 1 до 3")
    total = now.year * 12 + (now.month - 1) - months
    year, month0 = divmod(total, 12)
    month = month0 + 1
    day = min(now.day, calendar.monthrange(year, month)[1])
    return now.replace(year=year, month=month, day=day)


def analysis_options(settings: dict, now: datetime | None = None) -> tuple[datetime, bool]:
    opts = settings.get("analysis", {})
    months = opts.get("history_months", 3)
    merge_only = opts.get("only_merge_commits", True)
    if not isinstance(merge_only, bool):
        raise ValueError("analysis.only_merge_commits должен быть true или false")
    now = now or datetime.now().astimezone()
    return months_ago(now, months), merge_only


def make_context(settings: dict) -> tuple[Repo, list[Entry]]:
    rep = settings["repository"]
    repo = Repo(Path(rep["path"]), rep.get("source_branch", "develop"), rep.get("target_branch", "master"))
    cutoff, merge_only = analysis_options(settings)
    return repo, repo.mainline(merge_re(settings), cutoff, merge_only)


def resolve_file(argument: str, repo: Repo, config: dict) -> str:
    """Accept exact repo-relative and Windows absolute paths; resolve partial names."""
    value = argument.strip().strip('"').replace("\\", "/")
    if not value or "\x00" in value:
        raise ValueError("Пустой либо недопустимый путь")
    path_prefix = str(repo.path).replace("\\", "/").rstrip("/")
    if value.casefold().startswith(path_prefix.casefold() + "/"):
        value = value[len(path_prefix) + 1:]
    elif re.match(r"^[A-Za-z]:/", value) or value.startswith("/"):
        raise ValueError("Абсолютный путь должен находиться внутри указанного репозитория")
    value = value.lstrip("./")
    if value == ".." or value.startswith("../") or "/../" in value:
        raise ValueError("Путь не должен выходить за пределы репозитория")
    tracked = repo.tracked_paths()
    if value in tracked:
        return value
    # Case-insensitive exact match: Windows filesystems are commonly case-insensitive.
    matches = [x for x in tracked if x.casefold() == value.casefold()]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        # Partial name, full suffix, or substring.
        matches = [x for x in tracked if value.casefold() in x.casefold()]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        # Explicit full path can be deleted in the current revision.
        if "/" in value:
            return value
        raise ValueError(f"Файл '{argument}' не найден в {repo.source}. Укажите полный путь, если файл удалён.")
    sample = "\n".join("  " + x for x in matches[:30])
    extra = f"\n  ... и ещё {len(matches)-30}" if len(matches) > 30 else ""
    raise ValueError(f"Неоднозначный путь ({len(matches)} совпадений). Укажите точный путь:\n{sample}{extra}")


def build_analysis(repo: Repo, events: list[Entry], names: set[str]):
    targets = [e for e in events if e.branch in names]
    if not targets:
        return targets, set(), [], {}
    all_files = set()
    target_diffs = {}
    for e in targets:
        target_diffs[e.sha] = repo.diff_paths(e)
        all_files.update(target_diffs[e.sha])
    touched_shas = repo.events_touching(all_files)
    # The initial repository snapshot is a baseline, not an integrated work.
    others = [e for e in events if e.parents and (e.sha in touched_shas or e in targets)]
    # Limit each diff to target paths. Avoid reading full ERP tree repeatedly.
    detail = {}
    for e in others:
        if e in targets:
            detail[e.sha] = target_diffs[e.sha] & all_files
        else:
            detail[e.sha] = repo.diff_paths(e, sorted(all_files))
    return targets, all_files, others, detail


def work_report(raw: str, repo: Repo, config: dict, events: list[Entry]) -> str:
    number, names = parse_work(raw, config["work"].get("patterns", []))
    targets, all_files, related, detail = build_analysis(repo, events, names)
    lines = [f"# Работа {md_escape(raw)} — история интеграции", "", f"Источник: `{repo.source}`; цель: `{repo.target}`.", ""]
    if not targets:
        return "\n".join(lines + ["Совпадений в merge-коммитах первой родительской линии нет.", "", "Возможны fast-forward, squash, нестандартные сообщения или отсутствие локальной истории."])
    lines += [f"Найдено выгрузок: **{len(targets)}**; изменённых путей: **{len(all_files)}**; событий, меняющих те же пути: **{len(related)}**.", "",
              "## Выгрузки выбранной работы", "", "| № | Дата коммита | Ветка | SHA | Файлов |", "|---:|---|---|---|---:|"]
    for n, e in enumerate(targets, 1):
        lines.append(f"| {n} | {e.date} | `{md_escape(e.branch or '')}` | `{e.sha}` | {len(repo.diff_paths(e))} |")
    lines += ["", "## История пересечений по файлам", "",
              "Список упорядочен по первой родительской линии `develop`, **не по дате автора**.", "",
              "| № | Дата коммита | Работа / событие | SHA | Пересекающихся файлов | Роль |",
              "|---:|---|---|---|---:|---|"]
    target_shas = {e.sha for e in targets}
    first, last = targets[0].index, targets[-1].index
    for n, e in enumerate(related, 1):
        role = ("целевая выгрузка" if e.sha in target_shas else
                "до первой" if e.index < first else "после последней" if e.index > last else "между выгрузками")
        lines.append(f"| {n} | {e.date} | {md_escape(display_work(e))} | `{e.sha}` | {len(detail[e.sha])} | {role} |")
    lines += ["", "## Какие работы меняли каждый путь", ""]
    per_file = defaultdict(list)
    for e in related:
        for p in detail[e.sha]:
            per_file[p].append(e)
    paths_config = config.get("paths", {})
    cf, cfe = paths_config.get("configuration", "src/cf").strip("/"), paths_config.get("extensions", "src/cfe").strip("/")
    for p in sorted(all_files):
        lines.append(f"### `{md_escape(p)}` — {display_path(p, cf, cfe)}")
        lines.append("")
        if per_file[p]:
            lines.append(" → ".join(f"`{md_escape(display_work(e))}` ({e.sha[:9]})" for e in per_file[p]))
        else:
            lines.append("Пересечений не обнаружено")
        lines.append("")
    lines += ["## Ограничения", "",
              "- Совпадение по пути не доказывает конфликт или логическую зависимость.",
              "- Fast-forward не сохраняет в Git-графе сведения об имени удалённой ветки; такие события могут выглядеть обычными коммитами.",
              "- История ограничена текущим локальным `develop`; сначала обновите ссылки через `git fetch` при необходимости.",
              "- Переименования автоматически сквозь историю не отслеживаются; используйте старый и новый пути при отдельном анализе.", ""]
    return "\n".join(lines)


def file_report(raw: str, repo: Repo, config: dict, events: list[Entry]) -> str:
    path = resolve_file(raw, repo, config)
    shas = repo.events_touching({path})
    matching = [e for e in events if e.sha in shas]
    lines = [f"# История файла `{md_escape(path)}`", "", f"Ветка: `{repo.source}`.", "",
             "| № | Дата коммита | Работа / событие | SHA | Тип |", "|---:|---|---|---|---|"]
    for n, e in enumerate(matching, 1):
        lines.append(f"| {n} | {e.date} | {md_escape(display_work(e))} | `{e.sha}` | {e.kind} |")
    if not matching:
        lines.append("| — | — | Изменений не обнаружено | — | — |")
    lines += ["", "## Как посмотреть конкретное изменение", "",
              "```bash", f'git -C "{repo.path}" diff SHA^1 SHA -- "{path}"', "```", "",
              "Замените `SHA` на идентификатор из таблицы. Для обычных и merge-коммитов на первой линии сравнение с `SHA^1` показывает вклад в эту линию (кроме корневого коммита).",
              "История переименований автоматически не прослеживается. Коммиты после возможного squash/fast-forward нельзя всегда связать с номером работы без дополнительных данных."]
    return "\n".join(lines)


def plan_report(raw: str, repo: Repo, config: dict, events: list[Entry]) -> str:
    _, names = parse_work(raw, config["work"].get("patterns", []))
    targets, all_files, related, detail = build_analysis(repo, events, names)
    lines = [f"# Кандидатный план переноса {md_escape(raw)}", "", f"Из `{repo.source}` в `{repo.target}`. **Только анализ; команды не выполнялись.**", ""]
    if not targets:
        return "\n".join(lines + ["Ни одна выгрузка работы не найдена в распознанных merge-коммитах."])
    base = repo.merge_base()
    # The common base can be in a merged side branch. In that case, avoid assuming
    # a first-parent cutoff that does not actually exist.
    bysha = {e.sha: e for e in events}
    base_mainline = bysha.get(base)
    if not base_mainline:
        lines += ["**Предупреждение:** общий предок `master` и `develop` не найден на первой родительской линии `develop`.",
                  "Автоматический расчёт границы переноса ненадёжен. Ниже приведён только перечень событий; необходима ручная проверка.", ""]
    else:
        lines += [f"Общий предок (`merge-base`): `{base}`.", ""]
    target_shas = {e.sha for e in targets}
    last_index = targets[-1].index
    # Potential prerequisite candidates include changes of shared paths since
    # common ancestor through last selected release, not all history since repo creation.
    selected = []
    earlier = []
    later = []
    skipped = []
    for e in related:
        if e.index > last_index:
            later.append(e)
            continue
        if base_mainline and e.index <= base_mainline.index:
            earlier.append(e)
            continue
        if repo.already_ancestor(e.sha):
            skipped.append(e)
            continue
        selected.append(e)
    lines += ["## События — кандидаты на перенос", "",
              "**Это не доказанные зависимости.** Включены целевые выгрузки и изменения тех же файлов с момента общего предка до последней выгрузки.",
              "Реальные зависимости за пределами этих файлов и уже перенесённые патчи с другим SHA автоматически не определяются.", "",
              "| № | Работа / событие | SHA | Тип | Файлов | Основание |", "|---:|---|---|---|---:|---|"]
    for n, e in enumerate(selected, 1):
        basis = "целевая выгрузка" if e.sha in target_shas else "общие файлы — проверить необходимость"
        lines.append(f"| {n} | {md_escape(display_work(e))} | `{e.sha}` | {e.kind} | {len(detail[e.sha])} | {basis} |")
    if not selected:
        lines.append("| — | — | — | — | — | Кандидатов нет |")
    lines += ["", "## Команды (не выполнялись)", "", "**Не запускать без проверки списка:** при выборочном переносе совпадение файлов не означает обязательность работы.", "", "```bash"]
    for e in selected:
        # Every merge on first-parent mainline was integrated with its first parent.
        # Octopus merges and root commits cannot be emitted without manual review.
        lines.append(f"# {display_work(e)} | {e.date} | {e.sha[:10]}")
        lines.append(shell_command(e, eligible=bool(base_mainline)))
    lines += ["```", ""]
    if skipped:
        lines += ["## SHA уже достижимы из master", "", ", ".join(f"`{e.sha}`" for e in skipped), ""]
    if earlier:
        lines += ["## Ранние события (до/на общем предке; не предлагаются к переносу)", "", ", ".join(f"`{e.sha}`" for e in earlier), ""]
    if later:
        lines += ["## Более поздние пересечения (не включены в команды)", "",
                  "| Дата | Работа | SHA |", "|---|---|---|"]
        for e in later:
            lines.append(f"| {e.date} | {md_escape(display_work(e))} | `{e.sha}` |")
        lines.append("")
    lines += ["## Проверка перед применением", "",
              "1. Убедитесь, что `develop` и `master` обновлены, а рабочее дерево чистое.",
              "2. Проверьте, какие работы действительно должны войти в релиз, и зависимости за пределами совпадающих файлов.",
              "3. Проверьте, не внесены ли эквивалентные изменения в master другими SHA (обычные и merge-коммиты требуют разной проверки).",
              "4. Проверьте применение в отдельном `git worktree`; успешный cherry-pick не гарантирует работоспособность 1С.",
              "5. Для merge-коммита здесь выбран `-m 1` только потому, что он лежит на первой родительской линии develop. Если схема интеграции меняется — проверяйте родителей вручную.", ""]
    return "\n".join(lines)


def save_report(content: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content + "\n", encoding="utf-8")
    print(f"Отчёт: {path.resolve()}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Анализ коммитов 1С: работы, файлы, порядок переноса — только чтение Git")
    parser.add_argument("--config", default=str(Path(__file__).resolve().parent / "config.toml"), help="Файл настроек")
    subs = parser.add_subparsers(dest="mode", required=True)
    for cmd, description in (("work", "История работы"), ("file", "История файла"), ("plan", "Кандидатный план cherry-pick")):
        sub = subs.add_parser(cmd, help=description)
        sub.add_argument("query", help="Номер работы, feature/номер или путь/имя файла")
        sub.add_argument("--out", help="Имя итогового .html файла")
    args = parser.parse_args()
    try:
        config_path = Path(args.config).expanduser().resolve()
        cfg = config_read(config_path)
        repo, events = make_context(cfg)
        from html_report import render_html_report
        output, summary = render_html_report(args.mode, args.query, repo, cfg, events)
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", args.query)[:50].strip("_")
        if args.mode == "file":
            slug += "_" + hashlib.sha256(args.query.encode()).hexdigest()[:8]
        filename = f"{args.mode}_{slug or 'query'}.html"
        out_folder = Path(cfg.get("reports", {}).get("directory", "reports"))
        if not out_folder.is_absolute():
            out_folder = config_path.parent / out_folder
        destination = Path(args.out) if args.out else out_folder / filename
        if destination.suffix.lower() != ".html":
            raise ValueError("Формат отчёта — HTML. Для --out укажите файл с расширением .html")
        save_report(output, destination)
        print(summary)
        return 0
    except (GitError, ValueError, OSError, KeyError, tomllib.TOMLDecodeError) as ex:
        print(f"Ошибка: {ex}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
