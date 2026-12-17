# Практика 2 — Данные как продукт в реляционном Data Mesh

> Дополняет практику 1. Там мы строили озеро (MinIO → Lakekeeper → Trino) и
> вручную регистрировали таблицы в OpenMetadata. Здесь озеро убираем: **домен =
> схема PostgreSQL**, «документ» = строка таблицы. Каталог и lineage OpenMetadata
> строит **сам** через штатный Postgres-коннектор (авто-ингестия), а не руками.

## Что мы строим

- Одна ВМ (РЕД ОС, 16 vCPU / 32 ГБ / 100 ГБ), на ней Docker.
- **PostgreSQL 16** в контейнере, открытый всем на порт `5432`, логин `misis` / `misis`
  (суперюзер, умеет создавать БД).
- **5 доменов = 5 схем**, в сумме **230 документов**:

  | Домен (схема) | Таблица | Кол-во | Код документа |
  |---|---|---|---|
  | HR — кадры | `hr.employees` | 30 | `EMP-XXXX` |
  | CRM — клиенты | `crm.customers` | 50 | `CUS-XXXX` |
  | Sales — продажи | `sales.orders` | 70 | `ORD-XXXX` |
  | Finance — финансы | `finance.invoices` | 50 | `INV-XXXX` |
  | Logistics — логистика | `logistics.shipments` | 30 | `SHP-XXXX` |

- **Кросс-доменные связи** (по ним OpenMetadata построит lineage):

  ```
  shipments.order_id  -> orders.id
  invoices.order_id   -> orders.id
  orders.customer_id  -> customers.id
  orders.manager_id   -> employees.id
  customers.account_manager_id -> employees.id
  ```

- **Доп. концепция Data Mesh** (то, чего не было в практике 1):
  1. **Авто-ингестия** в OpenMetadata (не ручная регистрация).
  2. **Lineage** между доменами из внешних ключей.
  3. **Data-контракт** на общий продукт `crm.customers` (`contracts/customers.contract.json`).
  4. **Quality-probe** — бизнес-аномалии, которые FK не ловит (часть 6).
  5. (опционально) **Доменное владение через роли БД** (часть 8).

## Что нужно заранее

1. Доступ к ВМ по SSH (внешний IP, ключ `.pem`, пользователь `redos`).
2. Docker на ВМ (ставить не нужно, если уже есть — проверь `docker --version`).
3. Локально у студента: **DBeaver** (или любой SQL-клиент) для части 2.

---

## Часть 0. Подключение к ВМ

```bash
ssh -i ~/Downloads/dp-103-dns-EqRCMwmj.pem redos@<ВНЕШНИЙ_IP>
```

> Если после частых попыток сервер отвечает `Not allowed at this time` —
> это rate-limit защиты SSH. Подожди 5–10 минут и пробуй снова, не долбя порт.

---

## Часть 1. Поднять PostgreSQL (доменная платформа)

Все команды выполняй на ВМ в папке практики:

```bash
cd практика-2
docker compose up -d
docker compose ps
```

PostgreSQL поднимется на `5432`, слушает **все** интерфейсы (`listen_addresses=*`),
так что к нему можно подключиться и с твоей машины по внешнему IP ВМ.

Проверка из контейнера:

```bash
docker exec dm2-postgres psql -U misis -d datamesh -c "SELECT version();"
```

---

## Часть 2. Подключение через DBeaver

1. Открой DBeaver → **New Database Connection** → драйвер **PostgreSQL**.
2. Заполни поля:

   | Поле | Значение |
   |---|---|
   | Host | внешний IP ВМ (например `79.137.175.74`) |
   | Port | `5432` |
   | Database | `datamesh` |
   | Username | `misis` |
   | Password | `misis` |

3. Нажми **Test Connection**. Если ошибка «no pg_hba.conf entry» — см. примечание ниже.
4. После успешного коннекта слева появится БД `datamesh` (схем пока пустые — данные
   сгенерируем в части 3).

