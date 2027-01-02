"""Measure calls to local Java types alongside the original package controls."""
from pathlib import Path

from java_parameters import parameter_cases
from java_records import measure
from review_calls import arguments


def local_cases():
    yield from parameter_cases()
    yield Path(__file__).parent / "fixtures/java145/Locals.java", ["shop.Client"], {
        "shop/Client$1Item.twice:()I": [("render", 7, 5), ("render", 7, 5)],
        "shop/Client$1Item.n:()I": ("render", 7, 5),
        "shop/Client$2Item.twice:()I": ("other", 12, 10),
        "shop/Item.twice:()I": ("sibling", 16, 2),
    }
    yield Path(__file__).parent / "fixtures/java145/Nested.java", ["shop.Nested"], {
        "shop/Outer$Detail.twice:()I": ("read", 9, 4),
        "shop/Outer$Detail.n:()I": ("read", 9, 4),
        "shop/Outer$Item.load:()I": [("nested", 10, 3), ("direct", 11, 3), ("local", 12, 3)],
        "shop/Item.load:()I": ("shadow", 13, 6),
    }
    yield Path(__file__).parent / "fixtures/java145/Choice.java", ["shop.Choice"], {
        "shop/Choice$1Item.load:()I": ("pick", 8, 7),
    }


if __name__ == "__main__":
    measure(arguments(__doc__, archive=False), local_cases)
