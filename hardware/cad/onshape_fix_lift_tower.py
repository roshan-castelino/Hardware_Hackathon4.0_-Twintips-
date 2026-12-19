"""Add the lift tower fix to the EXISTING Lift tower Part Studio in Onshape (appends features, deletes nothing).
usage: python onshape_fix_lift_tower.py <key file> "<Lift tower Part Studio URL>"          (add --dry to only print the requests)
The key file has two lines: ACCESS_KEY=... and SECRET_KEY=... (Onshape > My account > Developer > API keys).
Features added, at the end of the feature list:
  1. 'Side wall'          : extrude ADD, x 9.2..14.2, y -11.7..10.7, z 0..32 mm. Joins the guide to the servo frame as one flush block.
  2. 'Side wall corner'   : fillet r3 on its new outer vertical edge (x 14.2, y -11.7), same as the other guide corners.
  3. 'Base screw hole through' : extrude REMOVE, 2.7 mm hole at (10.1, 34), z 0..32 (it used to stop 4 mm in).
  4. 'Far post base hole 8 mm' : extrude REMOVE, 2.7 mm hole at (10.1, 62), z 0..8. Not through: deeper runs into the far servo screw holes.
If a feature fails, it is reported; delete it in Onshape and tell Claude."""
import sys, json, base64, re, time, urllib.request, urllib.error
DRY = '--dry' in sys.argv; args = [a for a in sys.argv[1:] if a != '--dry']
m = re.search(r'documents/(\w+)/w/(\w+)/e/(\w+)', args[-1]); assert m, 'give the URL of the Lift tower Part Studio tab'
did, wid, eid = m.groups(); B = 'https://cad.onshape.com/api/v10'
if not DRY:
    k = dict(l.strip().split('=', 1) for l in open(args[0], encoding='utf-8-sig') if '=' in l)
    AUTH = 'Basic ' + base64.b64encode((k['ACCESS_KEY'].strip() + ':' + k['SECRET_KEY'].strip()).encode()).decode()
def api(method, path, body=None):
    if DRY: print(method, path, json.dumps(body)[:300] if body else ''); return {}
    for t in range(5):
        rq = urllib.request.Request(B + path, method=method, data=None if body is None else json.dumps(body).encode(), headers={'Authorization': AUTH, 'Accept': 'application/json;charset=UTF-8;qs=0.09', 'Content-Type': 'application/json;charset=UTF-8;qs=0.09'})
        try:
            with urllib.request.urlopen(rq, timeout=180) as r: d = r.read(); return json.loads(d) if d else {}
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503, 504) and t < 4: time.sleep(3 * (t + 1)); continue
            raise SystemExit(f'{method} {path} -> {e.code}: {e.read().decode("utf8", "replace")[:600]}')
PS = f'/partstudios/d/{did}/w/{wid}/e/{eid}'
# safety: the part must be the lift tower in the frame model.py uses (x -20..20, y -11.7..66, z 0..32 mm)
if not DRY:
    bb = api('GET', PS + '/boundingboxes'); got = [round(bb[k] * 1e3, 1) for k in ('lowX', 'lowY', 'lowZ', 'highX', 'highY', 'highZ')]
    if any(abs(a - b) > .6 for a, b in zip(got, [-20, -11.7, 0, 20, 66, 32])): raise SystemExit(f'This Part Studio is not the lift tower in the expected position (box {got} mm). Nothing changed.')
def qty(i, mm): return {'btType': 'BTMParameterQuantity-147', 'parameterId': i, 'expression': f'{mm:g} mm'}
def enum(i, n, v): return {'btType': 'BTMParameterEnum-145', 'parameterId': i, 'enumName': n, 'value': v}
def flag(i, v): return {'btType': 'BTMParameterBoolean-144', 'parameterId': i, 'value': v}
def qs(i, q): return {'btType': 'BTMParameterQueryList-148', 'parameterId': i, 'queries': [{'btType': 'BTMIndividualQuery-138', 'queryString': 'query=' + q + ';'}]}
def line(e, a, b):
    d = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** .5
    return {'btType': 'BTMSketchCurveSegment-155', 'entityId': e, 'startPointId': e + '.start', 'endPointId': e + '.end', 'startParam': 0, 'endParam': d / 1e3,
            'geometry': {'btType': 'BTCurveGeometryLine-117', 'pntX': a[0] / 1e3, 'pntY': a[1] / 1e3, 'dirX': (b[0] - a[0]) / d, 'dirY': (b[1] - a[1]) / d}}
def circle(e, x, y, r):
    return {'btType': 'BTMSketchCurve-4', 'entityId': e, 'centerId': e + '.center', 'geometry': {'btType': 'BTCurveGeometryCircle-115', 'radius': r / 1e3, 'xCenter': x / 1e3, 'yCenter': y / 1e3, 'xDir': 1, 'yDir': 0, 'clockwise': False}}
def sketch(name, ents):
    return {'btType': 'BTMSketch-151', 'featureType': 'newSketch', 'name': name, 'parameters': [qs('sketchPlane', 'qCreatedBy(makeId("Top"), EntityType.FACE)'), flag('disableImprinting', True)], 'entities': ents, 'constraints': []}
def extrude(name, sk, op, depth, inner):
    return {'btType': 'BTMFeature-134', 'featureType': 'extrude', 'name': name, 'parameters': [enum('bodyType', 'ExtendedToolBodyType', 'SOLID'), enum('operationType', 'NewBodyOperationType', op),
        {'btType': 'BTMParameterQueryList-148', 'parameterId': 'entities', 'queries': [{'btType': 'BTMIndividualSketchRegionQuery-140', 'featureId': sk, 'filterInnerLoops': inner}]},
        enum('endBound', 'BoundingType', 'BLIND'), qty('depth', depth), flag('oppositeDirection', False), flag('defaultScope', True)]}
bad = []
def add(f):
    r = api('POST', PS + '/features', {'btType': 'BTFeatureDefinitionCall-1406', 'feature': f})
    if DRY: return 'F_' + f['name'].replace(' ', '_')
    s = r.get('featureState', {}).get('featureStatus'); print(f"  {f['name']}: {s}")
    if s != 'OK': bad.append(f['name'])
    return r['feature']['featureId']
X0, Y0, X1, Y1 = 9.2, -11.7, 14.2, 10.7
P = [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]
s1 = add(sketch('Side wall sketch', [line(f'l{i}', P[i], P[(i + 1) % 4]) for i in range(4)]))
add(extrude('Side wall', s1, 'ADD', 32, False))
add({'btType': 'BTMFeature-134', 'featureType': 'fillet', 'name': 'Side wall corner', 'parameters': [
    qs('entities', 'qContainsPoint(qEverything(EntityType.EDGE), vector(14.2, -11.7, 16) * millimeter)'), qty('radius', 3), flag('tangentPropagation', True)]})
s2 = add(sketch('Base screw hole through sketch', [circle('c0', 10.1, 34, 1.35)]))
add(extrude('Base screw hole through', s2, 'REMOVE', 32, False))
s3 = add(sketch('Far post base hole sketch', [circle('c0', 10.1, 62, 1.35)]))
add(extrude('Far post base hole 8 mm', s3, 'REMOVE', 8, False))
# the gear slot fins are already gone: removed by hand in Onshape (slot now x -5.4..6)
print('done' if not bad else f'problems: {bad}', f'\nhttps://cad.onshape.com/documents/{did}/w/{wid}/e/{eid}')
