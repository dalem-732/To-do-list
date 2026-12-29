import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CAPACITOR = ROOT / "capacitor"
ANDROID = CAPACITOR / "android"


def test_release_build_uses_r8_and_debug_signing() -> None:
    gradle = (ANDROID / "app/build.gradle").read_text()
    assert "minifyEnabled true" in gradle
    assert "shrinkResources true" in gradle
    assert "signingConfig signingConfigs.debugKey" in gradle
    assert "debug.keystore" in gradle
    rules = (ANDROID / "app/proguard-rules.pro").read_text()
    assert "-keep class com.getcapacitor.** { *; }" in rules
    assert "-keep class xyz.dalemdev.todolist.** { *; }" in rules
    assert "@android.webkit.JavascriptInterface <methods>;" in rules


def test_android_wrapper_files_are_present() -> None:
    manifest = (ANDROID / "app/src/main/AndroidManifest.xml").read_text()
    assert 'android:name=".MainActivity"' in manifest
    assert 'android:allowBackup="false"' in manifest
    assert (ANDROID / "app/src/main/res/layout/offline_screen.xml").is_file()
    config = json.loads((CAPACITOR / "capacitor.config.json").read_text())
    assert config["server"]["url"] == "https://todo-api.dalemdev.xyz"
    assert config["server"]["cleartext"] is False
    assert (CAPACITOR / "www/index.html").is_file()


def test_npm_overrides_pin_fixed_build_tools() -> None:
    package = json.loads((CAPACITOR / "package.json").read_text())
    assert package["overrides"]["tar"].startswith("^8.")
    assert package["overrides"]["glob"].startswith("^14.")
    lock = json.loads((CAPACITOR / "package-lock.json").read_text())
    packages = lock["packages"]
    assert packages["node_modules/tar"]["version"].startswith("8.")
    assert packages["node_modules/glob"]["version"].startswith("14.")
    assert packages["node_modules/@capacitor/cli"]["version"].startswith("6.")


def test_cookie_helpers_share_options() -> None:
    source = (ROOT / "app/auth.py").read_text()
    assert source.count("**_cookie_options()") == 3


def test_frontend_distinguishes_error_kinds() -> None:
    script = (ROOT / "app/static/app.js").read_text()
    assert "status === 429" in script
    assert "status >= 500" in script
    assert "NETWORK_ERROR" in script
    assert (ROOT / "tests/frontend/frontend.test.cjs").is_file()
