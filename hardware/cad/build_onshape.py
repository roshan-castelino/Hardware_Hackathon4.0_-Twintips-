"""Build the PS10 simple tester in Onshape: one Part Studio per part, plus the full assembly with mates.
usage: build_onshape.py --dry            write the requests to dry.json, send nothing
       build_onshape.py <key file>       create ONE new document in the key owner's account. State is kept in state.json so a rerun continues.
The key file has two lines: ACCESS_KEY=... and SECRET_KEY=...   Keys are never printed or saved elsewhere."""
import sys, json, base64, math, time, os, urllib.request, urllib.error
import numpy as np
from model import P; from joints import J, Q, local
HERE = os.path.dirname(os.path.abspath(__file__)); DRY = '--dry' in sys.argv; LOG = []; STATE = os.path.join(HERE, 'state.json'); NAME = 'PS10 PCB tester - simple v3 (low plastic)'
B = 'https://cad.onshape.com/api/v10'
if not DRY:
    k = dict(l.strip().split('=', 1) for l in open(sys.argv[1], encoding='utf-8-sig') if '=' in l); assert k.get('ACCESS_KEY', '').strip() and k.get('SECRET_KEY', '').strip(), 'The key file is empty'
    AUTH = 'Basic ' + base64.b64encode((k['ACCESS_KEY'].strip() + ':' + k['SECRET_KEY'].strip()).encode()).decode()
calls = 0
def api(method, path, body=None, ok404=False):
    global calls; calls += 1
    if DRY: LOG.append((method, path, body)); return {}
    for t in range(6):
        rq = urllib.request.Request(B + path, method=method, data=None if body is None else json.dumps(body).encode(), headers={'Authorization': AUTH, 'Accept': 'application/json;charset=UTF-8;qs=0.09', 'Content-Type': 'application/json;charset=UTF-8;qs=0.09'})
        try:
            with urllib.request.urlopen(rq, timeout=180) as r: d = r.read(); return json.loads(d) if d else {}
        except urllib.error.HTTPError as e:
            msg = e.read().decode('utf8', 'replace')[:600]
            if e.code in (429, 502, 503, 504) and t < 5: time.sleep(int(e.headers.get('Retry-After') or 3 * (t + 1))); continue
            raise SystemExit(f'{method} {path} -> {e.code}: {msg}')
# ---------- feature builders (metres for sketch geometry, text expressions for sizes)
def qty(i, mm): return {'btType': 'BTMParameterQuantity-147', 'parameterId': i, 'expression': f'{mm:.6g} mm'}
def ang(i, d): return {'btType': 'BTMParameterQuantity-147', 'parameterId': i, 'expression': f'{d:.6g} deg'}
def enum(i, n, v): return {'btType': 'BTMParameterEnum-145', 'parameterId': i, 'enumName': n, 'value': v}
def flag(i, v): return {'btType': 'BTMParameterBoolean-144', 'parameterId': i, 'value': v}
def qs(i, q): return {'btType': 'BTMParameterQueryList-148', 'parameterId': i, 'queries': [{'btType': 'BTMIndividualQuery-138', 'queryString': 'query=' + q + ';'}]}
def feat(t, n, ps): return {'btType': 'BTMFeature-134', 'featureType': t, 'name': n, 'parameters': ps}
def created(i, e): return f'qCreatedBy(makeId("{i}"), EntityType.{e})'
def sketch(name, plane, loops):
    E = []; n = 0
    for L in loops:
        if L[0] == 'c':
            e = f'c{n}'; n += 1
            E.append({'btType': 'BTMSketchCurve-4', 'entityId': e, 'centerId': e + '.center', 'geometry': {'btType': 'BTCurveGeometryCircle-115', 'radius': L[3] / 1e3, 'xCenter': L[1] / 1e3, 'yCenter': L[2] / 1e3, 'xDir': 1, 'yDir': 0, 'clockwise': False}}); continue
        pts = [p for p, q in zip(L, L[1:] + L[:1]) if math.dist(p, q) > 1e-4]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            d = math.dist(a, b); e = f'l{n}'; n += 1
            E.append({'btType': 'BTMSketchCurveSegment-155', 'entityId': e, 'startPointId': e + '.start', 'endPointId': e + '.end', 'startParam': 0, 'endParam': d / 1e3,
                      'geometry': {'btType': 'BTCurveGeometryLine-117', 'pntX': a[0] / 1e3, 'pntY': a[1] / 1e3, 'dirX': (b[0] - a[0]) / d, 'dirY': (b[1] - a[1]) / d}})
    return {'btType': 'BTMSketch-151', 'featureType': 'newSketch', 'name': name, 'parameters': [qs('sketchPlane', created(plane, 'FACE')), flag('disableImprinting', True)], 'entities': E, 'constraints': []}
