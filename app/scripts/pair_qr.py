"""Offline QR Code, version 4-M, byte mode, fixed mask 0. Only for short ASCII LAN URLs."""

def _mul(x, y):
    product = 0
    while y:
        if y & 1:
            product ^= x
        y >>= 1
        x = (x << 1) ^ (0x11d if x & 128 else 0)
    return product


def _ecc(block):
    # Two equal 32-byte blocks, 18 Reed-Solomon check bytes per block.
    poly = [1]
    root = 1
    for _ in range(18):
        poly.append(0)
        for j in range(len(poly) - 1, 0, -1):
            poly[j] ^= _mul(poly[j - 1], root)
        root = _mul(root, 2)
    buf = list(block) + [0] * 18
    for i in range(32):
        factor = buf[i]
        for j, c in enumerate(poly):
            buf[i+j] ^= _mul(c, factor)
    return buf[32:]


def make_qr(url):
    data = url.encode('ascii')
    if len(data) > 62:
        return []
    bits = '0100' + format(len(data), '08b') + ''.join(format(v, '08b') for v in data) + '0000'
    raw = [int(bits[i:i+8], 2) for i in range(0, len(bits), 8)]
    raw += [0xec, 0x11] * 32
    a, b = raw[:32], raw[32:64]
    stream = ''.join(format(v, '08b') for pair in zip(a+_ecc(a), b+_ecc(b)) for v in pair) + '0000000'
    n = 33
    cells = [[None] * n for _ in range(n)]
    for x, y in [(3, 3), (29, 3), (3, 29), (26, 26)]:
        align = x == 26
        r = 2 if align else 4
        for j in range(max(y-r, 0), min(n, y+r+1)):
            for i in range(max(x-r, 0), min(n, x+r+1)):
                dist = max(abs(i-x), abs(j-y))
                cells[j][i] = int(dist in ((0, 2) if align else (0, 1, 3)))
    for i in range(8, n-8):
        cells[i][6] = cells[6][i] = 1 - i % 2
    for i in range(15):
        flag = (0x5412 >> i) & 1
        cells[i if i < 6 else i+1 if i < 8 else n-15+i][8] = flag
        cells[8][n-i-1 if i < 8 else 7 if i == 8 else 14-i] = flag
    cells[n-8][8] = 1
    k = 0
    for turn, column in enumerate(range(n-1, 0, -2)):
        right = column if column > 6 else column-1
        for step in range(n):
            y = step if turn % 2 else n-1-step
            for x in (right, right-1):
                if cells[y][x] is None:
                    cells[y][x] = int(stream[k]) ^ int((x+y) % 2 == 0)
                    k += 1
    assert k == len(stream)
    return [''.join(map(str, row)) for row in cells]