> **Примечание.** Официальный образ `postgres:16` с заданным `POSTGRES_PASSWORD`
> по умолчанию разрешает подключение по паролю (scram-sha-256) со всех адресов.
> Отдельно `pg_hba.conf` править не нужно.

---

## Часть 3. Сгенерировать 230 документов

Нужен Python и драйвер `psycopg`. На ВМ:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r generator/requirements.txt
python3 generator/generate.py
```

Генератор делает: `CREATE SCHEMA` для 5 доменов → `DROP+CREATE` таблиц →
наполнение 230 документами → подсовывает 3 бизнес-аномалии → выводит итоги.

Ожидаемый вывод (сумма = 230):

```
  hr.employees: 30
  crm.customers: 50
  sales.orders: 70
  finance.invoices: 50
  logistics.shipments: 30
  ВСЕГО документов: 230
```

Если запустить повторно — генератор пересоздаст таблицы (воспроизводимый, зерно 42).

---

## Часть 4. Сквозные джойны руками (то, что потом покажет lineage)

В DBeaver (или `docker exec dm2-postgres psql -U misis -d datamesh`):

```sql
-- Полная цепочка: отгрузка -> заказ -> клиент -> аккаунт-менеджер
SELECT s.shipment_code, o.order_code, c.company_name, e.full_name
FROM logistics.shipments s
JOIN sales.orders o ON o.id = s.order_id
JOIN crm.customers c ON c.id = o.customer_id
JOIN hr.employees e  ON e.id = c.account_manager_id
ORDER BY s.id
LIMIT 10;
```

```sql
-- Выручка по отраслям клиентов (пересекает sales -> crm)
SELECT c.industry, count(*) AS orders, sum(o.amount) AS revenue
FROM sales.orders o
JOIN crm.customers c ON c.id = o.customer_id
GROUP BY c.industry
ORDER BY revenue DESC;
```

---

## Часть 5. Data-контракт на общий продукт

Файл `contracts/customers.contract.json` описывает продукт `crm.customers`:
владелец, SLA (свежесть/доступность), схему полей, правила качества и список
потребителей (`sales`, `finance`). Открой его и ответь на вопрос: **какие поля
являются «публичным интерфейсом» продукта, а какие можно менять внутри домена?**

---

## Часть 6. Quality-probe (бизнес-аномалии)

Внешние ключи гарантируют только *структурную* целостность. Генератор подсунул
три *бизнес-аномалии*, которые FK не ловит. Найди их:

```sql
-- Аномалия 1: заказ «отгружен», но отгрузки нет
SELECT o.order_code, o.status
FROM sales.orders o
LEFT JOIN logistics.shipments s ON s.order_id = o.id
WHERE o.status = 'shipped' AND s.id IS NULL;
```

```sql
-- Аномалия 2: счёт «просрочен», хотя срок оплаты ещё не наступил
SELECT invoice_code, due_date, status
FROM finance.invoices
WHERE status = 'overdue' AND due_date > CURRENT_DATE;
```

```sql
-- Аномалия 3: отгрузка раньше, чем сам заказ
SELECT s.shipment_code, s.shipped_date, o.order_date
FROM logistics.shipments s
JOIN sales.orders o ON o.id = s.order_id
WHERE s.shipped_date < o.order_date;
```

Ожидаемо: аномалия 1 → 2 строки (`ORD-0031`, `ORD-0032`), аномалия 2 → `INV-0050`,
аномалия 3 → `SHP-0030`. Сверься с `contracts/customers.contract.json` — правило
`referential_integrity` как раз про то, что такие проверки должен держать **владелец продукта**.

---

## Часть 7. OpenMetadata: авто-ингестия + lineage

### 7.1 Поднять каталог

```bash
docker compose -f openmetadata/docker-compose.yml up -d
docker compose -f openmetadata/docker-compose.yml ps
```

Подожди, пока пройдут миграции (контейнер `execute_migrate_all` завершится с кодом 0):

```bash
docker wait execute_migrate_all
```

UI: `http://<ВНЕШНИЙ_IP>:8585` (логин `admin@open-metadata.org` / `admin`).
Порт ингестии/Airflow переназначен на `8081`, health — `8586`.

