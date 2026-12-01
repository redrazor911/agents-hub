"""Report the next stage of a methodist workspace order from local evidence."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys


POINTS = (
    "cycle_header", "order_card", "next_step", "order_registry",
    "report_index", "findings", "journal", "canon",
)
FULL_SHA = re.compile(r"[0-9a-f]{40}")


def section(data, key):
    value = data.get(key)
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{key}: ожидается объект JSON.")
    return value


def value(data, key):
    item = data.get(key)
    return item.strip() if isinstance(item, str) else ""


def has(data, *keys):
    return all(value(data, key) for key in keys)


def matches(data, **expected):
    return all(value(data, key) == item for key, item in expected.items())


def git(repo, *args):
    # Inherited Git overrides can redirect the check. Older Git versions can
    # also try to fetch missing objects despite GIT_NO_LAZY_FETCH.
    env = {key: item for key, item in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1")
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        env=env, capture_output=True, text=True, check=False,
    )


def require_commit(repo, sha):
    if not FULL_SHA.fullmatch(sha):
        raise ValueError(f"Ожидается полный SHA коммита: {sha!r}.")
    result = git(repo, "cat-file", "-t", sha)
    if result.returncode or result.stdout.strip() != "commit":
        raise ValueError(f"Коммит {sha} отсутствует в локальном Git.")


def independent_review(report, author, **expected):
    return (
        matches(report, result="GO", **expected)
        and report.get("independent") is True
        and has(report, "reviewer", "ref")
        and value(report, "reviewer").casefold() != author.casefold()
    )


def missing_accounting(report, **expected):
    if not matches(report, **expected) or not has(report, "coordinator"):
        return "Нужно подтверждение координатора БЦСП для текущей версии."
    points = section(report, "points")
    missing = [point for point in POINTS if not has(points, point)]
    if missing:
        return f"Нет свидетельств по точкам: {', '.join(missing)}."
    return ""


def status(record, repo, *, order_id, order_revision, base_sha, candidate_sha):
    require_commit(repo, base_sha)
    order = section(record, "order")
    if not has(order, "id", "revision", "base_sha", "author", "scenario_approval_ref"):
        return "ORDER_NOT_READY", "Зафиксируйте согласование сценария и редакцию наряда."
    if not matches(order, id=order_id, revision=order_revision, base_sha=base_sha):
        return "STALE_ORDER", "Запись относится к другому наряду, редакции или базе."

    order_version = {"order_id": order_id, "revision": order_revision, "base_sha": base_sha}
    if not independent_review(section(record, "order_review"), value(order, "author"), **order_version):
        return "ORDER_REVIEW_REQUIRED", "Нужна независимая сверка текущей редакции и базы."

    problem = missing_accounting(section(record, "accounting_open"), **order_version)
    if problem:
        return "ACCOUNTING_OPEN_REQUIRED", problem

    candidate = section(record, "candidate")
    if not candidate_sha and not value(candidate, "sha"):
        return "READY_FOR_DEVELOPMENT", "Можно начать работу в отдельной ветке."
    if not candidate_sha or not matches(candidate, sha=candidate_sha):
        return "STALE_CANDIDATE", "Сверьте запись с полным SHA текущей ветки PR."
    require_commit(repo, candidate_sha)
    if candidate_sha == base_sha or git(repo, "merge-base", "--is-ancestor", base_sha, candidate_sha).returncode:
        return "INVALID_CANDIDATE", "Кандидат должен быть новым коммитом поверх базы наряда."
    if not has(candidate, "pr", "developer"):
        return "CANDIDATE_INCOMPLETE", "Укажите ссылку на PR и автора реализации."

    candidate_version = {"order_id": order_id, "revision": order_revision, "sha": candidate_sha}
    tests = section(record, "tests")
    if not matches(tests, result="PASS", **candidate_version) or not has(tests, "ref"):
        return "TESTS_REQUIRED", "Нужны результаты согласованных тестов на текущем SHA."
    if not independent_review(section(record, "code_review"), value(candidate, "developer"), **candidate_version):
        return "CODE_REVIEW_REQUIRED", "Нужно независимое ревью текущего SHA."

    deployment = section(record, "deployment")
    if not matches(deployment, **candidate_version) or not has(deployment, "deployment_id", "owner", "ref"):
        return "READY_FOR_FORNEX", "Владелец Fornex может разместить этот коммит и зафиксировать версию."
    version = {**candidate_version, "deployment_id": value(deployment, "deployment_id")}

    fornex = section(record, "fornex")
    if not matches(fornex, result="PASS", **version) or not has(fornex, "tester", "ref", "observed_version_ref"):
        return "FORNEX_CHECK_REQUIRED", "Нужен успешный браузерный прогон с подтверждением показанной версии."
    acceptance = section(record, "acceptance")
    if not matches(acceptance, result="ACCEPTED", **version) or not has(acceptance, "ref"):
        return "READY_FOR_ACCEPTANCE", "Передайте Роману результат прогона и точную версию."

    problem = missing_accounting(section(record, "accounting_close"), **version)
    if problem:
        return "ACCOUNTING_CLOSE_REQUIRED", problem
    return "COMPLETE", "Приёмка и закрытие восьми точек учёта подтверждены в записи."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--order-id", required=True)
    parser.add_argument("--order-revision", required=True)
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--candidate-sha")
    args = parser.parse_args()
    try:
        record = json.loads(args.record.read_text(encoding="utf-8"))
        if not isinstance(record, dict):
            raise ValueError("Запись должна быть объектом JSON.")
        order_id, revision = args.order_id.strip(), args.order_revision.strip()
        if not order_id or not revision:
            raise ValueError("Укажите номер и редакцию наряда.")
        stage, detail = status(
            record, args.repo, order_id=order_id, order_revision=revision,
            base_sha=args.base_sha, candidate_sha=args.candidate_sha,
        )
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    print(f"{stage}: {detail}")
    return 0 if stage == "COMPLETE" else 1


if __name__ == "__main__":
    sys.exit(main())
