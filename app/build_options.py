"""ROM 빌드 옵션과 베이스 GSI·HeliBoard 배포판. 키(--play 등)는 app/scripts/build_rom.py의 인자 이름과 같다."""
import json

from .i18n import language, t
from .runner import SCRIPTS
from .ui import Option

IME_URL = "https://github.com/Helium314/HeliBoard/releases/download/v4.2/HeliBoard_4.2-release.apk"
KEYBOARD_LANGUAGES = SCRIPTS / "keyboard_languages.json"
# 베이스 GSI 배포판(misterztr-gsi). 버전은 빌드 옵션 --lineage로 고른다. 기본은 23.2(Android 16)이고 22.2(Android 15)도 고를 수 있다.
GSI_URL = "https://sourceforge.net/projects/misterztr-gsi/files/LineageOS/{folder}/{name}.7z/download"
GSI_RELEASES = {
    "23.2": {"folder": "Android%2016", "GAPPS": "LineageOS-23.2-20260524-GAPPS-EXT4-GSI",
             "VANILLA": "LineageOS-23.2-20260524-VANILLA-EXT4-GSI"},
    "22.2": {"folder": "Android%2015", "GAPPS": "LineageOS-22.2-20260105-GAPPS-EXT4-GSI",
             "VANILLA": "LineageOS-22.2-20260105-VANILLA-EXT4-GSI"},
}
LINEAGE_DEFAULT = "23.2"
# --lineage가 생기기 전의 빌드 manifest와 체크포인트에는 버전이 없다. 그때는 22.2만 있었다.
LINEAGE_LEGACY = "22.2"
DEFAULT_KEYBOARD = ["ko", "en"]
FALLBACK_LANGUAGES = [{"code": "ko", "name": {"ko": "한국어", "en": "Korean"}},
                      {"code": "en", "name": {"ko": "영어", "en": "English"}}]


def keyboard_languages():
    """HeliBoard 4.2가 지원하는 언어. app/scripts/keyboard_languages.json이 없으면 한국어·영어만."""
    try:
        rows = json.loads(KEYBOARD_LANGUAGES.read_text(encoding="utf-8"))
        rows = [r for r in rows if r.get("code")]
    except (OSError, ValueError):
        rows = []
    return rows or FALLBACK_LANGUAGES


def default_keyboard(codes):
    """기본 키보드 언어(한국어, 영어)를 목록의 코드로. 'en'이 없으면 'en-US'처럼 같은 언어의 첫 코드를 쓴다."""
    picked = []
    for want in DEFAULT_KEYBOARD:
        found = want if want in codes else next((c for c in codes if c.split("-")[0] == want), None)
        if found and found not in picked:
            picked.append(found)
    return picked


# 화면 꺼짐 시간 선택지 (build_rom --screen-timeout의 값, 화면 순서).
# 값 → 문구 키(options.screen.<키>). 키 조각은 영문자로 시작해야 해서 따로 둔다.
SCREEN_TIMEOUTS = {"default": "default", "1m": "min_1", "10m": "min_10", "15m": "min_15", "30m": "min_30",
                   "1h": "hour_1", "6h": "hour_6", "never": "never"}


def release_lineage(manifest):
    """빌드 manifest의 LineageOS 버전. --lineage가 생기기 전 빌드는 모두 22.2다."""
    return str((manifest.get("options") or {}).get("lineage") or LINEAGE_LEGACY)


def BUILD_OPTIONS(saved=None):
    """ROM 빌드 옵션. key는 app/scripts/build_rom.py의 인자 이름(--play 등)과 같다.
    saved(지난번에 고른 값)가 있으면 그것을 기본값으로 쓴다."""
    saved = saved or {}
    lang = language()
    rows = keyboard_languages()
    codes = [r["code"] for r in rows]
    keyboard = [(r["code"], r.get("name", {}).get(lang) or r.get("name", {}).get("en") or r["code"]) for r in rows]
    keyboard_default = [c for c in saved.get("keyboard-languages", []) if c in codes] or default_keyboard(codes)

    def pick(key, values, default):
        return saved.get(key) if saved.get(key) in values else default

    return [
        Option("lineage", t("options.lineage.label"), [(v, t(f"options.lineage.v{v.replace('.', '_')}")) for v in GSI_RELEASES],
               pick("lineage", GSI_RELEASES, LINEAGE_DEFAULT), ""),
        Option("play", t("options.play.label"), [("include", t("options.play.include")),
                                                 ("exclude", t("options.play.exclude"))],
               pick("play", ("include", "exclude"), "include"), ""),
        Option("keyboard-languages", t("options.keyboard.label"), keyboard, keyboard_default, "", True),
        Option("screen-timeout", t("options.screen.label"), [(v, t(f"options.screen.{k}")) for v, k in SCREEN_TIMEOUTS.items()],
               pick("screen-timeout", SCREEN_TIMEOUTS, "never"), ""),
        Option("adb", t("options.adb.label"), [("first-boot", t("options.adb.first_boot")),
                                               ("always", t("options.adb.always")), ("off", t("options.adb.off"))],
               pick("adb", ("first-boot", "always", "off"), "off"), ""),
        Option("hw-test", t("options.hw_test.label"), [("exclude", t("options.hw_test.exclude")),
                                                       ("include", t("options.hw_test.include"))],
               pick("hw-test", ("include", "exclude"), "exclude"), ""),
        Option("system-language", t("options.system_language.label"), [("ko-KR", t("options.system_language.ko")),
                                                                       ("en-US", t("options.system_language.en"))],
               pick("system-language", ("ko-KR", "en-US"), "ko-KR"), ""),
        Option("setup", t("options.setup.label"), [("normal", t("options.setup.normal")),
                                                   ("skip", t("options.setup.skip"))],
               pick("setup", ("normal", "skip"), "normal"), "", check=True),
    ]