### 7.2 Добавить PostgreSQL как источник

1. В UI слева: **Settings → Services → Databases → Add New Service**.
2. Тип сервиса: **PostgreSQL**.
3. Заполни:

   | Поле | Значение |
   |---|---|
   | Host and Port | `host.docker.internal:5432` |
   | Username | `misis` |
   | Password | `misis` |
   | Database | `datamesh` |
   | Service Name | `dm2-postgres` |

   > `host.docker.internal` нужен потому, что Airflow-контейнер OpenMetadata бежит
   > в отдельной сети `app_net`, а PostgreSQL открыт на хосте. В `docker-compose.yml`
   > у `ingestion` уже прописан `extra_hosts: host.docker.internal:host-gateway`.

4. **Save** → **Ingest Metadata** (или "Run ingestion").
5. Дождись, пока Airflow-ран (вкладка **Ingestions**) станет зелёным.

### 7.3 Проверить результат

- В **Explore** появятся 5 схем (`hr`, `crm`, `sales`, `finance`, `logistics`) и их таблицы.
- У таблиц — колонки с типами (ингестия прочитала схему).
- **Lineage**: открой `logistics.shipments` → вкладка Lineage покажет цепочку
  `shipments → orders → customers → employees` (построена из внешних ключей).

Это и есть отличие от практики 1: каталог и lineage построены **автоматически**.

---

## Часть 8 (опционально). Доменное владение через роли

В настоящем Data Mesh каждая команда владеет своей схемой. Смоделируй это:

```sql
-- Роль-владелец на каждый домен + роль-потребитель
CREATE ROLE hr_owner LOGIN PASSWORD 'misis';
CREATE ROLE crm_owner LOGIN PASSWORD 'misis';
CREATE ROLE sales_owner LOGIN PASSWORD 'misis';
CREATE ROLE finance_owner LOGIN PASSWORD 'misis';
CREATE ROLE logistics_owner LOGIN PASSWORD 'misis';
CREATE ROLE analyst LOGIN PASSWORD 'misis';

ALTER SCHEMA hr OWNER TO hr_owner;
ALTER SCHEMA crm OWNER TO crm_owner;
ALTER SCHEMA sales OWNER TO sales_owner;
ALTER SCHEMA finance OWNER TO finance_owner;
ALTER SCHEMA logistics OWNER TO logistics_owner;

-- Потребитель читает всё, но писать не может
GRANT USAGE ON SCHEMA hr, crm, sales, finance, logistics TO analyst;
GRANT SELECT ON ALL TABLES IN SCHEMA hr, crm, sales, finance, logistics TO analyst;
```

Проверь: подключись как `analyst` и попробуй `SELECT` (получится) и `INSERT`
(получит `permission denied`). Так выглядит «домен владеет, остальные читают».

---

## Критерии готовности

- [ ] `docker compose ps` показывает `dm2-postgres` со статусом healthy.
- [ ] DBeaver подключился по внешнему IP на `5432` (misis/misis).
- [ ] `python3 generator/generate.py` выдал `ВСЕГО документов: 230`.
- [ ] Сквозной джойн (часть 4) возвращает строки.
- [ ] Quality-probe (часть 6) находит ровно 3 аномалии.
- [ ] OpenMetadata UI открыт, PostgreSQL-источник добавлен, ингестия зелёная.
- [ ] Lineage `shipments → orders → customers → employees` виден в UI.

## Вопросы для самопроверки

1. Чем «домен = схема PostgreSQL» отличается от «домен = warehouse» из практики 1?
2. Почему внешние ключи дают lineage, но не гарантируют *качество* данных?
3. Кто, согласно data-контракту, отвечает за правило `referential_integrity`?
4. Зачем OpenMetadata понадобился `host.docker.internal`?

## Полный сброс

```bash
docker compose -f openmetadata/docker-compose.yml down -v
docker compose down -v
```
