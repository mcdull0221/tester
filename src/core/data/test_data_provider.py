"""Test data generator — generates test values by field type."""
from __future__ import annotations
import random
import string
from datetime import datetime, timedelta


class TestDataProvider:
    """Generate test data by field type with strategy support."""

    FIELD_STRATEGIES = {
        "phone": "phone",
        "email": "email",
        "date": "date",
        "amount": "amount",
        "name": "name",
        "text": "text",
        "password": "password",
        "id_card": "id_card",
    }

    def generate(self, field_type: str, strategy: str = "normal") -> str:
        """Generate test value for field type.

        Args:
            field_type: phone / email / date / amount / name / text / password / id_card
            strategy: normal / boundary / edge_case
        Returns:
            Generated test value as string
        """
        if strategy == "boundary":
            return self._generate_boundary(field_type)
        elif strategy == "edge_case":
            return self._generate_edge_case(field_type)
        else:
            return self._generate_normal(field_type)

    def _generate_normal(self, field_type: str) -> str:
        """Generate normal valid data."""
        generators = {
            "phone": lambda: "1" + "".join(random.choices(string.digits, k=10)),
            "email": lambda: f"test{random.randint(1000, 9999)}@example.com",
            "date": lambda: (datetime.now() - timedelta(days=random.randint(0, 365))).strftime("%Y-%m-%d"),
            "amount": lambda: f"{random.uniform(0.01, 9999):.2f}",
            "name": lambda: f"测试用户{random.randint(1, 100)}",
            "text": lambda: "".join(random.choices(string.ascii_letters + "测试数据", k=random.randint(5, 20))),
            "password": lambda: "Test@12345",
            "id_card": lambda: f"33010219900101{random.randint(1000, 9999)}",
        }
        generator = generators.get(field_type, generators["text"])
        return generator()

    def _generate_boundary(self, field_type: str) -> str:
        """Generate boundary values."""
        boundaries = {
            "phone": ["0", "1" + "0" * 10, "1" + "9" * 10],
            "email": ["", "a@b.c", "test@" + "a" * 255 + ".com"],
            "date": ["1900-01-01", "2099-12-31", "0000-00-00"],
            "amount": ["0", "0.0", "99999", "99999.0"],
            "name": ["", "a", "a" * 100],
            "text": ["", "a", "a" * 1000],
            "password": ["", "a", "a" * 128],
            "id_card": ["", "0" * 18, "9" * 18],
        }
        options = boundaries.get(field_type, ["", "a"])
        return random.choice(options)

    def _generate_edge_case(self, field_type: str) -> str:
        """Generate edge case values (special characters, injection, etc.)."""
        edge_cases = {
            "phone": ["abc", "+86-13800138000", "138 0013 8000"],
            "email": ["test@", "@test.com", "test@.com", "test<script>alert(1)</script>@test.com"],
            "date": ["not-a-date", "2024-13-01", "2024-02-30"],
            "amount": ["-1", "abc", "NaN", "1e10"],
            "name": ["<script>alert(1)</script>", "Robert'); DROP TABLE users;--", "🎉"],
            "text": ["<script>alert(1)</script>", "' OR '1'='1", "\\n\\r\\t", "🎉🚀🔥"],
            "password": [" ", "\\t\\n", "' OR '1'='1"],
            "id_card": ["abc", "123456789012345678", "000000000000000000"],
        }
        options = edge_cases.get(field_type, ["<script>alert(1)</script>"])
        return random.choice(options)
