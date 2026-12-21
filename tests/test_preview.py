"""Disposable hosted profile isolated even across concurrent browser sessions."""

import os
import subprocess
import sys


def test_T30_demo_boundaries(tmp_path):
    script = """
import secrets
from services.api import migrate
migrate.migrate()
from services.api.main import app
from fastapi.testclient import TestClient
with TestClient(app,base_url="https://testserver") as c:
    def call(path,body=None,code=200):
        r=c.request("GET" if body is None else "POST","/api/v1"+path,headers={"x-resq-user":"admin","x-resq-region":"Pune","Idempotency-Key":"x"},json=body)
        assert r.status_code==code,(r.status_code,path,r.text)
        return r.json()
    a,b=secrets.token_hex(),secrets.token_hex()
    c.cookies.set("__Host-resq-drill",a)
    assert call("/deployment")["demo"]
    assert call("/workspace")["role"]=="citizen"
    call("/admin",code=403)
    call("/neighbors",code=404)
    call("/neighbors/pair/invite",{},403)
    call("/neighbors/list",{},403)
    call("/auth/register",{},403)
    call("/reports",{"description":"blocked"},403)
    assert call("/demo/report",{"description":"ignored"})["status"]=="acknowledged"
    call("/demo/report",{})
    assert len(call("/reports"))==1 and "ignored" not in str(call("/reports"))
    c.cookies.set("__Host-resq-drill",b)
    assert call("/reports")==[]
    c.cookies.set("__Host-resq-drill",a)
    assert len(call("/reports"))==1
"""
    env = dict(
        os.environ,
        RESQ_ENV="development",
        RESQ_HOSTED="1",
        RESQ_DATA=str(tmp_path),
        RESQ_ORIGIN="https://testserver",
    )
    env.pop("RESQ_DATABASE_URL", None)
    subprocess.run([sys.executable, "-c", script], env=env, check=True, timeout=120)
