"""Minimal KiCad s-expression reader/writer."""
import re
_T = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+')
class Q(str):
    """A quoted string token."""
def parse(text):
    stack = [[]]
    for t in _T.findall(text):
        if t == '(':
            stack.append([])
        elif t == ')':
            x = stack.pop(); stack[-1].append(x)
        elif t[0] == '"':
            stack[-1].append(Q(t[1:-1].replace('\\"', '"').replace('\\\\', '\\')))
        else:
            stack[-1].append(t)
    return stack[0][0]
def dump(x, ind=0):
    if isinstance(x, list):
        return '\n' + '\t' * ind + '(' + ' '.join(dump(i, ind + 1) for i in x).replace(' \n', '\n') + ')'
    if isinstance(x, Q):
        return '"' + x.replace('\\', '\\\\').replace('"', '\\"') + '"'
    return str(x)
def kids(x, name):
    return [i for i in x if isinstance(i, list) and i and i[0] == name]
def kid(x, name):
    k = kids(x, name)
    return k[0] if k else None
