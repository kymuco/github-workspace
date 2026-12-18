def add(a: int, b: int) -> int:
    return a + b


if __name__ == '__main__':
    assert add(2, 3) == 5
    assert add(-2, 2) == 0
    print('INSTANT_SMOKE_OK')
