import re


def solo_numeros(s: str) -> bool:
    return bool(re.fullmatch(r"\d+", s))
