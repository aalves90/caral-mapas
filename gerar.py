"""Gera o arquivo de velocidades máximas de um estado a partir de um extrato .osm.pbf.

Uso: python gerar.py <extrato.osm.pbf> <UF> <saida.clim>

Dados (c) colaboradores do OpenStreetMap, licença ODbL: o crédito tem de aparecer no app.

Formato CLIM 1 (inteiros big-endian, o padrão do DataInputStream):
  "CLIM", u8 versão, u32 data aaaammdd, u16 nº de blocos
  índice: por bloco i16 lat, i16 lon (piso de graus*10), u32 posição, u32 tamanho
  bloco (zlib): vias em sequência: u8 km/h, u16 nº de pontos, i32 lat, i32 lon (graus*1e5),
  depois i16 dlat, i16 dlon por ponto.
"""
import datetime
import struct
import sys
import zlib
from collections import defaultdict

import osmium

SCALE = 100_000
BAND = 0.02


def state_ways(path, uf):
    """Ids das vias que formam a divisa do estado."""
    for r in osmium.FileProcessor(path, osmium.osm.RELATION):
        if r.tags.get("ISO3166-2") == f"BR-{uf}" and r.tags.get("boundary") == "administrative":
            return {m.ref for m in r.members if m.type == "w"}
    sys.exit(f"Divisa de BR-{uf} não está no extrato.")


def parse_limit(value):
    return int(value) if value and value.isdigit() and 5 <= int(value) <= 130 else None


def read(path, border_ids):
    border, roads = [], []
    ways = osmium.FileProcessor(path).with_locations().with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
    for w in ways:
        is_border = w.id in border_ids
        limit = parse_limit(w.tags.get("maxspeed")) if "highway" in w.tags else None
        if not is_border and limit is None:
            continue
        points = [(n.lat, n.lon) for n in w.nodes if n.location.valid()]
        if is_border:
            border.extend(zip(points, points[1:]))
        if limit is not None and len(points) > 1:
            roads.append((limit, points))
    return border, roads


def inside_test(border):
    """Regra par-ímpar sobre as arestas da divisa, separadas em faixas de latitude."""
    bands = defaultdict(list)
    for a, b in border:
        low, high = sorted((a[0], b[0]))
        for band in range(int(low // BAND), int(high // BAND) + 1):
            bands[band].append((a, b))

    def inside(lat, lon):
        crossings = 0
        for (lat1, lon1), (lat2, lon2) in bands.get(int(lat // BAND), ()):
            if (lat1 > lat) != (lat2 > lat) and lon < lon1 + (lat - lat1) * (lon2 - lon1) / (lat2 - lat1):
                crossings += 1
        return crossings % 2 == 1

    return inside


def pack(limit, points):
    """Uma ou mais vias: divide quando o passo não cabe em i16 ou há pontos demais."""
    fixed = [(round(lat * SCALE), round(lon * SCALE)) for lat, lon in points]
    chunks, chunk = [], [fixed[0]]
    for p in fixed[1:]:
        last = chunk[-1]
        dlat, dlon = p[0] - last[0], p[1] - last[1]
        steps = max(abs(dlat), abs(dlon)) // 32000 + 1
        for s in range(1, steps + 1):
            chunk.append((last[0] + dlat * s // steps, last[1] + dlon * s // steps))
            if len(chunk) >= 60000:
                chunks.append(chunk)
                chunk = [chunk[-1]]
    chunks.append(chunk)
    out = bytearray()
    for c in chunks:
        if len(c) < 2:
            continue
        out += struct.pack(">BHii", limit, len(c), *c[0])
        for a, b in zip(c, c[1:]):
            out += struct.pack(">hh", b[0] - a[0], b[1] - a[1])
    return out


def main():
    path, uf, target = sys.argv[1], sys.argv[2].upper(), sys.argv[3]
    border, roads = read(path, state_ways(path, uf))
    inside = inside_test(border)
    tiles = defaultdict(bytearray)
    kept = points_total = 0
    for limit, points in roads:
        if not inside(*points[len(points) // 2]):
            continue
        kept += 1
        points_total += len(points)
        data = pack(limit, points)
        # A via entra em todo bloco de 0,1 grau que ela toca.
        for key in {(int(lat * 10 // 1), int(lon * 10 // 1)) for lat, lon in points}:
            tiles[key] += data
    blocks = [(key, zlib.compress(bytes(data), 9)) for key, data in sorted(tiles.items())]
    date = int(datetime.date.today().strftime("%Y%m%d"))
    offset = 11 + 12 * len(blocks)
    with open(target, "wb") as f:
        f.write(b"CLIM" + struct.pack(">BIH", 1, date, len(blocks)))
        for (lat, lon), data in blocks:
            f.write(struct.pack(">hhII", lat, lon, offset, len(data)))
            offset += len(data)
        for _, data in blocks:
            f.write(data)
    largest = max(len(tiles[k]) for k in tiles)
    print(f"vias={kept} pontos={points_total} blocos={len(blocks)} arquivo={offset} maior_bloco_aberto={largest}")


if __name__ == "__main__":
    main()
