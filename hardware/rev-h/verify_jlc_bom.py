#!/usr/bin/env python3
"""Check every BOM line against JLCPCB's public parts catalogue (stock, MPN, package, library type).

Only LCSC part numbers and nothing about the project are sent. Stock changes daily: re-run before ordering.

    python3 verify_jlc_bom.py [boards]     number of assembled boards in the order, 5 when left out

A line counts as short when JLCPCB holds less than twice what the order places (the margin covers the
extra pieces JLCPCB takes for its machines and other customers' orders the same day).
"""
import json, sys, urllib.request, datetime
from pathlib import Path
from collections import OrderedDict
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import design as D

URL = 'https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList/v2'
BOARDS = int(sys.argv[1]) if len(sys.argv) > 1 else 5


def lookup(code):
    body = json.dumps({'keyword': code, 'currentPage': 1, 'pageSize': 10}).encode()
    req = urllib.request.Request(URL, data=body, headers={'content-type': 'application/json', 'user-agent': 'Mozilla/5.0'})
    d = json.load(urllib.request.urlopen(req, timeout=30))
    for c in ((d.get('data') or {}).get('componentPageInfo') or {}).get('list') or []:
        if c.get('componentCode') == code:
            pr = c.get('componentPrices') or []
            return dict(code=code, mpn=c.get('componentModelEn'), brand=c.get('componentBrandEn'),
                        package=c.get('componentSpecificationEn'), stock=c.get('stockCount'),
                        library='basic' if c.get('componentLibraryType') == 'base' else 'extended',
                        unit_price_usd=pr[0].get('productPrice') if pr else None, description=(c.get('describe') or '')[:140])
    return None


lines = OrderedDict()
for part in D.PARTS:
    if part['bom']:
        lines.setdefault(part['lcsc'], dict(mpn=part['mpn'], value=part['value'], refs=[]))['refs'].append(part['ref'])
out, problems, total, ext = [], [], 0.0, 0
for code, line in lines.items():
    try:
        r = lookup(code)
    except Exception as e:
        r = None
        problems.append(f'{code}: lookup failed ({e})')
    row = dict(lcsc=code, design_mpn=line['mpn'], value=line['value'], qty=len(line['refs']), refs=line['refs'], jlc=r)
    out.append(row)
    if not r:
        problems.append(f'{code} ({line["mpn"]}): not found')
        continue
    norm = lambda s: ''.join(ch for ch in (s or '').upper() if ch.isalnum())
    if norm(line['mpn']) not in norm(r['mpn']) and norm(r['mpn']) not in norm(line['mpn']):
        problems.append(f'{code}: design MPN {line["mpn"]} but JLC lists {r["mpn"]}')
    need = len(line['refs']) * BOARDS
    if (r['stock'] or 0) < 2 * need:
        problems.append(f'{code} ({line["mpn"]}): low stock {r["stock"]}, {BOARDS} boards place {need}')
    total += (r['unit_price_usd'] or 0) * len(line['refs'])
    ext += r['library'] == 'extended'
report = dict(checked=datetime.datetime.now().isoformat(timespec='seconds'), revision=D.REV, boards=BOARDS,
              bom_lines=len(lines),
              placed_parts=sum(len(l['refs']) for l in lines.values()), extended_lines=ext,
              parts_cost_usd_qty1=round(total, 2), problems=problems, lines=out)
(HERE / 'exports').mkdir(exist_ok=True)
(HERE / 'exports' / 'jlc-stock-check.json').write_text(json.dumps(report, indent=1))
print(f"{report['bom_lines']} BOM lines, {report['placed_parts']} placed parts, {ext} extended lines, parts about ${total:.2f} per board at qty-1 prices")
for r in out:
    j = r['jlc'] or {}
    print(f"  {r['lcsc']:10s} x{r['qty']:<2d} {r['design_mpn'][:24]:24s} | {str(j.get('mpn'))[:26]:26s} | {str(j.get('package'))[:22]:22s} | stock {j.get('stock')} | {j.get('library')} | ${j.get('unit_price_usd')}")
print('PROBLEMS:' if problems else 'No problems found.')
for x in problems:
    print('  ', x)
sys.exit(1 if problems else 0)
