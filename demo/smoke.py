"""Run `python demo/smoke.py` after starting the default local demo stack."""
import json
from urllib.request import Request, urlopen

BASE = 'http://localhost:5173'
CONNECTION = '00000000-0000-0000-0000-000000000001'


def read(path, body=None):
    req = Request(BASE + path, data=json.dumps(body).encode() if body else None,
                  headers={'Content-Type': 'application/json'})
    with urlopen(req, timeout=20) as res:
        return json.load(res)


def main():
    if read('/health').get('status') != 'ok':
        raise RuntimeError('API hazır değil')
    schema = read(f'/api/v1/connections/{CONNECTION}/schema?refresh=true')
    if {t['name'] for t in schema['tables']} != {'satislar', 'musteriler'}:
        raise RuntimeError('Beklenmeyen demo şeması')
    cases = [
        ('Son 6 ayın aylık toplam satış tutarı nedir?', 'line', 6),
        ('En çok ciro yapan ilk 5 şehrimiz hangileri?', 'bar', 5),
        ('Kategori bazında satış dağılımı (oran olarak) nedir?', 'pie', 3),
    ]
    for question, kind, n in cases:
        r = read('/api/v1/query', {'connection_id': CONNECTION, 'question': question})
        if r['status'] != 'completed' or r['chart']['chart_type'] != kind:
            raise RuntimeError(f'{kind}: sorgu veya grafik seçimi başarısız')
        rows = r['data']['rows']
        if len(rows) != n or not r['sql']:
            raise RuntimeError(f'{kind}: beklenen {n} satır ve SQL')
        if kind == 'pie':
            shares = {row['kategori']: row['oran'] for row in rows}
            if shares != {'Mobilya': 50, 'Elektronik': 33.33, 'Ofis': 16.67}:
                raise RuntimeError(f'Yüzde hesabı hatalı: {shares}')
        print(f'OK: {kind} ({n})')


if __name__ == '__main__':
    main()
