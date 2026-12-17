#!/usr/bin/env python3
"""Генератор 230 документов для практики 2 — Data Mesh на реляционном PostgreSQL.

Пять доменов = пять схем; каждая строка — это «документ» с человекочитаемым кодом:

    hr.employees       30 сотрудников   (EMP-0001..)
    crm.customers      50 клиентов      (CUS-0001..)
    sales.orders       70 заказов       (ORD-0001..)
    finance.invoices   50 счетов        (INV-0001..)
    logistics.shipments 30 отгрузок     (SHP-0001..)

Между схемами объявлены внешние ключи (по ним OpenMetadata построит lineage):

    crm.customers.account_manager_id -> hr.employees.id
    sales.orders.customer_id         -> crm.customers.id
    sales.orders.manager_id          -> hr.employees.id
    finance.invoices.order_id        -> sales.orders.id
    logistics.shipments.order_id     -> sales.orders.id

Дополнительно сеются 3 вида бизнес-аномалий, которые внешние ключи НЕ ловят
(структурная целостность != качество данных). Их находит quality-probe из гайда:

    1) заказ в статусе 'shipped', но без отгрузки (2 шт.);
    2) счёт в статусе 'overdue', хотя due_date ещё в будущем (1 шт.);
    3) отгрузка с shipped_date раньше даты заказа (1 шт.).

Использование:
    pip install -r requirements.txt
    python3 generate.py              # полный сценарий (drop + create + seed)
    python3 generate.py --seed 42    # то же, но явное зерно ГСЧ
"""
import argparse
import random
from datetime import date, timedelta

import psycopg

CONNINFO = "postgresql://misis:misis@localhost:5432/datamesh"

FIRST = ["Иван", "Пётр", "Сергей", "Алексей", "Дмитрий", "Андрей", "Михаил",
         "Николай", "Владимир", "Александр", "Елена", "Ольга", "Анна", "Мария",
         "Наталья", "Татьяна", "Ирина", "Екатерина", "Светлана", "Дарья"]
LAST = ["Иванов", "Петров", "Сидоров", "Кузнецов", "Смирнов", "Попов",
        "Васильев", "Соколов", "Михайлов", "Новиков", "Фёдоров", "Морозов",
        "Волков", "Алексеев", "Лебедев", "Семёнов", "Егоров", "Павлов",
        "Козлов", "Степанов"]

POSITIONS = ["Менеджер по продажам", "Аккаунт-менеджер", "Старший аналитик",
             "Инженер данных", "Бухгалтер", "Логист", "Руководитель отдела",
             "Продуктолог", "HR-менеджер", "Финансовый контролёр"]

DEPARTMENTS = ["Продажи", "Финансы", "Логистика", "Аналитика", "HR", "ИТ"]

COMPANIES = [
    "ТехноПром", "Вектор", "Сигма", "Атлант", "Гранит", "Меридиан", "Орион",
    "Пульсар", "Квант", "АльфаСервис", "РостЛогистик", "СтройИнвест", "ФинТраст",
    "МедГрупп", "ЭкоПродукт", "УралМеталл", "СибТранс", "ЮгАгро", "НеваТрейд",
    "ВолгаШина", "КамТек", "БайкалЭнерго", "ДонПродукт", "ПромИмпульс",
    "ЦифраСервис", "НордОпт", "ЗенитТорг", "АктивКапитал", "ПламяПечати",
    "СеверСтальТрейд", "ОптимаЛогистик", "СмартРитейл", "БалтМебель",
    "КрасМаш", "ТатЭлектро", "ЧерноземАгро", "БелгородХлеб", "ИркутскЛес",
    "КрымВино", "АстраханьРыба", "ТюменьНефть", "ХабаровскПорт",
    "ВладивостокТорг", "КалининградЯнтарь", "МурманскРыбпром", "ЯкутияАлмаз",
    "МагаданЗолото", "СахалинЭнерго", "КамчаткаКраб", "ЧукоткаГео",
]

INDUSTRIES = ["Ритейл", "Финансы", "Логистика", "ИТ", "Производство", "Телеком",
              "Медицина", "Образование", "Энергетика", "Сельское хозяйство"]

CITIES = ["Москва", "Санкт-Петербург", "Екатеринбург", "Новосибирск", "Казань",
          "Нижний Новгород", "Самара", "Ростов-на-Дону", "Краснодар", "Воронеж"]

CARRIERS = ["СДЭК", "Почта России", "Деловые Линии", "Boxberry", "ПЭК", "DPD"]

LEGAL = ["ООО", "АО", "ЗАО", "ПАО"]


def _fmt(v):
    if isinstance(v, str):
        return "'" + v.replace("'", "''") + "'"
    if isinstance(v, date):
        return "DATE '" + v.isoformat() + "'"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    return str(v)


def run(cur, sql, title=None):
    cur.execute(sql)
    rows = cur.fetchall() if cur.description else None
    if title is not None:
        print(f"  {title}: {rows[0][0] if rows else 0}")
    else:
        for row in (rows or []):
            print("    " + " | ".join(str(c) for c in row))
    return rows