def add(eid, f, where):
    r = api('POST', f'/{where}/d/{st["did"]}/w/{st["wid"]}/e/{eid}/features', {'btType': 'BTFeatureDefinitionCall-1406', 'feature': f})
    if DRY: return f'F{calls}'
    s = r.get('featureState', {}).get('featureStatus'); i = r['feature']['featureId']
    if s != 'OK': print('   !!', f['name'], s, json.dumps(r.get('featureState'))[:300]); st['bad'].append([eid, f['name'], s])
    return i
def rot_about(R):
    """axis name and angle for a rotation that is about one of X, Y, Z"""
    a = math.degrees(math.acos(max(-1, min(1, (np.trace(R) - 1) / 2))))
    if a < .01: return None
    if a > 179.9: v = np.sqrt(np.maximum((np.diag(R) + 1) / 2, 0)); k = int(np.argmax(v)); assert v[k] > .999, R; return 'XYZ'[k], 180
    v = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]) / (2 * math.sin(math.radians(a))); k = int(np.argmax(abs(v))); assert abs(v[k]) > .999, (v, a); return 'XYZ'[k], a * np.sign(v[k])
def mc(name, M):
    r = rot_about(M[:3, :3]); p = [enum('originType', 'OriginCreationType', 'ON_ENTITY'), enum('entityInferenceType', 'EntityInferenceType', 'POINT'), qs('originQuery', created('Origin', 'VERTEX')), qs('ownerPart', 'qAllModifiableSolidBodies()'), flag('requireOwnerPart', True), flag('transform', True)]
    p += [qty('translationX', M[0, 3]), qty('translationY', M[1, 3]), qty('translationZ', M[2, 3])]
    if r: p += [enum('rotationType', 'RotationType', 'ABOUT_' + r[0]), ang('rotation', r[1])]
    return {'btType': 'BTMFeature-134', 'featureType': 'mateConnector', 'name': name, 'parameters': p}
st = json.load(open(STATE)) if os.path.exists(STATE) and not DRY else {}
st.setdefault('bad', []); st.setdefault('parts', {})
def save():
    if not DRY: json.dump(st, open(STATE, 'w'), indent=1)
if DRY: st.update(did='D', wid='W')
elif 'did' not in st:
    d = api('POST', '/documents', {'name': NAME, 'isPublic': '--public' in sys.argv, 'description': 'Two-probe bare PCB tester: one Part Studio per part, plus the assembly'}); st.update(did=d['id'], wid=d['defaultWorkspace']['id']); save()
    print('document created')
# mate connector frames needed by each part
MC = {}
for n, t, a, b, f, lim in J:
    for i in (a, b):
        M = np.round(local(i, f), 4) + 0.; MC.setdefault(Q[i][0], {}).setdefault(M.tobytes(), M)
