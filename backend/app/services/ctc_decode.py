from typing import Tuple

import numpy as np

BLANK = 10


def _collapse(path) -> str:
    chars, prev = [], BLANK
    for k in path:
        k = int(k)
        if k != BLANK and k != prev:
            chars.append(str(k))
        prev = k
    return "".join(chars)


def greedy_path(log_probs: np.ndarray) -> Tuple[str, float]:
    """log_probs: [T, C]. Trả chuỗi giải mã tham lam và tổng log-prob của đường đi."""
    best = log_probs.argmax(1)
    return _collapse(best), float(log_probs.max(1).sum())


def fixed_length_path(log_probs: np.ndarray, length: int) -> Tuple[str, float]:
    """Đường đi CTC có xác suất lớn nhất trong các đường đi rút gọn ra đúng `length` ký tự (Viterbi)."""
    T, C = log_probs.shape
    if length <= 0 or length > T:
        return greedy_path(log_probs)

    neg = -1e18
    score = np.full((length + 1, C), neg)
    score[0, BLANK] = log_probs[0, BLANK]
    score[1, :BLANK] = log_probs[0, :BLANK]
    back = np.zeros((T, length + 1, C, 2), dtype=np.int16)

    for t in range(1, T):
        new = np.full_like(score, neg)
        bp = np.zeros((length + 1, C, 2), dtype=np.int16)
        new[:, BLANK] = score.max(1) + log_probs[t, BLANK]
        bp[:, BLANK, 0] = np.arange(length + 1)
        bp[:, BLANK, 1] = score.argmax(1)
        order = np.argsort(-score, axis=1)
        for n in range(length + 1):
            for d in range(BLANK):
                stay = score[n, d]
                emit, p = neg, 0
                if n > 0:
                    p = order[n - 1, 0] if order[n - 1, 0] != d else order[n - 1, 1]
                    emit = score[n - 1, p]
                if stay >= emit:
                    new[n, d] = stay + log_probs[t, d]
                    bp[n, d] = (n, d)
                else:
                    new[n, d] = emit + log_probs[t, d]
                    bp[n, d] = (n - 1, p)
        score = new
        back[t] = bp

    s = int(score[length].argmax())
    total = float(score[length, s])
    n, path = length, []
    for t in range(T - 1, 0, -1):
        path.append(s)
        n, s = back[t, n, s]
    path.append(s)
    return _collapse(path[::-1]), total


def sequence_to_index(seq: str, integer_digits: int = 5, decimal_digits: int = 3) -> float:
    """Đổi chuỗi OCR thành chỉ số m³.

    Chuỗi dài đúng integer_digits + decimal_digits (vd 00322032 với quy ước 5 + 3) được tách phần
    thập phân (322.032); các độ dài khác giữ cách đọc số nguyên như trước.
    """
    digits = "".join(ch for ch in seq if ch.isdigit())
    if not digits:
        return 0.0
    if decimal_digits > 0 and len(digits) == integer_digits + decimal_digits:
        return float(f"{int(digits[:integer_digits])}.{digits[integer_digits:]}")
    return float(int(digits))
