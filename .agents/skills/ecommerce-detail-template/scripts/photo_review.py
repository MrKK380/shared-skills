"""Check manually assigned photography scores. No image inference."""
import argparse

def evaluate(scores, fail=False, unknown=False):
    caps = (25, 20, 15, 10, 10, 10, 10)
    if unknown:
        if scores:
            raise ValueError("待核时不填分数")
        return None, "待调整" if fail else "待核"
    if len(scores) != len(caps) or any(not 0 <= v <= cap for v, cap in zip(scores, caps)):
        raise ValueError(f"请按顺序填七项非负整数，上限 {caps}")
    total = sum(scores)
    state = "核对其余验收" if total >= 90 else "局部返修" if total >= 80 else "复核制作方式"
    return total, "待调整" if fail else state

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scores", nargs="*", type=int)
    p.add_argument("--fail", action="store_true")
    p.add_argument("--unknown", action="store_true")
    a = p.parse_args()
    try:
        total, state = evaluate(a.scores, a.fail, a.unknown)
    except ValueError as exc:
        p.error(str(exc))
    print(total if total is not None else "—", state)
