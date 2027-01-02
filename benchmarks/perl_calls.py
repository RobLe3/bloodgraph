"""Audit qualified Perl package calls. Never run the reviewer's source."""
from collections import Counter
import hashlib
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

from review_calls import arguments, compare, script_fixtures

EXPECTED = Counter([
    ("ask_local", "Entry.pm", "base_rate"),
    ("ask_unique", "Tariff.pm", "extra_rate"),
    ("ask_shared", "Tariff.pm", "zone_rate"),
])


def fixtures(archive):
    yield from script_fixtures(archive, "Perl", ("Entry.pm", "Tariff.pm", "Other.pm"))


def oracle():
    """Trace only the two trusted in-tree fixtures from a fresh search root."""
    with TemporaryDirectory() as td:
        root = Path(td)
        for name, digest in [
            ("basket.pl", "267cd1a691f3473d0f1f7e368a535e7d235cfdee3c9c55e3c089d2b97eaf7744"),
            ("lib/Market/Cost.pm", "333cc5681b392032b16fce755e1cf25c8c2bed6e1ebda0ba140744343d996e5f"),
        ]:
            data = (Path(__file__).resolve().parents[1] / "tests/fixtures/perl" / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"review changed fixture: {name}")
            (root / name).parent.mkdir(exist_ok=True, parents=True)
            (root / name).write_bytes(data)
        probe = r"""
BEGIN { $^P |= 1 }
sub DB::sub {
    my $target = $DB::sub;
    print "$target\n" if $target =~ /^(?:Cart|Refund|Market::Cost)::/;
    goto &$target;
}
require "./basket.pl";
die unless Cart::total() == 16 && Cart::pair() == 26 && Refund::fee() == 5;
die unless Cart::label() eq "Market::Cost::net()" && Cart::saved() == \&Market::Cost::net;
"""
        trace = sp.check_output(["/usr/bin/perl", "-Ilib", "-e", probe], cwd=root,
                                env={"PATH": "/usr/bin:/bin", "HOME": td},
                                text=True, timeout=5).splitlines()
        if trace != ["Cart::total", "Cart::cents", "Market::Cost::net", "Market::Cost::cents",
                     "Cart::pair", "Market::Cost::cents", "Market::Cost::cents", "Refund::fee",
                     "Refund::cents", "Cart::label", "Cart::saved"]:
            raise ValueError(trace)
        return trace


if __name__ == "__main__":
    version = sp.check_output(["/usr/bin/perl", "-e", "print $^V"], env={}, text=True)
    compare(arguments(__doc__), fixtures, lambda tree, evidence: None, "Entry.pm", EXPECTED,
            {"perl": version, "fixture_trace": oracle()},
            undiscovered=("baseline", "release", "development"))
