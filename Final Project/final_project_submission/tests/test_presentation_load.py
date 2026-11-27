"""Offline tests for new presentation SLI, 10-user runner and UV source wait."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import threading

import pytest
from load_sli_test import percentile_nearest_rank, summarize, run
from probe_api_latency import probes
from weather_advisor.services import WeatherService


def test_percentiles_nearest_rank():
    assert percentile_nearest_rank([10,15,20,100,200],95)==200
    assert percentile_nearest_rank([10,15,20,100,200],50)==20
    with pytest.raises(ValueError):percentile_nearest_rank([],95)


def test_slo_fails_with_one_report_error():
    rows=[{'ok':True,'latency_ms':30.0},{'ok':False,'latency_ms':300.0}]
    summary=summarize(rows,120,10)
    assert summary['p95_ms']==30
    assert summary['success_rate_percent']==50
    assert summary['slo_met'] is False


def test_slo_fails_on_p95_over_120ms():
    summary=summarize([{'ok':True,'latency_ms':i} for i in [50]*18+[200]*2],120,10)
    assert summary['p95_ms']==200
    assert not summary['slo_met']


def test_uv_timeout_is_explicit_and_applies_to_hourly_uv(monkeypatch):
    monkeypatch.setenv('UV_API_TIMEOUT_SECONDS','7')
    seen={}
    def fake_fetch(url,user_agent,timeout=None):
        seen.update(url=url, timeout=timeout)
        return {'hourly':{'time':[]}}
    class FakeStore:
        usage='unused'
        def get(self,*args):return None
    weather=WeatherService(FakeStore(),fetch=fake_fetch)
    weather._open_meteo(41.84,-87.62)
    assert seen['timeout']==7
    assert 'uv_index' in seen['url']
    assert probes()['Open-Meteo UV'][1]==7


class FakeAdvisor(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        self.send_response(200)
        self.send_header('Set-Cookie','visitor=abcdef123456789000000000; HttpOnly; Path=/')
        self.end_headers()
        self.wfile.write(b'<h1>Weather Advisor</h1>')
    def do_POST(self):
        n=int(self.headers.get('Content-Length','0'))
        data=self.rfile.read(n)
        assert b'email=load-test%40example.com' in data
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'<h1>Weather report</h1>')


def test_ten_concurrent_cached_reports(tmp_path):
    server=ThreadingHTTPServer(('127.0.0.1',0),FakeAdvisor)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        output=run(f'http://127.0.0.1:{server.server_port}', '60616','2026-11-26',
                   users=10,requests_per_user=2,timeout=5,slo_ms=1000,evidence_dir=tmp_path)
    finally:
        server.shutdown();server.server_close();thread.join(timeout=2)
    assert output['sample_count']==20
    assert output['users']==10
    assert output['successful_reports']==20
    assert output['p95_ms'] is not None
    assert (tmp_path/'load_test_results.csv').exists()
    assert json.loads((tmp_path/'load_test_summary.json').read_text())['successful_reports']==20