def create_tables(cur):
    """Схемы и таблицы (DROP+CREATE — генератор воспроизводимый)."""
    for s in ("hr", "crm", "sales", "finance", "logistics"):
        run(cur, f"CREATE SCHEMA IF NOT EXISTS {s}")

    run(cur, """DROP TABLE IF EXISTS logistics.shipments CASCADE""")
    run(cur, """DROP TABLE IF EXISTS finance.invoices CASCADE""")
    run(cur, """DROP TABLE IF EXISTS sales.orders CASCADE""")
    run(cur, """DROP TABLE IF EXISTS crm.customers CASCADE""")
    run(cur, """DROP TABLE IF EXISTS hr.employees CASCADE""")

    run(cur, """CREATE TABLE hr.employees (
        id            serial PRIMARY KEY,
        emp_code      varchar(16) UNIQUE NOT NULL,
        full_name     varchar(120) NOT NULL,
        position      varchar(80),
        department    varchar(40),
        hire_date     date,
        salary        numeric(12,2),
        email         varchar(120)
    )""")

    run(cur, """CREATE TABLE crm.customers (
        id                serial PRIMARY KEY,
        cust_code         varchar(16) UNIQUE NOT NULL,
        company_name      varchar(160) NOT NULL,
        industry          varchar(40),
        city              varchar(60),
        account_manager_id integer REFERENCES hr.employees(id),
        is_active         boolean DEFAULT true
    )""")

    run(cur, """CREATE TABLE sales.orders (
        id          serial PRIMARY KEY,
        order_code  varchar(16) UNIQUE NOT NULL,
        customer_id integer REFERENCES crm.customers(id),
        manager_id  integer REFERENCES hr.employees(id),
        order_date  date,
        amount      numeric(14,2),
        status      varchar(20)
    )""")

    run(cur, """CREATE TABLE finance.invoices (
        id           serial PRIMARY KEY,
        invoice_code varchar(16) UNIQUE NOT NULL,
        order_id     integer REFERENCES sales.orders(id),
        amount       numeric(14,2),
        issue_date   date,
        due_date     date,
        status       varchar(20)
    )""")

    run(cur, """CREATE TABLE logistics.shipments (
        id            serial PRIMARY KEY,
        shipment_code varchar(16) UNIQUE NOT NULL,
        order_id      integer REFERENCES sales.orders(id),
        shipped_date  date,
        carrier       varchar(40),
        status        varchar(20)
    )""")


def seed_employees(cur, rng, base):
    names = rng.sample([f"{f} {l}" for f in FIRST for l in LAST], 30)
    rows = []
    for i, name in enumerate(names, 1):
        code = f"EMP-{i:04d}"
        pos = rng.choice(POSITIONS)
        dep = rng.choice(DEPARTMENTS)
        hire = base + timedelta(days=rng.randint(0, 2500))
        salary = round(rng.uniform(60000, 250000), 2)
        email = name.split()[1].lower() + f"@misis.edu"
        rows.append("  (" + ", ".join(_fmt(v) for v in
                    (code, name, pos, dep, hire, salary, email)) + ")")
    run(cur, "INSERT INTO hr.employees (emp_code, full_name, position, "
             "department, hire_date, salary, email) VALUES\n" + ",\n".join(rows))
    return names


def seed_customers(cur, rng):
    rows = []
    for i, company in enumerate(COMPANIES, 1):
        code = f"CUS-{i:04d}"
        legal = rng.choice(LEGAL)
        name = f'{legal} «{company}»'
        industry = rng.choice(INDUSTRIES)
        city = rng.choice(CITIES)
        am = rng.randint(1, 30)
        active = rng.random() > 0.08
        rows.append("  (" + ", ".join(_fmt(v) for v in
                    (code, name, industry, city, am, active)) + ")")
    run(cur, "INSERT INTO crm.customers (cust_code, company_name, industry, "
             "city, account_manager_id, is_active) VALUES\n" + ",\n".join(rows))


def seed_orders(cur, rng, base):
    # Отгрузки есть только у заказов 1..30, поэтому 'shipped' разрешаем только им.
    # У 31..70 'shipped' не генерируем — их потом отдельно пометим как аномалию.
    statuses_early = ["new"] * 15 + ["paid"] * 10 + ["shipped"] * 5
    statuses_late = ["new"] * 15 + ["paid"] * 20 + ["cancelled"] * 5
    rows = []
    for i in range(1, 71):
        code = f"ORD-{i:04d}"
        customer_id = rng.randint(1, 50)
        manager_id = rng.randint(1, 30)
        day = base + timedelta(days=rng.randint(0, 330))
        amount = round(rng.uniform(5000, 500000), 2)
        pool = statuses_early if i <= 30 else statuses_late
        status = rng.choice(pool)
        rows.append("  (" + ", ".join(_fmt(v) for v in
                    (code, customer_id, manager_id, day, amount, status)) + ")")
    run(cur, "INSERT INTO sales.orders (order_code, customer_id, manager_id, "
             "order_date, amount, status) VALUES\n" + ",\n".join(rows))


