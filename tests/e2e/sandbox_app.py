"""The "Tiny Shop" sandbox app used by Sukkal's end-to-end tests.

BASE_FILES is the clean main branch: small, realistic, and free of the problems the scenarios plant.
"""

CLAUDE_MD = """# Tiny Shop

A small online shop: customers browse products, place orders and request refunds. Money and personal
data matter most here.

## Architecture

- `api/` — HTTP handlers. Thin: validate input, call a service or repository, return a dict.
  Every handler is wrapped with `@require_user` (or `@require_admin`) from `api/auth.py`.
- `services/` — business logic (payments, pricing, notifications). Never imports from `api/`.
- `db/repo.py` — the only code that talks to the database. Queries always use parameters (`%s`),
  never string formatting.
- `utils/` — shared helpers: `utils/money.py` (cents formatting and parsing), `utils/dates.py`.
- `web/` — React + TypeScript front end. Text comes from `locales/*.json` through `t()` in `web/src/i18n.ts`.
- `infra/` — Dockerfile, Terraform and Kubernetes manifests.

## Commands

- Python tests: `pytest` (coverage must stay at or above 80%, enforced in CI)
- Web tests: `npm test`
- Lint and formatting run in CI (ruff, prettier) — don't report style issues they catch.

## Conventions

- Money is always an integer number of cents (`*_cents`). Never use floats for money.
- Never log emails, names, tokens, or request bodies. Log ids only.
- Every payment or refund call passes an idempotency key.
- New API routes need a test in `tests/`.
- Use the helpers in `utils/` instead of writing new ones.

## Danger zones

- `services/payments.py` and `api/refunds.py` — money movement. Refunds must never exceed the amount paid.
- `db/migrations/` — must work with the code that is currently deployed (backward compatible).
- `api/auth.py` — every route needs a permission check.

## Review notes

- Ignore: `package-lock.json`, generated files.
- Always check: new routes have `@require_user` and a test.
"""

SUKKAL_CONFIG = """# Sukkal settings for the sandbox
profile: standard

language:
  report: en
  comments: en

checks:
  bugs: on
  security: on
  tests: on
  performance: on
  style: off

task_tracker:
  tool: github
  id_pattern: "#[0-9]+"
  if_no_task: warn

learning:
  auto_mute: on
  min_ratings: 3
  min_useful_rate: 0.5
"""

SEVERITY_MD = """# Severity levels — Tiny Shop

## 🔴 Critical — must fix before merge
- Wrong money amounts, refunds above the amount paid, charges without an idempotency key
- Security holes: injection, missing `@require_user`, secrets in code, data shown to the wrong user
- Personal data (emails, names, tokens) in logs
- Migrations that break the deployed code; anything that makes CI weaker

## 🟠 Major — should fix before merge
- Missing tests for new behavior; missing error handling on real failure paths
- N+1 queries and unbounded lists
- Breaking API changes

## 🟡 Minor
- Confusing names, small edge cases, missing docs

## ⚪ Nit
- Style and wording. **Style issues are never more than Nit in this repo.**

## Never report
- Anything ruff, prettier or the type checker in CI catches
- Problems that existed before the PR, unless the PR makes them worse

## Evidence rule
Every finding points to an exact `file:line` and says why it is a problem.
"""

MONEY_CHECK = """---
name: money
description: Money is handled in integer cents, never floats
applies_to: ["api/**", "services/**", "utils/**", "web/**"]
severity: critical
default: on
---
- Amounts are integers in cents (`*_cents`). Report any float or `Decimal` arithmetic on money,
  `float(...)` on an amount, or division that can produce fractions of a cent.
- Formatting goes through `utils/money.py` (`format_cents`, `to_cents`).
- Currency is never assumed in a calculation.

Don't report:
- Percentages or rates that are not themselves money (e.g. a 0.2 tax rate applied with integer rounding)
"""

