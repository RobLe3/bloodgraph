"""Match static field receiver calls against Java 17 bytecode and both pins."""
from pathlib import Path

from java_locals import local_cases
from java_records import measure
from review_calls import arguments


def field_cases():
    yield from local_cases()
    yield Path(__file__).parent / "fixtures/java146/Constants.java", ["shop.Constants"], {
        "shop/Unit.size:()I": [("value", 9, 6), ("value", 9, 6)],
        "shop/Unit.n:()I": ("value", 9, 4),
    }


if __name__ == "__main__":
    measure(arguments(__doc__, archive=False), field_cases)
