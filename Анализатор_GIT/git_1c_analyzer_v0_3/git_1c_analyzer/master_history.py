"""Find work numbers and source commits in the configured release branch."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re

from git_1c_analyzer import Entry, GitError, Repo, merge_re


TITLE_NUMBER = re.compile(r"^(?:(?:работа|work)\s*[:№#]?\s*|[#№]\s*)?([0-9]+)", re.IGNORECASE)
TITLE_BOUNDARY = r"(?=$|[\s\]:;—–-]|\.(?:\s|$))"
WORK_TRAILER = re.compile(r"^Work(?:-ID)?:\s*#?([0-9]+)\s*$", re.MULTILINE | re.IGNORECASE)
SOURCE_REFERENCE = re.compile(
    r"^(?:\(cherry picked from commit ([0-9a-f]{40}|[0-9a-f]{64})\)"
    r"|Source-Commit:[ \t]*([0-9a-f]{40}|[0-9a-f]{64}))[ \t]*$",
    re.MULTILINE | re.IGNORECASE,
)


class WorkNumbers:
    def __init__(self, config: dict):
        work = config.get("work", {})
        self.merge = merge_re(config)
        templates = work.get("patterns", [])
        variants = [re.escape(t).replace(re.escape("{number}"), r"(?P<number>[0-9]+)")
                    for t in templates if t.count("{number}") == 1]
        self.branches = [re.compile(variant + TITLE_BOUNDARY) for variant in variants]
        custom = work.get("master_work_regex")
        self.custom = re.compile(custom) if custom else None
        if self.custom and "number" not in self.custom.groupindex:
            raise ValueError("master_work_regex должен содержать (?P<number>...)")

    def branch_number(self, value: str) -> str | None:
        for pattern in self.branches:
            match = pattern.fullmatch(value)
            if match:
                return match["number"]
        return None

    def title_number(self, title: str) -> str | None:
        value = title.lstrip().removeprefix("[")
        for pattern in self.branches:
            match = pattern.match(value)
            if match:
                return match["number"]
        match = TITLE_NUMBER.match(value)
        if match and re.match(TITLE_BOUNDARY, value[match.end():]):
            return match[1]
        return None

    def develop_number(self, event: Entry) -> str | None:
        return self.branch_number(event.branch) if event.branch else self.title_number(event.subject)

    def master_numbers(self, subject: str, body: str) -> set[str]:
        numbers = set(WORK_TRAILER.findall(body))
        merged = self.merge.search(subject)
        branch = merged["branch"] if merged else None
        number = self.branch_number(branch) if branch else self.title_number(subject)
        if number:
            numbers.add(number)
        match = self.custom.search(subject) if self.custom else None
        if match and match["number"] and re.fullmatch(r"[0-9]+", match["number"]):
            numbers.add(match["number"])
        return numbers


@dataclass(frozen=True)
class Commit:
    sha: str
    parents: tuple[str, ...]
    date: str
    subject: str
    body: str


@dataclass(frozen=True)
class Arrival:
    integration: Commit
    evidence: Commit
    match: str


@dataclass(frozen=True)
class MasterHistory:
    tip: str
    shallow: bool
    by_number: dict[str, Arrival]
    by_source: dict[str, Arrival]

    def late_upload(self, event: Entry, number: str | None) -> bool:
        closure = self.by_number.get(number)
        if not closure:
            return False
        arrival = self.by_source.get(event.sha)
        # A known transfer at closure is stronger evidence than branch clocks.
        if arrival and arrival.integration.sha == closure.integration.sha:
            return False
        return datetime.fromisoformat(event.date) > datetime.fromisoformat(closure.integration.date)


def read_master_history(repo: Repo, numbers: WorkNumbers, wanted_numbers: set[str],
                        events: list[Entry]) -> MasterHistory:
    tip = repo.run("rev-parse", "--verify", f"{repo.target}^{{commit}}").strip()
    shallow = repo.run("rev-parse", "--is-shallow-repository").strip() == "true"
    result = MasterHistory(tip, shallow, {}, {})
    if not wanted_numbers and not events:
        return result

    # The graph window can hide a work's original develop SHA from years ago.
    source_numbers = {}
    if wanted_numbers:
        for event in repo.read_mainline(repo.source, numbers.merge):
            number = numbers.develop_number(event)
            if number in wanted_numbers:
                source_numbers[event.sha] = number
    event_shas = {event.sha for event in events}
    records = repo.run("log", "-z", "--format=%H%x00%P%x00%cI%x00%s%x00%b", tip, "--").split("\0")
    if records[-1] != "" or (len(records) - 1) % 5:
        raise GitError("Неожиданный формат истории целевой ветки")
    commits = {}
    for index in range(0, len(records) - 1, 5):
        sha, parents, date, subject, body = records[index:index + 5]
        commits[sha] = Commit(sha, tuple(parents.split()), date, subject, body)

    mainline = []
    sha = tip
    while sha in commits:
        commit = commits[sha]
        mainline.append(commit)
        sha = commit.parents[0] if commit.parents else ""

    # Walk newly reachable history once, so a cherry-pick made on release is
    # dated at the merge into master, even if that cherry-pick was made earlier.
    seen = set()
    for integration in reversed(mainline):
        pending = [integration.sha]
        while pending:
            sha = pending.pop()
            if sha in seen or sha not in commits:
                continue
            seen.add(sha)
            commit = commits[sha]
            pending.extend(reversed(commit.parents))
            message_hit = Arrival(integration, commit, "номер в сообщении")
            for number in numbers.master_numbers(commit.subject, commit.body) & wanted_numbers:
                result.by_number.setdefault(number, message_hit)
            references = {commit.sha: "исходный SHA в истории"}
            for cherry_pick, trailer in SOURCE_REFERENCE.findall(commit.body):
                references.setdefault((cherry_pick or trailer).lower(), "указан исходный SHA")
            for source_sha, match in references.items():
                hit = Arrival(integration, commit, match)
                if source_sha in source_numbers:
                    result.by_number.setdefault(source_numbers[source_sha], hit)
                if source_sha in event_shas:
                    result.by_source.setdefault(source_sha, hit)
    return result
