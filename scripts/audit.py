"""Машинная часть аудита согласованности (docs/consistency-check.md).

Сверяет имена между диаграммами. Смысл проверок остаётся за человеком.
Код возврата 1, если хотя бы одна проверка не сошлась.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
ACTORS = ["Заявитель", "Эксперт", "Координатор конкурса", "Экспертный совет"]
EXTERNAL = ["Реестр публикаций", "Почтовый сервис"]
SYSTEM_LANE = "ИС грантовой экспертизы"


def read(name: str) -> str:
    return (DOCS / name).read_text(encoding="utf-8")


def block(text: str, kind: str, name: str) -> str:
    found = re.search(rf"(?m)^\s*(?:abstract )?{kind} {name}\b[^{{\n]*\{{(.*?)^\s*\}}\s*$", text, re.S)
    return found[1] if found else ""


def model() -> tuple[dict, dict]:
    """Классы с операциями и перечисления с литералами из доменной модели."""
    text = read("02-domain/domain.puml")
    classes = {}
    for name in re.findall(r"(?m)^\s*(?:abstract )?class (\w+)", text):
        body = block(text, "class", name)
        classes[name] = set(re.findall(r"(?m)^\s*(?:\{abstract\} )?\+ (?:\{abstract\} )?(\w+)\(", body))
    enums = {name: re.findall(r"(?m)^\s*([А-ЯЁ_]+)\s*$", block(text, "enum", name))
             for name in re.findall(r"(?m)^\s*enum (\w+)", text)}
    return classes, enums


def sequences(classes: dict) -> tuple[list[str], list[str]]:
    """Участники без класса и сообщения без операции."""
    unknown, missing = [], []
    for path in sorted((DOCS / "03-sequence").glob("*.puml")):
        text = path.read_text(encoding="utf-8")
        if "participant " not in text:
            continue
        lifelines = {}
        for label, alias in re.findall(r'(?m)^(?:participant|actor) "([^"]+)"\s+as (\w+)', text):
            label = label.replace("\\n", " ")
            if ":" in label:
                cls = label.split(":")[1].strip()
                lifelines[alias] = cls
                if cls not in classes:
                    unknown.append(f"{path.name}: {cls}")
            elif label.replace(" «system»", "") not in ACTORS + EXTERNAL:
                unknown.append(f"{path.name}: {label}")
        for target, message in re.findall(r"(?m)^\s*\w+ ->>? (\w+) : (.+)$", text):
            if target not in lifelines:
                continue
            cls = lifelines[target]
            if message.startswith("<<create>>"):
                continue
            operation = message.split("(")[0].strip()
            if operation not in classes.get(cls, set()):
                missing.append(f"{path.name}: {cls}.{operation}")
    return unknown, missing


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    classes, enums = model()
    context = read("06-c4/01-context.puml")
    unknown, missing = sequences(classes)
    statuses = set(enums["СтатусЗаявки"])
    states = set(re.findall(r'(?m)^state "([А-ЯЁ_]+)"', read("05-state/lifecycle.puml")))
    objects = set(re.findall(r"Заявка \[([А-ЯЁ_]+)\]", read("04-activity/object-flow.puml")))
    lanes = set()
    for name in ("process", "object-flow"):
        lanes |= set(re.findall(r"(?m)^\s*\|([^|]+)\|\s*$", read(f"04-activity/{name}.puml")))

    dynamic = ""
    for folder in ("03-sequence", "04-activity", "05-state"):
        for path in (DOCS / folder).glob("*.puml"):
            dynamic += path.read_text(encoding="utf-8")
    uncovered = [uc for uc in (f"ВИ-{n:02}" for n in range(1, 10)) if uc not in dynamic]

    component = read("06-c4/03-component.puml")
    unplaced = [c for c in classes if not re.search(rf"Component\([^\n]*\b{c}\b", component)
                and not c.startswith("Правило")]
    package_of = {}
    domain = read("02-domain/domain.puml")
    for package, body in re.findall(r'(?ms)^package "(\w+)" as \w+ \{(.*?)^\}', domain):
        for cls in re.findall(r"(?m)^\s*(?:abstract )?class (\w+)", body):
            package_of[cls] = package

    results = [
        ("1. Актёры есть на C4 Context", [a for a in ACTORS + EXTERNAL if f'"{a}"' not in context]),
        ("2. Участники прослеживаются до классов", unknown),
        ("3. Сообщения объявлены операциями", missing),
        ("4. Состояния автомата совпадают с enum", sorted(statuses ^ states)),
        ("5. Состояния потока объектов есть в автомате", sorted(objects - states)),
        ("6. Дорожки соответствуют актёрам", sorted(lanes - set(ACTORS) - {SYSTEM_LANE})),
        ("7. ВИ упомянуты на динамических диаграммах", uncovered),
        ("8. Классы распределены по компонентам", unplaced),
    ]
    for title, problems in results:
        print(f"{'СХОДИТСЯ ' if not problems else 'РАСХОЖДЕНИЕ'} {title}")
        for problem in problems:
            print(f"      {problem}")
    return 1 if any(p for _, p in results) else 0


if __name__ == "__main__":
    sys.exit(main())
