"""Measure parameterized Java receivers alongside the original sibling controls."""
from pathlib import Path

from java_records import cases, measure
from review_calls import arguments


def parameter_cases():
    yield from cases()
    yield Path(__file__).parent / "fixtures/java144/Client.java", ["shop.Client"], {
        "shop/Pair.left:()Ljava/lang/Object;": ("label", 4, 2),
        "shop/Pair.first:()Ljava/lang/Object;": ("label", 4, 2),
        "shop/Pair.second:()Ljava/lang/Object;": ("any", 5, 2),
    }


if __name__ == "__main__":
    measure(arguments(__doc__, archive=False), parameter_cases)
