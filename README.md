# Практика 2 — Данные как продукт в реляционном Data Mesh

Вторая практика курса Data Mesh. В отличие от практики 1 (озеро: MinIO → Lakekeeper
→ Trino + ручная регистрация в OpenMetadata), здесь озеро убираем: **домен = схема
PostgreSQL**, а каталог и lineage OpenMetadata строит **автоматически** через штатный
Postgres-коннектор.

## Состав

| Файл | Назначение |
|---|---|
| `docker-compose.yml` | PostgreSQL 16, открыт всем на `5432`, логин `misis`/`misis` (суперюзер, умеет создавать БД) |
| `generator/generate.py` | Создаёт 5 схем (доменов) и 230 документов + 3 бизнес-аномалии |
| `generator/requirements.txt` | `psycopg[binary]` — драйвер PostgreSQL |
| `contracts/customers.contract.json` | Data-контракт на общий продукт `crm.customers` |
| `openmetadata/docker-compose.yml` | OpenMetadata 2.0.8 + Airflow-ингестия (порт `8585`, ингестия `8081`) |
| `practika-datamash-2.md` | Единый гайд для студента (DBeaver + OpenMetadata-источник + teardown) |

## 5 доменов = 5 схем, 230 документов

| Домен | Схема | Таблица | Документов | Код |
|---|---|---|---|---|
| Кадры | `hr` | `employees` | 30 | `EMP-XXXX` |
| Клиенты | `crm` | `customers` | 50 | `CUS-XXXX` |
| Продажи | `sales` | `orders` | 70 | `ORD-XXXX` |
| Финансы | `finance` | `invoices` | 50 | `INV-XXXX` |
| Логистика | `logistics` | `shipments` | 30 | `SHP-XXXX` |

Кросс-доменные внешние ключи (lineage):
`shipments → orders → customers → employees`, `invoices → orders`.

## Доп. концепция Data Mesh

1. Авто-ингестия в OpenMetadata (Postgres-коннектор, не ручная регистрация).
2. Lineage между доменами из внешних ключей.
3. Data-контракт на общий продукт (`crm.customers`).
4. Quality-probe — бизнес-аномалии, которые FK не ловит (3 шт.).
5. (опц.) Доменное владение через роли БД.

## Быстрый старт (на ВМ)

```bash
cd практика-2
docker compose up -d                                   # PostgreSQL
pip install -r generator/requirements.txt
python3 generator/generate.py                          # 230 документов
docker compose -f openmetadata/docker-compose.yml up -d # каталог + ингестия
```

Подробная инструкция — `practika-datamash-2.md`.
