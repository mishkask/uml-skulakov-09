"""Проверка требований ПР1 по исходникам .puml/.md и (по желанию) сборка картинок.

Функции stats_* возвращают словари, поэтому их можно переиспользовать в CI.
Проверка текстовая: она считает элементы, но не заменяет рендер PlantUML.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
OUT = ROOT / "out"
MULT = r'"(?:\w+ )?(?:\d+|\*)(?:\.\.(?:\d+|\*))?"'  # допускается имя роли перед кратностью
RELATION = re.compile(
    rf'^(?P<a>\w+)\s*(?P<ma>{MULT})?\s*'
    r'(?P<arrow><\|--|--\|>|\.\.\|>|\.\.>|\*--|o--|-->|--)'
    rf'\s*(?P<mb>{MULT})?\s*(?P<b>\w+)(?:\s*:.*)?$'
)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def code_lines(text: str) -> list[str]:
    """Строки диаграммы без комментариев и заметок."""
    text = re.sub(r"(?ms)^\s*note\b[^:\n]*$.*?^\s*end note\s*$", "", text)
    return [s.strip() for s in text.splitlines()
            if s.strip() and not s.strip().startswith("'")]


def stats_usecase(path: Path) -> dict:
    lines = code_lines(read(path))
    return {
        "актёры": sum(s.startswith("actor ") for s in lines),
        "внешние системы": sum(s.startswith("actor ") and "<<system>>" in s for s in lines),
        "ВИ": sum(s.startswith("usecase ") for s in lines),
        "include": sum("<<include>>" in s for s in lines),
        "extend": sum("<<extend>>" in s for s in lines),
        "обобщения": sum("--|>" in s or "<|--" in s for s in lines),
    }


def stats_domain(path: Path) -> dict:
    lines = code_lines(read(path))
    classes, enums, packages = [], [], []
    kinds = dict.fromkeys(["ассоциация", "агрегация", "композиция", "зависимость", "обобщение"], 0)
    without_mult, assoc_classes = [], 0
    for line in lines:
        if m := re.match(r"(?:abstract class|class|interface)\s+(\w+)", line):
            classes.append(m[1])
        elif m := re.match(r"enum\s+(\w+)", line):
            enums.append(m[1])
        elif m := re.match(r"package\s+\"?(\w+)", line):
            packages.append(m[1])
        elif re.match(r"\(\w+,\s*\w+\)\s*\.\.\s*\w+", line):
            assoc_classes += 1
        elif m := RELATION.match(line):
            arrow = m["arrow"]
            if arrow in ("--|>", "<|--"):
                kinds["обобщение"] += 1
            elif arrow == "..>":
                kinds["зависимость"] += 1
            else:
                key = {"o--": "агрегация", "*--": "композиция"}.get(arrow, "ассоциация")
                kinds[key] += 1
                if not (m["ma"] and m["mb"]):
                    without_mult.append(line)
    return {"классы": len(classes), "перечисления": len(enums), "пакеты": len(set(packages)),
            "класс-ассоциации": assoc_classes, **kinds, "связи без кратностей": without_mult}


def stats_objects(path: Path) -> dict:
    lines = code_lines(read(path))
    return {"объекты": sum(s.startswith("object ") for s in lines),
            "значения null": sum("= null" in s for s in lines)}


def stats_scenarios(path: Path) -> dict:
    parts = re.split(r"(?m)^## (ВИ-\d+)", read(path))
    return {uc: len(re.findall(r"(?m)^\*\*И-\d+\..*\(шаг \d+\)", body))
            for uc, body in zip(parts[1::2], parts[2::2])}


def collect() -> dict:
    return {
        "usecase": stats_usecase(DOCS / "01-usecase" / "usecases.puml"),
        "scenarios": stats_scenarios(DOCS / "01-usecase" / "scenarios.md"),
        "domain": stats_domain(DOCS / "02-domain" / "domain.puml"),
        "objects": stats_objects(DOCS / "02-domain" / "objects.puml"),
        "decisions": len(re.findall(r"(?m)^### Р-\d+", read(DOCS / "02-domain" / "decisions.md"))),
    }


def checks(s: dict) -> list[tuple[str, object, bool]]:
    u, d, o, sc = s["usecase"], s["domain"], s["objects"], s["scenarios"]
    result = [
        ("Актёров не меньше 3", u["актёры"], u["актёры"] >= 3),
        ("Есть внешняя система", u["внешние системы"], u["внешние системы"] >= 1),
        ("Вариантов использования 6–12", u["ВИ"], 6 <= u["ВИ"] <= 12),
        ("include: 1–3", u["include"], 1 <= u["include"] <= 3),
        ("extend: 1–2", u["extend"], 1 <= u["extend"] <= 2),
        ("Есть обобщение на диаграмме ВИ", u["обобщения"], u["обобщения"] >= 1),
        ("Расписано два сценария", len(sc), len(sc) == 2),
        *[(f"{uc}: исключений с номером шага не меньше 3", n, n >= 3) for uc, n in sc.items()],
        ("Классов 8–15", d["классы"], 8 <= d["классы"] <= 15),
        ("Пакетов не меньше 2", d["пакеты"], d["пакеты"] >= 2),
        ("Есть перечисление", d["перечисления"], d["перечисления"] >= 1),
        *[(f"Отношение: {k}", d[k], d[k] >= 1)
          for k in ("ассоциация", "агрегация", "композиция", "зависимость", "обобщение")],
        ("Все ассоциации с кратностями", len(d["связи без кратностей"]), not d["связи без кратностей"]),
        ("Объектов 5–8", o["объекты"], 5 <= o["объекты"] <= 8),
        ("Решений не меньше 5", s["decisions"], s["decisions"] >= 5),
    ]
    return result


def render(jar: Path) -> int:
    """Собирает PNG и SVG в out/, повторяя структуру docs/."""
    failed = 0
    for source in sorted(DOCS.rglob("*.puml")):
        target = OUT / source.parent.relative_to(DOCS)
        target.mkdir(parents=True, exist_ok=True)
        for fmt in ("png", "svg"):
            # без увеличенного лимита PNG молча обрезается на 4096 px
            try:
                code = subprocess.run(["java", "-DPLANTUML_LIMIT_SIZE=16384", "-Djava.awt.headless=true",
                                       "-jar", str(jar), "-charset", "UTF-8", "-failfast2",
                                       f"-t{fmt}", "-o", str(target), str(source)],
                                      timeout=180).returncode
            except subprocess.TimeoutExpired:
                code = "timeout"
            failed += code != 0
            print(f"{'OK   ' if code == 0 else 'ОШИБКА'} {source.relative_to(ROOT)} -> {fmt}", flush=True)
    return failed


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jar", type=Path, help="путь к plantuml.jar для сборки картинок")
    parser.add_argument("--json", type=Path, help="сохранить метрики модели в JSON")
    args = parser.parse_args()

    stats = collect()
    rows = checks(stats)
    print(f"{'Требование':<52}{'Факт':>6}  Итог")
    print("-" * 66)
    for name, value, ok in rows:
        print(f"{name:<52}{value:>6}  {'OK' if ok else 'НЕТ'}")
    failed = sum(not ok for *_, ok in rows)
    print("-" * 66)
    print(f"Пройдено: {len(rows) - failed} из {len(rows)}")

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.jar:
        failed += render(args.jar)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
