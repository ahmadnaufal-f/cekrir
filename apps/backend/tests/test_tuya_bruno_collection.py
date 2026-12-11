import hashlib
import hmac
import json
import shutil
import subprocess
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

COLLECTION = Path(__file__).resolve().parents[1] / "cekrir"
TUYA = COLLECTION / "01 tuya"


def load_yaml(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("scope", ["environment", "folder", "request", "collection", "interpolate"])
@pytest.mark.parametrize(
    ("filename", "path", "method", "token"),
    [
        ("01 Get access token.yml", "/v1.0/token?grant_type=1", "GET", ""),
        ("02 Get camera details.yml", "/v2.0/cloud/thing/test-device", "GET", "token"),
        ("03 Capture image.yml", "/v1.0/cameras/test-device/actions/capture", "POST", "token"),
    ],
)
def test_tuya_bruno_signs_exact_request(filename, path, method, token, scope):
    if shutil.which("node") is None:
        pytest.skip("Node is required to exercise Bruno's JavaScript signer")
    request = load_yaml(TUYA / filename)
    script = request["runtime"]["scripts"][0]["code"]
    assert request["http"]["method"] == method
    assert request["http"]["body"]["type"] == "none"
    assert request["settings"]["followRedirects"] is False
    payload = {
        "script": script,
        "url": request["http"]["url"].replace("{{tuyaDeviceId}}", "test-device"),
        "method": method,
        "token": token,
        "scope": scope,
    }
    assert payload["url"] == f"https://openapi-sg.iotbing.com{path}"
    harness = r"""
const c = require('crypto');
const x = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const cryptoJs = {
  SHA256: value => ({toString: () => c.createHash('sha256').update(value).digest('hex')}),
  HmacSHA256: (value, key) => ({toString: () =>
    c.createHmac('sha256', key).update(value).digest('hex')})
};
const vars = {tuyaClientId:'client', tuyaClientSecret:'secret', tuyaAccessToken:x.token};
const headers = {};
const bru = {
  getEnvVar: k => x.scope === 'environment' ? vars[k] : undefined,
  getFolderVar: k => x.scope === 'folder' ? vars[k] : undefined,
  getRequestVar: k => x.scope === 'request' ? vars[k] : undefined,
  getCollectionVar: k => x.scope === 'collection' ? vars[k] : undefined,
  setVar: (k,v) => vars[k]=v,
  interpolate: value => x.scope === 'interpolate' && /^\{\{.*\}\}$/.test(value)
    ? vars[value.slice(2,-2)] : value
};
const req = {getUrl: () => x.url, getMethod: () => x.method, setHeader: (k,v) => headers[k]=v};
new Function('require', 'bru', 'req', 'Date', x.script)(
  () => cryptoJs, bru, req, {now: () => 1700000000000}
);
process.stdout.write(JSON.stringify(headers));
"""
    result = subprocess.run(
        ["node", "-e", harness],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        check=True,
    )
    headers = json.loads(result.stdout)
    body_hash = hashlib.sha256(b"").hexdigest()
    to_sign = f"{method}\n{body_hash}\n\n{path}"
    expected = (
        hmac.new(b"secret", f"client{token}1700000000000{to_sign}".encode(), hashlib.sha256)
        .hexdigest()
        .upper()
    )
    assert headers["sign"] == expected
    assert headers.get("access_token", "") == token


def test_tuya_environment_marks_credentials_as_secrets():
    variables = load_yaml(COLLECTION / "environments/VM.yml")["variables"]
    variables = {variable["name"]: variable for variable in variables}
    assert "tuyaDeviceId" in variables
    for name in ("tuyaClientId", "tuyaClientSecret", "tuyaAccessToken"):
        assert variables[name]["secret"] is True