def _order_date_map(cur):
    cur.execute("SELECT id, order_date, amount FROM sales.orders ORDER BY id")
    return {r[0]: (r[1], r[2]) for r in cur.fetchall()}


def seed_invoices(cur, rng):
    om = _order_date_map(cur)
    # 50 счетов на первые 50 заказов (1:1), суммы = сумме заказа.
    rows = []
    for i in range(1, 51):
        code = f"INV-{i:04d}"
        order_id = i
        amount = om[order_id][1]
        issue = om[order_id][0]
        due = issue + timedelta(days=30)
        # большинство оплачено, часть просрочена, часть выставлена
        roll = rng.random()
        status = "paid" if roll < 0.7 else ("issued" if roll < 0.9 else "overdue")
        rows.append("  (" + ", ".join(_fmt(v) for v in
                    (code, order_id, amount, issue, due, status)) + ")")
    # Аномалия 2: счёт 'overdue', но due_date ещё в будущем (просрочен раньше срока).
    rows[-1] = "  (" + ", ".join(_fmt(v) for v in
                ("INV-0050", 50, om[50][1], om[50][0], date(2027, 1, 31), "overdue")) + ")"
    run(cur, "INSERT INTO finance.invoices (invoice_code, order_id, amount, "
             "issue_date, due_date, status) VALUES\n" + ",\n".join(rows))


def seed_shipments(cur, rng):
    om = _order_date_map(cur)
    # 30 отгрузок на первые 30 заказов.
    rows = []
    for i in range(1, 31):
        code = f"SHP-{i:04d}"
        order_id = i
        shipped = om[order_id][0] + timedelta(days=rng.randint(1, 5))
        carrier = rng.choice(CARRIERS)
        status = rng.choice(["in_transit", "delivered", "delivered"])
        rows.append("  (" + ", ".join(_fmt(v) for v in
                    (code, order_id, shipped, carrier, status)) + ")")
    # Аномалия 3: отгрузка с shipped_date РАНЬШЕ даты заказа.
    rows[-1] = "  (" + ", ".join(_fmt(v) for v in
                ("SHP-0030", 30, om[30][0] - timedelta(days=7), "СДЭК", "delivered")) + ")"
    run(cur, "INSERT INTO logistics.shipments (shipment_code, order_id, "
             "shipped_date, carrier, status) VALUES\n" + ",\n".join(rows))


def seed_anomaly_orders(cur):
    # Аномалия 1: заказы в статусе 'shipped', у которых НЕТ отгрузки.
    run(cur, """UPDATE sales.orders SET status = 'shipped'
                WHERE id IN (31, 32)""")


def verify(cur):
    print("\n=== Итоги по доменам ===")
    for s, t in (("hr", "employees"), ("crm", "customers"), ("sales", "orders"),
                 ("finance", "invoices"), ("logistics", "shipments")):
        run(cur, f"SELECT count(*) FROM {s}.{t}", title=f"{s}.{t}")
    cur.execute("SELECT (SELECT count(*) FROM hr.employees) + "
                "(SELECT count(*) FROM crm.customers) + "
                "(SELECT count(*) FROM sales.orders) + "
                "(SELECT count(*) FROM finance.invoices) + "
                "(SELECT count(*) FROM logistics.shipments)")
    print(f"  ВСЕГО документов: {cur.fetchone()[0]}")

    print("\n=== Сквозной джойн (lineage: отгрузка -> заказ -> клиент -> менеджер) ===")
    run(cur, """SELECT s.shipment_code, o.order_code, c.company_name, e.full_name
                FROM logistics.shipments s
                JOIN sales.orders o   ON o.id = s.order_id
                JOIN crm.customers c   ON c.id = o.customer_id
                JOIN hr.employees e    ON e.id = c.account_manager_id
                ORDER BY s.id
                LIMIT 5""")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    base = date(2020, 1, 1)

    with psycopg.connect(CONNINFO, autocommit=True) as con:
        cur = con.cursor()
        try:
            print("=== Создание схем и таблиц ===")
            create_tables(cur)
            print("=== Домен hr: сотрудники ===")
            seed_employees(cur, rng, base)
            print("=== Домен crm: клиенты ===")
            seed_customers(cur, rng)
            print("=== Домен sales: заказы ===")
            seed_orders(cur, rng, date(2026, 1, 1))
            print("=== Домен finance: счета ===")
            seed_invoices(cur, rng)
            print("=== Домен logistics: отгрузки ===")
            seed_shipments(cur, rng)
            print("=== Бизнес-аномалии (для quality-probe) ===")
            seed_anomaly_orders(cur)
            verify(cur)
        finally:
            cur.close()


if __name__ == "__main__":
    main()
