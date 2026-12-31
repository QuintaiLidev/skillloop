from copy import deepcopy
import pytest
from scripts.live_technical_acceptance import validate_packet, FILES

def valid_packet():
    files=sorted(FILES)
    labels=["PASS"]*9+["FAIL"]*6+["PARTIAL"]*2+["INCONCLUSIVE"]
    cases=[dict(id="K41",expected="INCONCLUSIVE",answer="regression-1"),
           dict(id="A57",expected="PASS",answer="regression-2")]
    for i,label in enumerate(labels,1):
        cases.append(dict(id=f"HB{i:02d}",expected=label,answer=f"answer-{i}",
                          role=["general","sdet","backend"][i%3],seed_file=files[i%3]))
    return dict(cases=cases)

def test_release_packet_complete():
    assert len(validate_packet(valid_packet()))==20

@pytest.mark.parametrize("mutation",[
    lambda p:p["cases"].pop(),
    lambda p:p.update(cases=[p["cases"][0]]),
    lambda p:p.update(cases=[p["cases"][1]]),
    lambda p:p["cases"][2].update(expected="FAIL"),
    lambda p:p["cases"][0].update(id="OTHER"),
    lambda p:p["cases"][0].update(expected="PASS"),
    lambda p:p["cases"][3].update(answer=p["cases"][2]["answer"]),
    lambda p:[x.update(role="sdet") for x in p["cases"][2:]],
])
def test_release_packet_rejects_missing_or_unbalanced_controls(mutation):
    p=valid_packet(); mutation(p)
    with pytest.raises(RuntimeError):validate_packet(p)
