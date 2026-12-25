"""Gera os arquivos de todos os estados de uma ou mais regiões e o index.json.

Uso: python todos.py <pasta de saída> <regiao=extrato.osm.pbf> [...]
     python todos.py out sudeste=sudeste-latest.osm.pbf

O index.json mantém os estados das outras regiões que já estiverem na pasta.
"""
import datetime
import hashlib
import json
import subprocess
import sys
from pathlib import Path

REGIONS = {
    "norte": "AC AM AP PA RO RR TO",
    "nordeste": "AL BA CE MA PB PE PI RN SE",
    "centro-oeste": "DF GO MS MT",
    "sudeste": "ES MG RJ SP",
    "sul": "PR RS SC",
}
# Retângulo folgado de cada estado: sul, oeste, norte, leste (o mesmo de StatePack.STATES).
BBOX = {
    "AC": [-11.2, -74.0, -7.1, -66.6], "AL": [-10.6, -38.3, -8.8, -35.1], "AP": [-1.3, -54.9, 4.5, -49.8],
    "AM": [-9.9, -73.9, 2.3, -56.1], "BA": [-18.4, -46.7, -8.5, -37.3], "CE": [-7.9, -41.5, -2.7, -37.2],
    "DF": [-16.1, -48.3, -15.4, -47.3], "ES": [-21.4, -41.9, -17.8, -39.6], "GO": [-19.5, -53.3, -12.4, -45.9],
    "MA": [-10.3, -48.8, -1.0, -41.8], "MT": [-18.1, -61.7, -7.3, -50.2], "MS": [-24.1, -58.2, -17.1, -50.9],
    "MG": [-23.0, -51.1, -14.2, -39.8], "PA": [-9.9, -58.9, 2.6, -46.0], "PB": [-8.4, -38.8, -6.0, -34.7],
    "PR": [-26.8, -54.7, -22.5, -48.0], "PE": [-9.5, -41.4, -7.2, -34.8], "PI": [-11.0, -46.0, -2.7, -40.3],
    "RJ": [-23.4, -44.9, -20.7, -40.9], "RN": [-7.0, -38.6, -4.8, -34.9], "RS": [-33.8, -57.7, -27.0, -49.6],
    "RO": [-13.7, -66.9, -7.9, -59.7], "RR": [-1.6, -64.9, 5.3, -58.8], "SC": [-29.4, -53.9, -25.9, -48.3],
    "SP": [-25.4, -53.2, -19.7, -44.1], "SE": [-11.6, -38.3, -9.5, -36.3], "TO": [-13.5, -50.8, -5.1, -45.7],
}


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    index_file = out / "index.json"
    index = {m["uf"]: m for m in json.loads(index_file.read_text())["maps"]} if index_file.exists() else {}
    generator = Path(__file__).with_name("gerar.py")
    today = int(datetime.date.today().strftime("%Y%m%d"))
    failed = []
    for arg in sys.argv[2:]:
        region, extract = arg.split("=", 1)
        for uf in REGIONS[region].split():
            target = out / f"{uf.lower()}.clim"
            partial = target.with_suffix(".tmp")
            # Um estado com problema não derruba os outros: fica o arquivo da vez anterior.
            if subprocess.run([sys.executable, str(generator), extract, uf, str(partial)]).returncode != 0:
                partial.unlink(missing_ok=True)
                failed.append(uf)
                continue
            partial.replace(target)
            data = target.read_bytes()
            index[uf] = {"uf": uf, "file": target.name, "date": today, "size": len(data),
                         "sha256": hashlib.sha256(data).hexdigest(), "bbox": BBOX[uf]}
    index_file.write_text(json.dumps({"maps": [index[k] for k in sorted(index)]}, indent=1) + "\n")
    if failed:
        sys.exit("Falharam: " + " ".join(failed))


if __name__ == "__main__":
    main()
