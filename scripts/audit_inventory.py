"""Build a source/function/route/table inventory without opening production data."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs' / 'audit-2026-12-05'
OUT.mkdir(parents=True, exist_ok=True)
paths = subprocess.check_output(['git', 'ls-files', '--cached', '--others', '--exclude-standard'], cwd=ROOT, text=True).splitlines()
files, routes, tables = [], [], []
for name in paths:
    path = ROOT / name
    if not path.is_file() or name.startswith('docs/audit-2026-12-05/'):
        continue
    content = path.read_bytes()
    item = {'path': name, 'bytes': len(content), 'sha256': hashlib.sha256(content).hexdigest()}
    if path.suffix == '.py':
        tree = ast.parse(content, filename=name)
        item['functions'] = [{'name': n.name, 'line': n.lineno} for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        prefix = ''
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'APIRouter':
                prefix = next((ast.literal_eval(k.value) for k in n.keywords if k.arg == 'prefix'), '')
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for dec in node.decorator_list:
                    if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr in ('get', 'post', 'put', 'patch', 'delete'):
                        routes.append({'method': dec.func.attr.upper(), 'path': prefix + ast.literal_eval(dec.args[0]), 'function': node.name, 'file': name, 'line': node.lineno,
                                       'dependencies': [ast.unparse(x) for x in node.args.defaults if isinstance(x, ast.Call) and ast.unparse(x.func) == 'Depends']})
            if isinstance(node, ast.ClassDef):
                for n in node.body:
                    if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '__tablename__' for t in n.targets):
                        tables.append({'table': ast.literal_eval(n.value), 'class': node.name, 'file': name, 'line': node.lineno})
    files.append(item)
result = {'base_commit': '9445b2d3ea84bbcee0f39994bbeff733bc861615', 'files': files, 'routes': routes, 'tables': tables,
          'review_scope': 'All listed files indexed; targeted manual review and executable tests do not establish exhaustive semantic review of every function.'}
(OUT / 'inventory.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(f'Indexed {len(files)} files, {len(routes)} API routes, {len(tables)} tables.')
