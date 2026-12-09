"""
Generador de códigos QR conforme al estándar ISO/IEC 18004 en Python puro
(sin dependencias externas), nivel de corrección de error M (15% recuperación),
modo Byte UTF-8, versiones 1 a 15, y exportación vectorial SVG de alta nitidez
para impresión de credenciales y etiquetas de cosecha AgroKODIT.
"""

import json
import secrets


# =========================================================================
# TABLAS ISO/IEC 18004 — NIVEL DE CORRECCIÓN DE ERROR M (Versiones 1..15)
# =========================================================================
# (version): (total_codewords, ec_per_block, [(num_blocks, data_cw_per_block), ...])
_EC_M_TABLE = {
    1:  (26,  10, [(1, 16)]),
    2:  (44,  16, [(1, 28)]),
    3:  (70,  26, [(1, 44)]),
    4:  (100, 18, [(2, 32)]),
    5:  (134, 24, [(2, 43)]),
    6:  (172, 16, [(4, 27)]),
    7:  (196, 18, [(4, 31)]),
    8:  (242, 22, [(2, 38), (2, 39)]),
    9:  (292, 22, [(3, 36), (2, 37)]),
    10: (346, 26, [(4, 43), (1, 44)]),
    11: (404, 30, [(1, 50), (4, 51)]),
    12: (466, 22, [(6, 36), (2, 37)]),
    13: (532, 22, [(8, 37), (1, 38)]),
    14: (581, 24, [(4, 40), (5, 41)]),
    15: (655, 24, [(5, 41), (5, 42)]),
}

_ALIGNMENT_CENTERS = {
    1:  [],
    2:  [6, 18],
    3:  [6, 22],
    4:  [6, 26],
    5:  [6, 30],
    6:  [6, 34],
    7:  [6, 22, 38],
    8:  [6, 24, 42],
    9:  [6, 26, 46],
    10: [6, 28, 50],
    11: [6, 30, 54],
    12: [6, 32, 58],
    13: [6, 34, 62],
    14: [6, 26, 46, 66],
    15: [6, 26, 48, 70],
}

# Tablas exponencial y logarítmica en GF(256) con polinomio primitivo 0x11D
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator_poly(degree):
    poly = [1]
    for i in range(degree):
        root = _GF_EXP[i]
        nxt = [0] * (len(poly) + 1)
        for j, coef in enumerate(poly):
            nxt[j] ^= coef
            nxt[j + 1] ^= _gf_mul(coef, root)
        poly = nxt
    return poly


def _rs_encode(data_cw, ec_len):
    gen = _rs_generator_poly(ec_len)
    rem = list(data_cw) + [0] * ec_len
    for i in range(len(data_cw)):
        factor = rem[i]
        if factor != 0:
            for j in range(1, len(gen)):
                rem[i + j] ^= _gf_mul(gen[j], factor)
    return rem[len(data_cw):]


def _pick_version(byte_len):
    for ver in range(1, 16):
        _, _, groups = _EC_M_TABLE[ver]
        data_capacity = sum(n * d for n, d in groups)
        cc_bits = 8 if ver <= 9 else 16
        needed_bits = 4 + cc_bits + byte_len * 8
        if needed_bits <= data_capacity * 8:
            return ver, data_capacity
    raise ValueError("El contenido excede la capacidad máxima soportada (versión 15 nivel M).")


def _encode_data_codewords(payload_bytes, version, data_capacity):
    bits = []

    def push(val, length):
        for shift in range(length - 1, -1, -1):
            bits.append((val >> shift) & 1)

    # Modo Byte (0100) + longitud de caracteres
    push(0b0100, 4)
    cc_bits = 8 if version <= 9 else 16
    push(len(payload_bytes), cc_bits)
    for b in payload_bytes:
        push(b, 8)

    # Terminador (hasta 4 ceros)
    max_bits = data_capacity * 8
    term_len = min(4, max_bits - len(bits))
    push(0, term_len)

    # Relleno a límite de byte
    while len(bits) % 8 != 0:
        bits.append(0)

    # Convertir a bytes y rellenar con 0xEC / 0x11 alternados
    codewords = []
    for i in range(0, len(bits), 8):
        byte_val = 0
        for b in bits[i:i + 8]:
            byte_val = (byte_val << 1) | b
        codewords.append(byte_val)

    pad_bytes = (0xEC, 0x11)
    pad_idx = 0
    while len(codewords) < data_capacity:
        codewords.append(pad_bytes[pad_idx % 2])
        pad_idx += 1
    return codewords


