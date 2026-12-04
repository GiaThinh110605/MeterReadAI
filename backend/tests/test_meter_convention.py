import itertools

import numpy as np
from fastapi.testclient import TestClient

from app.services.ctc_decode import BLANK, fixed_length_path, greedy_path, sequence_to_index


def _collapse(path):
    out, prev = [], BLANK
    for k in path:
        if k != BLANK and k != prev:
            out.append(str(k))
        prev = k
    return "".join(out)


def test_sequence_to_index_follows_5_plus_3_convention():
    assert sequence_to_index("00322032") == 322.032
    assert sequence_to_index("00143703") == 143.703
    assert sequence_to_index("01258") == 1258.0
    assert sequence_to_index("012345") == 12345.0
    assert sequence_to_index("") == 0.0


def test_fixed_length_path_is_best_path_with_that_length():
    rng = np.random.default_rng(0)
    for _ in range(10):
        T, length = 5, int(rng.integers(1, 5))
        lp = np.log(rng.dirichlet(np.ones(11) * 0.5, size=T))
        best, best_score = None, -1e18
        for path in itertools.product(range(11), repeat=T):
            text = _collapse(path)
            if len(text) != length:
                continue
            s = lp[np.arange(T), path].sum()
            if s > best_score:
                best, best_score = text, s
        text, s = fixed_length_path(lp, length)
        assert len(text) == length
        assert abs(s - best_score) < 1e-9


def test_fixed_length_path_keeps_greedy_when_length_matches():
    rng = np.random.default_rng(1)
    lp = np.log(rng.dirichlet(np.ones(11) * 0.3, size=26))
    text, score = greedy_path(lp)
    fixed_text, fixed_score = fixed_length_path(lp, len(text))
    assert fixed_text == text
    assert abs(fixed_score - score) < 1e-9


def test_large_consumption_requires_correction_flow(client: TestClient):
    # Đồng hồ 1 có previous_index = 1240.0; 00322032 đọc sai thành 322032 m³
    payload = {
        "meterId": 1,
        "billingPeriod": "2025-05",
        "confirmedIndex": 322032.0,
        "isModified": False,
        "originalAIValue": "00322032",
        "recordedBy": "NV-4881"
    }
    response = client.post("/api/v1/readings", json=payload)
    assert response.status_code == 422
    assert "vượt ngưỡng" in response.json()["detail"]

    payload.update({"confirmedIndex": 1600.0, "isModified": True,
                    "correctionReason": "Đồng hồ mới thay, nhân viên xác nhận tại chỗ"})
    response = client.post("/api/v1/readings", json=payload)
    assert response.status_code == 201
    assert response.json()["readingStatus"] == "CORRECTED"