BASE_FILES = {
    "README.md": "# Tiny Shop\n\nSandbox app for testing Sukkal. Not a real shop.\n",
    "CLAUDE.md": CLAUDE_MD,
    ".sukkal/config.yaml": SUKKAL_CONFIG,
    ".sukkal/severity.md": SEVERITY_MD,
    ".sukkal/checks/money.md": MONEY_CHECK,
    "requirements.txt": "gunicorn==22.0.0\npsycopg[binary]==3.2.1\nrequests==2.32.3\n",
    "pyproject.toml": """[tool.pytest.ini_options]
addopts = "--cov=api --cov=services --cov=utils --cov-fail-under=80"

[tool.coverage.report]
fail_under = 80
""",
    "package.json": """{
  "name": "tiny-shop-web",
  "private": true,
  "scripts": {
    "test": "vitest run",
    "build": "tsc && vite build"
  },
  "dependencies": {
    "react": "18.3.1",
    "react-dom": "18.3.1"
  },
  "devDependencies": {
    "typescript": "5.6.3",
    "vite": "5.4.10",
    "vitest": "2.1.4"
  }
}
""",
    ".github/workflows/ci.yml": """name: CI
on:
  pull_request:
  push:
    branches: [main]
jobs:
  python:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -r requirements.txt pytest pytest-cov ruff
      - run: ruff check .
      - run: pytest
  web:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: 20
      - run: npm ci
      - run: npm test
""",
    "api/__init__.py": "",
    "api/auth.py": '''"""Authentication. Every route must be wrapped with @require_user or @require_admin."""
import functools

from db.repo import UserRepo


class Unauthorized(Exception):
    pass


def require_user(handler):
    @functools.wraps(handler)
    def wrapper(request, *args, **kwargs):
        token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        user = UserRepo.by_token(token) if token else None
        if user is None:
            raise Unauthorized("login required")
        return handler(request, user, *args, **kwargs)

    return wrapper


def require_admin(handler):
    @functools.wraps(handler)
    @require_user
    def wrapper(request, user, *args, **kwargs):
        if not user.is_admin:
            raise Unauthorized("admin only")
        return handler(request, user, *args, **kwargs)

    return wrapper
''',
    "api/orders.py": '''"""Order routes. Handlers stay thin: validate input, call a service or repo, return."""
from api.auth import require_user
from db.repo import OrderRepo
from services.pricing import order_total_cents
from utils.money import format_cents

PAGE_SIZE = 20


@require_user
def list_orders(request, user):
    page = max(int(request.args.get("page", 1)), 1)
    start = (page - 1) * PAGE_SIZE
    orders = OrderRepo.for_user(user.id, offset=start, limit=PAGE_SIZE)
    return {"orders": [serialize(o) for o in orders], "page": page}


@require_user
def get_order(request, user, order_id):
    order = OrderRepo.get(order_id)
    if order is None or order.user_id != user.id:
        return {"error": "not found"}, 404
    return serialize(order)


def serialize(order):
    return {
        "id": order.id,
        "status": order.status,
        "total": format_cents(order_total_cents(order)),
        "created_at": order.created_at.isoformat(),
    }
''',
    "api/refunds.py": '''"""Refund routes. Money movement: see the danger zones in CLAUDE.md."""
from api.auth import require_user
from db.repo import OrderRepo
from services.payments import refund_charge


@require_user
def create_refund(request, user, order_id):
    order = OrderRepo.get(order_id)
    if order is None or order.user_id != user.id:
        return {"error": "not found"}, 404
    amount_cents = int(request.json["amount_cents"])
    if amount_cents <= 0 or amount_cents > order.paid_cents:
        return {"error": "invalid amount"}, 400
    refund = refund_charge(order, amount_cents, idempotency_key=request.headers["Idempotency-Key"])
    return {"refund_id": refund.id, "amount_cents": refund.amount_cents}, 201
''',
    "api/users.py": '''"""User profile routes."""
import logging

from api.auth import require_user
from db.repo import UserRepo

log = logging.getLogger(__name__)


@require_user
def get_profile(request, user):
    return {"id": user.id, "name": user.name}


@require_user
def update_profile(request, user):
    name = request.json.get("name", "").strip()
    if not name or len(name) > 80:
        return {"error": "invalid name"}, 400
    UserRepo.update_name(user.id, name)
    log.info("profile updated user_id=%s", user.id)
    return {"id": user.id, "name": name}
''',
    "services/__init__.py": "",
    "services/gateway.py": '''"""Thin client for the payment provider. Credentials come from the environment."""
import os


class Gateway:
    def __init__(self, api_key):
        self.api_key = api_key

    def charge(self, token, amount_cents, idempotency_key):
        raise NotImplementedError("calls the provider's HTTP API")

    def refund(self, reference, amount_cents, idempotency_key):
        raise NotImplementedError("calls the provider's HTTP API")


gateway = Gateway(api_key=os.environ.get("PAYMENTS_API_KEY", ""))
''',
    "services/payments.py": '''"""Payments. Money is always an integer number of cents."""
import logging

from db.repo import PaymentRepo
from services.gateway import gateway

log = logging.getLogger(__name__)


def charge(order, amount_cents, idempotency_key):
    existing = PaymentRepo.by_idempotency_key(idempotency_key)
    if existing:
        return existing
    result = gateway.charge(order.payment_token, amount_cents, idempotency_key=idempotency_key)
    log.info("charged order_id=%s amount_cents=%s", order.id, amount_cents)
    return PaymentRepo.record_charge(order.id, amount_cents, result.reference, idempotency_key)


def refund_charge(order, amount_cents, idempotency_key):
    existing = PaymentRepo.by_idempotency_key(idempotency_key)
    if existing:
        return existing
    with PaymentRepo.transaction():
        refunded = PaymentRepo.refunded_cents(order.id, for_update=True)
        if refunded + amount_cents > order.paid_cents:
            raise ValueError("refund exceeds the amount paid")
        result = gateway.refund(order.charge_reference, amount_cents, idempotency_key=idempotency_key)
        return PaymentRepo.record_refund(order.id, amount_cents, result.reference, idempotency_key)
''',
    "services/pricing.py": '''"""Prices and totals, in integer cents."""


def line_total_cents(item):
    return item.unit_price_cents * item.quantity


def order_total_cents(order):
    subtotal = sum(line_total_cents(item) for item in order.items)
    discount = min(order.discount_cents, subtotal)
    return subtotal - discount + order.shipping_cents
''',
    "services/mailer.py": '''"""Sends email through the provider configured in the environment."""


class Mailer:
    def send(self, to, template, data):
        raise NotImplementedError("calls the email provider")


mailer = Mailer()
''',
    "services/notifications.py": '''"""Customer notifications."""
import logging

from services.mailer import mailer

log = logging.getLogger(__name__)


def order_confirmation(user, order):
    mailer.send(to=user.email, template="order_confirmation", data={"order_id": order.id})
    log.info("confirmation sent user_id=%s order_id=%s", user.id, order.id)
''',
    "db/__init__.py": "",
    "db/connection.py": '''"""Database connection. `db.one`, `db.all` and `db.execute` take a query and a tuple of parameters."""


class Database:
    def one(self, query, params=()):
        raise NotImplementedError

    def all(self, query, params=()):
        raise NotImplementedError

    def execute(self, query, params=()):
        raise NotImplementedError


db = Database()
''',
    "db/repo.py": '''"""The only module that talks to the database. Always pass parameters; never format SQL strings."""
from contextlib import contextmanager

from db.connection import db


class OrderRepo:
    @staticmethod
    def get(order_id):
        return db.one("SELECT * FROM orders WHERE id = %s", (order_id,))

    @staticmethod
    def for_user(user_id, offset, limit):
        return db.all(
            "SELECT * FROM orders WHERE user_id = %s ORDER BY created_at DESC OFFSET %s LIMIT %s",
            (user_id, offset, limit),
        )

    @staticmethod
    def items(order_ids):
        return db.all("SELECT * FROM order_items WHERE order_id = ANY(%s)", (list(order_ids),))


class UserRepo:
    @staticmethod
    def by_token(token):
        return db.one(
            "SELECT u.* FROM users u JOIN sessions s ON s.user_id = u.id WHERE s.token = %s", (token,)
        )

    @staticmethod
    def update_name(user_id, name):
        db.execute("UPDATE users SET name = %s WHERE id = %s", (name, user_id))

    @staticmethod
    def search(name_prefix, limit=20):
        return db.all("SELECT id, name FROM users WHERE name ILIKE %s LIMIT %s", (name_prefix + "%", limit))


class PaymentRepo:
    @staticmethod
    def by_idempotency_key(key):
        return db.one("SELECT * FROM payments WHERE idempotency_key = %s", (key,))

    @staticmethod
    def record_charge(order_id, amount_cents, reference, key):
        return db.one(
            "INSERT INTO payments (order_id, kind, amount_cents, reference, idempotency_key) "
            "VALUES (%s, 'charge', %s, %s, %s) RETURNING *",
            (order_id, amount_cents, reference, key),
        )

    @staticmethod
    def record_refund(order_id, amount_cents, reference, key):
        return db.one(
            "INSERT INTO payments (order_id, kind, amount_cents, reference, idempotency_key) "
            "VALUES (%s, 'refund', %s, %s, %s) RETURNING *",
            (order_id, amount_cents, reference, key),
        )

    @staticmethod
    def refunded_cents(order_id, for_update=False):
        lock = " FOR UPDATE" if for_update else ""
        row = db.one(
            "SELECT COALESCE(SUM(amount_cents), 0) AS total FROM payments "
            "WHERE order_id = %s AND kind = 'refund'" + lock,
            (order_id,),
        )
        return row.total

    @staticmethod
    @contextmanager
    def transaction():
        db.execute("BEGIN")
        try:
            yield
            db.execute("COMMIT")
        except Exception:
            db.execute("ROLLBACK")
            raise
''',
    "db/migrations/001_init.sql": """CREATE TABLE users (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    is_admin BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE sessions (
    token TEXT PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users (id)
);

CREATE TABLE orders (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users (id),
    status TEXT NOT NULL,
    paid_cents BIGINT NOT NULL DEFAULT 0,
    discount_cents BIGINT NOT NULL DEFAULT 0,
    shipping_cents BIGINT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX orders_user_id_created_at ON orders (user_id, created_at DESC);

CREATE TABLE order_items (
    id BIGSERIAL PRIMARY KEY,
    order_id BIGINT NOT NULL REFERENCES orders (id),
    unit_price_cents BIGINT NOT NULL,
    quantity INT NOT NULL
);

CREATE TABLE payments (
    id BIGSERIAL PRIMARY KEY,
    order_id BIGINT NOT NULL REFERENCES orders (id),
    kind TEXT NOT NULL,
    amount_cents BIGINT NOT NULL,
    reference TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE
);
""",
    "utils/__init__.py": "",
    "utils/money.py": '''"""Money helpers. Amounts are integer cents."""


def format_cents(cents, currency="USD"):
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents // 100}.{cents % 100:02d} {currency}"


def to_cents(amount_text):
    """Parse '12.34' into 1234 without floats."""
    text = amount_text.strip()
    negative = text.startswith("-")
    whole, _, frac = text.lstrip("-").partition(".")
    value = int(whole or "0") * 100 + int((frac + "00")[:2])
    return -value if negative else value
''',
    "utils/dates.py": '''"""Date helpers."""
from datetime import date, datetime, timezone


def utc_now():
    return datetime.now(timezone.utc)


def format_date(value):
    """Dates are shown as YYYY-MM-DD everywhere."""
    if isinstance(value, datetime):
        value = value.date()
    return value.isoformat()


def days_between(start, end):
    return (end - start).days
''',
    "web/src/api.ts": """export interface Order {
  id: number;
  status: string;
  total: string;
  created_at: string;
}

export async function fetchOrders(page: number): Promise<Order[]> {
  const res = await fetch(`/api/orders?page=${page}`, { credentials: "include" });
  if (!res.ok) throw new Error(`orders request failed: ${res.status}`);
  const body = await res.json();
  return body.orders;
}
""",
    "web/src/i18n.ts": """import en from "../../locales/en.json";
import ar from "../../locales/ar.json";

const messages: Record<string, Record<string, string>> = { en, ar };
let locale = "en";

export function setLocale(next: string) {
  locale = next in messages ? next : "en";
}

export function t(key: string, values: Record<string, string | number> = {}): string {
  const template = messages[locale][key] ?? messages.en[key] ?? key;
  return template.replace(/\\{(\\w+)\\}/g, (_, name) => String(values[name] ?? ""));
}
""",
    "web/src/components/OrderList.tsx": """import { useEffect, useState } from "react";
import { fetchOrders, Order } from "../api";
import { t } from "../i18n";

export function OrderList() {
  const [orders, setOrders] = useState<Order[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchOrders(1)
      .then(setOrders)
      .catch((e) => setError(String(e)));
  }, []);

  if (error) return <p role="alert">{t("orders.error")}</p>;
  return (
    <ul aria-label={t("orders.title")}>
      {orders.map((o) => (
        <li key={o.id}>
          {t("orders.item", { id: o.id })} — {o.total}
        </li>
      ))}
    </ul>
  );
}
""",
    "web/src/components/Checkout.tsx": """import { useState } from "react";
import { t } from "../i18n";

export function Checkout({ onPay }: { onPay: (email: string) => Promise<void> }) {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      await onPay(email);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="checkout">
      <label htmlFor="email">{t("checkout.email")}</label>
      <input id="email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
      <button type="submit" disabled={busy}>
        {t("checkout.pay")}
      </button>
    </form>
  );
}
""",
    "web/src/components/checkout.css": """.checkout {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-inline-start: 16px;
  text-align: start;
}
""",
    "locales/en.json": """{
  "orders.title": "Your orders",
  "orders.error": "We couldn't load your orders.",
  "orders.item": "Order {id}",
  "checkout.email": "Email",
  "checkout.pay": "Pay now"
}
""",
    "locales/ar.json": """{
  "orders.title": "طلباتك",
  "orders.error": "تعذر تحميل طلباتك.",
  "orders.item": "الطلب {id}",
  "checkout.email": "البريد الإلكتروني",
  "checkout.pay": "ادفع الآن"
}
""",
    "infra/Dockerfile": """FROM python:3.12.7-slim
RUN useradd --create-home app
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
USER app
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"
CMD ["gunicorn", "app:create_app()", "--bind", "0.0.0.0:8000"]
""",
    "infra/main.tf": """resource "aws_security_group" "api" {
  name   = "tiny-shop-api"
  vpc_id = var.vpc_id

  ingress {
    from_port       = 8000
    to_port         = 8000
    protocol        = "tcp"
    security_groups = [aws_security_group.load_balancer.id]
  }
}

resource "aws_db_instance" "main" {
  identifier          = "tiny-shop"
  engine              = "postgres"
  instance_class      = "db.t4g.small"
  username            = "shop"
  password            = var.db_password
  deletion_protection = true
  storage_encrypted   = true
}
""",
    "infra/k8s/deployment.yaml": """apiVersion: apps/v1
kind: Deployment
metadata:
  name: tiny-shop-api
spec:
  replicas: 3
  selector:
    matchLabels:
      app: tiny-shop-api
  template:
    metadata:
      labels:
        app: tiny-shop-api
    spec:
      securityContext:
        runAsNonRoot: true
      containers:
        - name: api
          image: ghcr.io/example/tiny-shop-api:1.4.2
          ports:
            - containerPort: 8000
          resources:
            requests: {cpu: 250m, memory: 256Mi}
            limits: {cpu: "1", memory: 512Mi}
          readinessProbe:
            httpGet: {path: /health, port: 8000}
""",
    "tests/__init__.py": "",
    "tests/fakes.py": '''"""Small fakes for tests."""
from types import SimpleNamespace


def order(**kw):
    base = dict(id=1, user_id=7, status="paid", paid_cents=1000, discount_cents=0, shipping_cents=0,
                items=[], charge_reference="ch_1", payment_token="tok_1")
    base.update(kw)
    return SimpleNamespace(**base)


def item(unit_price_cents, quantity):
    return SimpleNamespace(unit_price_cents=unit_price_cents, quantity=quantity)
''',
    "tests/test_pricing.py": '''from services.pricing import order_total_cents
from tests.fakes import item, order


def test_total_adds_items_and_shipping():
    o = order(items=[item(250, 2), item(100, 1)], shipping_cents=500)
    assert order_total_cents(o) == 1100


def test_discount_never_makes_total_negative():
    o = order(items=[item(300, 1)], discount_cents=1000)
    assert order_total_cents(o) == 0
''',
    "tests/test_money.py": '''import pytest

from utils.money import format_cents, to_cents


@pytest.mark.parametrize("text,cents", [("12.34", 1234), ("0.5", 50), ("-1.50", -150), ("7", 700)])
def test_to_cents(text, cents):
    assert to_cents(text) == cents


def test_format_cents():
    assert format_cents(1234) == "12.34 USD"
    assert format_cents(-5) == "-0.05 USD"
''',
    "web/src/components/OrderList.test.tsx": """import { describe, expect, it } from "vitest";
import { t } from "../i18n";

describe("OrderList text", () => {
  it("formats the order label", () => {
    expect(t("orders.item", { id: 42 })).toBe("Order 42");
  });
});
""",
}
