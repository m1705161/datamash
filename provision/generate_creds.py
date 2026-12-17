#!/usr/bin/env python3
"""Генерация учётных данных студентов для практики Data Mesh.

Читает Excel со списком (лист «Оценки», колонки: Группа, Студент), строит
транслитерированный логин по фамилии с дедупликацией, единый пароль и
пишет:
  * students.json  — список {group, fullname, slug, password} для создания учёток на ВМ;
  * копию Excel   — с добавленными колонками логин/пароль/БД/домен.

Запуск: python3 generate_creds.py <путь-к-excel>
"""
import json
import sys
import shutil
import os
from collections import Counter

import openpyxl

PASSWORD = "Misis2026!"
EMAIL_DOMAIN = "misis.ru"

_TRANS = {
    'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'e',
    'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm',
    'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u',
    'ф': 'f', 'х': 'kh', 'ц': 'ts', 'ч': 'ch', 'ш': 'sh', 'щ': 'shch',
    'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu', 'я': 'ya',
}

RESERVED = {"misis", "postgres", "admin", "root", "public", "openmetadata"}


def translit(text):
    out = []
    for ch in text.lower():
        if ch in _TRANS:
            out.append(_TRANS[ch])
        elif ch.isascii() and ch.isalnum():
            out.append(ch)
    return ''.join(out)


def slugify(name):
    surname = name.split()[0] if name else ""
    s = translit(surname)
    if not s or s in RESERVED or s[0].isdigit():
        s = "stud_" + (s or "x")
    return s


def main():
    xlsx_path = sys.argv[1]
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    ws = wb["Оценки"]

    rows = [(r[0], r[1]) for r in ws.iter_rows(values_only=True)]
    header, data = rows[0], rows[1:]

    base_counts = Counter()
    students = []
    for group, name in data:
        base = slugify(name)
        base_counts[base] += 1
        n = base_counts[base]
        slug = base if n == 1 else f"{base}{n}"
        students.append({
            "group": group,
            "fullname": name,
            "slug": slug,
            "password": PASSWORD,
            "pg_db": slug,
            "om_email": f"{slug}@{EMAIL_DOMAIN}",
            "om_domain": slug,
        })

    # Пишем students.json рядом со скриптом
    out_dir = os.path.dirname(os.path.abspath(__file__))
    json_path = os.path.join(out_dir, "students.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(students, f, ensure_ascii=False, indent=1)
    print(f"students.json -> {json_path} ({len(students)} строк)")

    # Дубликаты логинов (после дедупа не должно быть)
    slugs = [s["slug"] for s in students]
    dups = {s: c for s, c in Counter(slugs).items() if c > 1}
    print("Дубликаты логинов после дедупа:", dups or "нет")

    # Пишем копию Excel с новыми колонками
    new_headers = [
        "Логин (Postgres)", "Пароль (Postgres)", "БД (Postgres)",
        "Логин (OpenMetadata)", "Пароль (OpenMetadata)", "Домен (OpenMetadata)",
    ]
    # дополняем шапку справа от существующих колонок
    start_col = ws.max_column + 1
    for i, h in enumerate(new_headers):
        ws.cell(row=1, column=start_col + i, value=h)
    for r, s in enumerate(students, start=2):
        ws.cell(row=r, column=start_col + 0, value=s["slug"])
        ws.cell(row=r, column=start_col + 1, value=s["password"])
        ws.cell(row=r, column=start_col + 2, value=s["pg_db"])
        ws.cell(row=r, column=start_col + 3, value=s["om_email"])
        ws.cell(row=r, column=start_col + 4, value=s["password"])
        ws.cell(row=r, column=start_col + 5, value=s["om_domain"])

    base, ext = os.path.splitext(xlsx_path)
    backup = base + ".orig" + ext
    if not os.path.exists(backup):
        shutil.copy2(xlsx_path, backup)
        print(f"backup -> {backup}")
    out_xlsx = base + ".creds" + ext
    wb.save(out_xlsx)
    print(f"Excel с учётками -> {out_xlsx}")


if __name__ == "__main__":
    main()
