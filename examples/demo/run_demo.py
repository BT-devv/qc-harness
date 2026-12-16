#!/usr/bin/env python3
"""Ten-minute tour of qc-harness on a fake app. Offline: everything runs on 127.0.0.1.

    python3 examples/demo/run_demo.py [--home <folder>]    # default: a new temp folder

What it shows, in the order a real ticket goes:
  1. init a deny-by-default deployment with one DEV host
  2. open a FEATURE_TEST task for ticket DEMO-1 and read its plan
  3. the mandatory data-impact phase REFUSES a bare "done", then accepts declared facts
  4. a check against the fake app with a planted defect, value by value (expected / actual / diff)
  5. a result comment drafted with the reporting template (FAIL block included)
  6. closing: a verdict is refused without a gated run, so the demo closes INCONCLUSIVE and says why
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def cli(home, *args):
    env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}
    out = subprocess.run([sys.executable, '-m', 'qc_harness', '--home', str(home), *args], cwd=REPO, env=env,
                         capture_output=True, text=True)
    try:
        return json.loads(out.stdout)
    except ValueError:
        raise SystemExit(f'qc-harness {" ".join(args)} failed:\n{out.stdout}\n{out.stderr}')


def say(title, body=''):
    print(f'\n== {title}')
    if body:
        print(body)


def post(base, path, payload):
    req = urllib.request.Request(base + path, json.dumps(payload).encode(), {'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--home', help='deployment folder to create (must not exist)')
    args = parser.parse_args()
    home = Path(args.home).expanduser().resolve() if args.home else Path(tempfile.mkdtemp(prefix='qc-demo-'))
    if args.home and home.exists():
        raise SystemExit(f'{home} exists; pick a new folder')
    project = home / 'projects' / 'demo'
    shutil.copytree(HERE / 'project', project)

    say('1. init', f'deployment: {home}')
    report = cli(home, 'init', '--workspace-id', 'demo', '--project', 'DEMO=projects/demo', '--reviewer', 'you',
                 '--workspace-root', str(home), '--env', 'DEMO:DEV=localhost')
    print(f"   status={report['status']} environments={report['environments']} pack knowledge={report['pack_entries']}")

    say('2. task open (FEATURE_TEST, ticket DEMO-1)')
    opened = cli(home, 'task', 'open', '--project', 'DEMO', '--goal', 'feature test DEMO-1 coupon 50k',
                 '--type', 'FEATURE_TEST', '--rationale', 'ticket is QC TO DO', '--host', 'demo', '--actor', 'demo:tour')
    task = opened['task_id']
    for step in opened['plan']:
        cond = f"  (only if {', '.join(step['condition'])})" if step['condition'] else ''
        print(f"   - {step['step']:<24} skill={step['skill'] or '-'}{cond}")

    say('3. mandatory phases are closed by command')
    cli(home, 'task', 'step', task, 'load_context', '--fact', 'context_loaded=true')
    cli(home, 'task', 'step', task, 'requirement_analysis', '--fact', 'expected_verified=true')
    refused = cli(home, 'task', 'step', task, 'data_impact_analysis')
    print(f"   bare 'done' -> {refused['status']}: {refused['detail'][:110]}…")
    (project / 'reports').mkdir(exist_ok=True)
    impact = project / 'reports' / 'DEMO-1-impact-analysis.md'
    impact.write_text('# DEMO-1 impact\n\nE-01 Coupon, E-02 Order total → CP-1 checkout, CP-2 order detail.\n'
                      'INV-1 total = subtotal − discount; INV-2 discount = 50,000 when subtotal ≥ 200,000.\n',
                      encoding='utf-8')
    facts = home / 'impact-facts.json'
    facts.write_text(json.dumps({
        'evidence_checked': {'scan:reports|evidence|logs|EXEC-*|*REPORT*|*DEFECT*|*run_*': 'quét toàn dự án: 0 file khớp',
                             'knowledge/data-flow-map.md': 'E-01, E-02; CP-1, CP-2; INV-1, INV-2',
                             'DEMO-1': 'AC-1..AC-3, không có bug cũ cùng vùng'},
        'data_entities': ['E-01 Coupon', 'E-02 Order total'],
        'consumption_points': ['CP-1 checkout total', 'CP-2 order detail'],
        'impact_report': 'projects/demo/reports/DEMO-1-impact-analysis.md',
        # The map marks E-01/E-02 as carrying value, so the harness raises the depth to FULL and asks for more:
        'operation_matrix': {'apply coupon': ['E-01 read', 'E-02 write'], 'place order': ['E-02 read']},
        'invariants': ['INV-1 total = subtotal - discount', 'INV-2 discount = 50,000 when subtotal >= 200,000'],
        'open_questions': []}, ensure_ascii=False), encoding='utf-8')
    accepted = cli(home, 'task', 'step', task, 'data_impact_analysis', '--facts', str(facts))
    print(f"   with declared facts -> {accepted['status']}, next: {accepted['next_step']}")
    if accepted['status'] != 'STEPPED':
        raise SystemExit(accepted.get('detail'))
    cli(home, 'task', 'step', task, 'test_design', '--fact', 'cases_written=true')
    review = cli(home, 'task', 'step', task, 'case_review')
    print(f"   depth FULL -> independent case review is now mandatory: {review['status']} ({review['detail'][:90]}…)")
    print('   in a real task the impact-coverage-reviewer subagent runs here; the demo does not fake its run id')

    say('4. check the fake app (defect COUPON_WRONG_DISCOUNT planted)')
    # Load the fake app by file: importing the `tests` package would switch on its offline-only guard.
    import importlib.util
    spec = importlib.util.spec_from_file_location('demo_mock_app', REPO / 'tests' / 'mock_app' / 'server.py')
    mock_app = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mock_app)
    start_mock_server, stop_mock_server = mock_app.start_mock_server, mock_app.stop_mock_server
    try:
        server, _, base = start_mock_server()
    except OSError as exc:
        raise SystemExit(f'cannot open a local port ({exc}); run the demo in a normal terminal')
    try:
        post(base, '/api/mock/defect', {'defect_name': 'COUPON_WRONG_DISCOUNT', 'enabled': True})
        rows = []
        for tc, amount, want_ok, want_discount in (('TC-01 AC-1 BVA =200,000', 200000, True, 50000),
                                                   ('TC-02 AC-1 250,000', 250000, True, 50000),
                                                   ('TC-03 AC-2 BVA 199,999', 199999, False, 0)):
            status, body = post(base, '/api/coupon/apply', {'coupon_code': 'ALPHA50K', 'order_amount': amount})
            got = body.get('discount', 0) if body.get('success') else 0
            ok = (bool(body.get('success')) == want_ok) and got == want_discount
            rows.append((tc, amount, want_discount, got, ok, status))
            print(f'   {tc:<26} expected discount {want_discount:>6,} | actual {got:>6,} | diff {got - want_discount:>+7,} '
                  f'| {"PASS" if ok else "FAIL"}')
    finally:
        stop_mock_server(server)

    say('5. draft result comment (template: skill pam-qc-reporting)')
    table = '\n'.join(f'| {tc.split()[0]} | {tc[6:]} | {"BVA" if "BVA" in tc else "EP"} | {"PASS" if ok else "FAIL"} |'
                      for tc, _, _, _, ok, _ in rows)
    draft = project / 'reports' / 'DEMO-1-result-draft.md'
    draft.write_text(f'''### Kết quả test: FAIL

**Môi trường:** DEV — localhost (mock app) · **Tài khoản/vai:** khách DL_TEST_01
**Build/phiên bản:** demo · **Thời điểm:** <điền khi chạy thật>

| TC | Nội dung | Kỹ thuật | Kết quả |
|---|---|---|---|
{table}

**Bằng chứng (ảnh đính kèm):** `DEMO-1_TC-01_discount-10k.png` — màn thanh toán: giảm giá 10.000, đúng phải 50.000 (khoanh đỏ)
**Kết luận:** sai AC-1: coupon chỉ giảm 10.000 thay vì 50.000.

### Các bước tái hiện
**Tiền điều kiện:** khách DL_TEST_01, giỏ hàng 200.000
1. Màn thanh toán → nhập mã `ALPHA50K` → bấm Áp dụng
**Kết quả thực tế:** giảm 10.000, tổng 190.000
**Kết quả mong đợi:** giảm 50.000, tổng 150.000 (AC-1)
**Tần suất tái hiện:** 2/2 đơn ≥ 200.000

### Nguyên nhân
`POST /api/coupon/apply` trả `discount: 10000` ⇒ sai ở bước xử lý (nghi ngờ, chưa xác minh tới code).
''', encoding='utf-8')
    print(f'   wrote {draft.relative_to(home)}')

    say('6. close')
    refused = cli(home, 'task', 'close', task, '--outcome', 'FAILED_WITH_EVIDENCE', '--evidence', str(draft.relative_to(home)))
    why = refused.get('detail') or refused.get('missing') or refused.get('reason', '')
    print(f"   FAILED_WITH_EVIDENCE with only a draft as evidence -> {refused['status']} ({str(why)[:120]})")
    closed = cli(home, 'task', 'close', task, '--outcome', 'INCONCLUSIVE',
                 '--summary', 'demo check outside the execution gate; a real verdict needs a gated run')
    print(f"   -> {closed['status']} {closed.get('outcome', '')}: a verdict needs `python3 -m qc_harness.execution request …`")
    print(f'\nDone. Explore: {home}\nNext: install skills into your repo — '
          f'qc-harness --home {home} host install --host claude-code --target <repo> --dry-run')


if __name__ == '__main__':
    main()
