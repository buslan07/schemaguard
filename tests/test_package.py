import re

import schemaguard


def test_version_is_semantic() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", schemaguard.__version__)