def _build_final_codewords(data_cw, version):
    _, ec_len, groups = _EC_M_TABLE[version]
    data_blocks = []
    ec_blocks = []
    offset = 0
    for count, cw_len in groups:
        for _ in range(count):
            blk = data_cw[offset:offset + cw_len]
            offset += cw_len
            data_blocks.append(blk)
            ec_blocks.append(_rs_encode(blk, ec_len))

    # Intercalado estándar ISO/IEC 18004
    result = []
    max_data_len = max(len(b) for b in data_blocks)
    for i in range(max_data_len):
        for blk in data_blocks:
            if i < len(blk):
                result.append(blk[i])
    for i in range(ec_len):
        for eblk in ec_blocks:
            result.append(eblk[i])
    return result


def _format_bits_m(mask_id):
    # Nivel M = 00
    data = (0b00 << 3) | mask_id
    rem = data << 10
    for shift in range(4, -1, -1):
        if rem & (1 << (shift + 10)):
            rem ^= 0x537 << shift
    return ((data << 10) | rem) ^ 0x5412


def _version_bits(version):
    rem = version << 12
    for shift in range(5, -1, -1):
        if rem & (1 << (shift + 12)):
            rem ^= 0x1F25 << shift
    return (version << 12) | rem


def _mask_condition(mask_id, r, c):
    if mask_id == 0:
        return (r + c) % 2 == 0
    if mask_id == 1:
        return r % 2 == 0
    if mask_id == 2:
        return c % 3 == 0
    if mask_id == 3:
        return (r + c) % 3 == 0
    if mask_id == 4:
        return ((r // 2) + (c // 3)) % 2 == 0
    if mask_id == 5:
        return ((r * c) % 2) + ((r * c) % 3) == 0
    if mask_id == 6:
        return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
    return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0


def _build_base_matrix(version):
    size = 17 + 4 * version
    matrix = [[0] * size for _ in range(size)]
    reserved = [[False] * size for _ in range(size)]

    def set_mod(r, c, val):
        if 0 <= r < size and 0 <= c < size:
            matrix[r][c] = 1 if val else 0
            reserved[r][c] = True

    # 1. Patrones de búsqueda (3 esquinas) + separadores blancos
    for tr, tc in ((0, 0), (0, size - 7), (size - 7, 0)):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = tr + dr, tc + dc
                if 0 <= r < size and 0 <= c < size:
                    in_finder = 0 <= dr <= 6 and 0 <= dc <= 6
                    is_dark = in_finder and (
                        dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4)
                    )
                    set_mod(r, c, is_dark)

    # 2. Patrones de temporización
    for i in range(8, size - 8):
        val = (i % 2 == 0)
        set_mod(6, i, val)
        set_mod(i, 6, val)

    # 3. Patrones de alineación
    centers = _ALIGNMENT_CENTERS[version]
    for cr in centers:
        for cc in centers:
            if reserved[cr][cc]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    is_dark = max(abs(dr), abs(dc)) != 1
                    set_mod(cr + dr, cc + dc, is_dark)

    # 4. Reservar zonas de información de formato y módulo oscuro fijo
    for i in range(9):
        if not reserved[8][i]:
            reserved[8][i] = True
        if not reserved[i][8]:
            reserved[i][8] = True
    for i in range(size - 8, size):
        reserved[8][i] = True
        reserved[i][8] = True
    set_mod(4 * version + 9, 8, True)

    # 5. Información de versión (versiones >= 7)
    if version >= 7:
        vbits = _version_bits(version)
        for i in range(18):
            bit = (vbits >> i) & 1
            r = i // 3
            c = size - 11 + (i % 3)
            set_mod(r, c, bit)
            set_mod(c, r, bit)

    return matrix, reserved


def _place_codewords(matrix, reserved, codewords):
    size = len(matrix)
    bits = []
    for cw in codewords:
        for shift in range(7, -1, -1):
            bits.append((cw >> shift) & 1)

    bit_idx = 0
    col = size - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for c in (col, col - 1):
                if not reserved[r][c]:
                    matrix[r][c] = bits[bit_idx] if bit_idx < len(bits) else 0
                    bit_idx += 1
        upward = not upward
        col -= 2


def _apply_format_info(matrix, mask_id):
    size = len(matrix)
    fbits = _format_bits_m(mask_id)

    def b(idx):
        return (fbits >> idx) & 1

    # Copia 1 (alrededor de esquina superior izquierda)
    coords_1 = [
        (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
        (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
    ]
    for i, (r, c) in enumerate(coords_1):
        matrix[r][c] = b(14 - i)

    # Copia 2 (esquina inferior izquierda y superior derecha)
    for i in range(7):
        matrix[size - 1 - i][8] = b(14 - i)
    for i in range(8):
        matrix[8][size - 8 + i] = b(7 - i)


def _penalty_score(matrix):
    size = len(matrix)
    penalty = 0

    # N1: 5+ módulos iguales consecutivos en fila/columna
    for r in range(size):
        run_color = matrix[r][0]
        run_len = 1
        for c in range(1, size):
            if matrix[r][c] == run_color:
                run_len += 1
            else:
                if run_len >= 5:
                    penalty += 3 + (run_len - 5)
                run_color = matrix[r][c]
                run_len = 1
        if run_len >= 5:
            penalty += 3 + (run_len - 5)

    for c in range(size):
        run_color = matrix[0][c]
        run_len = 1
        for r in range(1, size):
            if matrix[r][c] == run_color:
                run_len += 1
            else:
                if run_len >= 5:
                    penalty += 3 + (run_len - 5)
                run_color = matrix[r][c]
                run_len = 1
        if run_len >= 5:
            penalty += 3 + (run_len - 5)

    # N2: bloques 2x2 del mismo color
    for r in range(size - 1):
        for c in range(size - 1):
            v = matrix[r][c]
            if v == matrix[r][c + 1] == matrix[r + 1][c] == matrix[r + 1][c + 1]:
                penalty += 3

    # N3: patrón tipo finder 1011101 con 4 blancos a un lado
    p1 = (1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0)
    p2 = (0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1)
    for r in range(size):
        row = matrix[r]
        for c in range(size - 10):
            seg = tuple(row[c:c + 11])
            if seg == p1 or seg == p2:
                penalty += 40
    for c in range(size):
        col_vals = [matrix[r][c] for r in range(size)]
        for r in range(size - 10):
            seg = tuple(col_vals[r:r + 11])
            if seg == p1 or seg == p2:
                penalty += 40

    # N4: proporción de módulos oscuros respecto al 50%
    dark = sum(sum(row) for row in matrix)
    total = size * size
    k = abs((dark * 100 // total) - 50) // 5
    penalty += k * 10
    return penalty


def generar_matriz_qr(texto):
    """Devuelve la matriz booleana (0/1) de un código QR ISO/IEC 18004 nivel M."""
    payload_bytes = texto.encode('utf-8')
    version, data_capacity = _pick_version(len(payload_bytes))
    data_cw = _encode_data_codewords(payload_bytes, version, data_capacity)
    final_cw = _build_final_codewords(data_cw, version)

    base, reserved = _build_base_matrix(version)
    _place_codewords(base, reserved, final_cw)

    size = len(base)
    best_matrix = None
    best_score = None

    for mask_id in range(8):
        cand = [row[:] for row in base]
        for r in range(size):
            for c in range(size):
                if not reserved[r][c] and _mask_condition(mask_id, r, c):
                    cand[r][c] ^= 1
        _apply_format_info(cand, mask_id)
        score = _penalty_score(cand)
        if best_score is None or score < best_score:
            best_score = score
            best_matrix = cand

    return best_matrix


def generar_svg_qr(texto, border=4, color_oscuro="#0F1F17", color_fondo="#FFFFFF"):
    """Genera un SVG compacto y nítido (un solo <path>) escalable para impresión."""
    matrix = generar_matriz_qr(texto)
    size = len(matrix)
    full = size + border * 2

    # Construir un solo <path> agrupando segmentos horizontales contiguos
    cmds = []
    for r, row in enumerate(matrix):
        y = r + border
        c = 0
        while c < size:
            if row[c]:
                start = c
                while c < size and row[c]:
                    c += 1
                w = c - start
                cmds.append(f"M{start + border} {y}h{w}v1h-{w}z")
            else:
                c += 1

    path_d = "".join(cmds)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {full} {full}" '
        f'shape-rendering="crispEdges" role="img" aria-label="Código QR AgroKODIT">'
        f'<rect width="100%" height="100%" fill="{color_fondo}"/>'
        f'<path d="{path_d}" fill="{color_oscuro}"/>'
        f'</svg>'
    )


def generar_codigo_unico_qr(usuario):
    """Genera un código identificador único y legible para la credencial QR."""
    sufijo = secrets.token_hex(4).upper()
    return f"AK-QR-{usuario.id:05d}-{sufijo}"


def construir_payload_qr(usuario, codigo):
    """Construye el JSON estructurado que leerá la futura app móvil de cosecha.
    Cada escaneo registra 1 capacho de 4,5 kg asignado al trabajador/contratista."""
    datos = {
        "app": "AgroKODIT",
        "v": 1,
        "codigo": codigo,
        "id": usuario.id,
        "rut": usuario.rut,
        "nombre": usuario.get_full_name().strip() or usuario.rut,
        "rol": usuario.rol,
        "telefono": usuario.telefono or "",
        "unidad": "capacho",
        "peso_capacho_kg": 4.5,
    }
    if usuario.rol == "TRABAJADOR" and usuario.contratista_id:
        datos["contratista_id"] = usuario.contratista_id
        datos["contratista"] = usuario.contratista.get_full_name().strip() or usuario.contratista.rut
        datos["contratista_rut"] = usuario.contratista.rut
    return json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