for part, v in P.items():
    p = st['parts'].setdefault(part, {'done': 0, 'planes': {}, 'mc': {}})
    if 'eid' not in p: r = api('POST', f'/partstudios/d/{st["did"]}/w/{st["wid"]}', {'name': part}); p['eid'] = r.get('id', 'E' + part); save()
    for k, (kind, pl, o, h, a, b, name) in enumerate(v['ops']):
        if k < p['done']: continue
        base = 'Top' if pl == 'Z' else 'Right'; key = f'{base}{a:g}'
        if a and key not in p['planes']:
            p['planes'][key] = add(p['eid'], feat('cPlane', f'Plane {a:g} mm', [qs('entities', created(base, 'FACE')), enum('cplaneType', 'CPlaneType', 'OFFSET'), qty('offset', abs(a)), flag('oppositeDirection', a < 0)]), 'partstudios'); save()
        s = add(p['eid'], sketch(name + ' sketch', p['planes'][key] if a else base, o + h), 'partstudios')
        op = 'NEW' if k == 0 else 'ADD' if kind == 'add' else 'REMOVE'
        add(p['eid'], feat('extrude', name, [enum('bodyType', 'ExtendedToolBodyType', 'SOLID'), enum('operationType', 'NewBodyOperationType', op),
            {'btType': 'BTMParameterQueryList-148', 'parameterId': 'entities', 'queries': [{'btType': 'BTMIndividualSketchRegionQuery-140', 'featureId': s, 'filterInnerLoops': bool(h)}]},
            enum('endBound', 'BoundingType', 'BLIND'), qty('depth', b - a), flag('oppositeDirection', False), flag('defaultScope', True)]), 'partstudios'); p['done'] = k + 1; save()
    for k, M in enumerate(MC.get(part, {}).values()):
        key = np.round(M, 3).ravel().tolist(); key = json.dumps([x + 0. for x in key])
        if key not in p['mc']: p['mc'][key] = add(p['eid'], mc(f'Joint {k+1}', M), 'partstudios'); save()
    print(part, 'built')
if 'asm' not in st:
    r = api('POST', f'/assemblies/d/{st["did"]}/w/{st["wid"]}', {'name': 'FULL ASSEMBLY'}); st['asm'] = r.get('id', 'ASM'); save()
if 'inst' not in st:
    tg = []
    for i, (part, M) in Q.items():
        W = M.copy(); W[:3, 3] /= 1e3; tg.append({'instances': [{'documentId': st['did'], 'elementId': st['parts'][part]['eid'], 'isWholePartStudio': True, 'includePartTypes': ['PARTS'], 'isFixed': i == 'Base plate'}], 'transform': [float(x) for x in W.ravel()]})
    api('POST', f'/assemblies/d/{st["did"]}/w/{st["wid"]}/e/{st["asm"]}/transformedinstances', {'transformGroups': tg}); st['inst'] = {}; save()
if len(st['inst']) < len(Q):
    if DRY: st['inst'] = {i: 'I' + i for i in Q}
    else:
        d = api('GET', f'/assemblies/d/{st["did"]}/w/{st["wid"]}/e/{st["asm"]}?includeMateFeatures=true'); el = {x['id']: x['elementId'] for x in d['rootAssembly']['instances']}; free = {tuple(o['path']): np.array(o['transform']).reshape(4, 4) for o in d['rootAssembly']['occurrences']}
        for i, (part, M) in Q.items():          # match by part studio and position
            c = [(np.abs(W[:3, 3] * 1e3 - M[:3, 3]).sum() + np.abs(W[:3, :3] - M[:3, :3]).sum(), p) for p, W in free.items() if len(p) == 1 and el[p[0]] == st['parts'][part]['eid']]; e, p = min(c); assert e < .1, (i, e); st['inst'][i] = p[0]; del free[p]
    save()
st.setdefault('mates', {})
for n, t, a, b, f, lim in J:
    if n in st['mates']: continue
    q = []
    for i in (a, b):
        M = np.round(local(i, f), 4) + 0.; key = json.dumps([x + 0. for x in np.round(M, 3).ravel().tolist()])
        q.append({'btType': 'BTMPartStudioMateConnectorQuery-1324', 'path': [st['inst'][i]], 'featureId': st['parts'][Q[i][0]]['mc'][key]})
    ps = [enum('mateType', 'Mate type', t), {'btType': 'BTMParameterQueryWithOccurrenceList-67', 'parameterId': 'mateConnectorsQuery', 'queries': q}, flag('primaryAxisAlignment', False)]
    st['mates'][n] = add(st['asm'], {'btType': 'BTMMate-64', 'featureType': 'mate', 'name': n, 'parameters': ps}, 'assemblies'); save()
save(); print('calls', calls, '| problems', st['bad'])
if DRY: json.dump(LOG, open(os.path.join(HERE, 'dry.json'), 'w'))
else: print('https://cad.onshape.com/documents/%s/w/%s/e/%s' % (st['did'], st['wid'], st['asm']))
