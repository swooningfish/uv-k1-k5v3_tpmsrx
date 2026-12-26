#!/usr/bin/env python3
"""Cross-flavour checks for RF parking and main-list layout (no radio)."""
from __future__ import annotations

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0


def check(cond: bool, msg: str) -> None:
    """Record one host check.

    @param cond True when the check passed.
    @param msg Text printed for this check.
    """
    global fails
    if cond:
        print(f"  ok  {msg}")
    else:
        print(f"FAIL  {msg}")
        fails += 1


def read(path: str) -> str:
    """Read a repository file as UTF-8 text.

    @param path Path relative to the repository root.
    @return File contents.
    """
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def flavour_ui(flavour: str) -> dict[str, str]:
    """Mirror the gen_assets.py strings for one flavour.

    @param flavour Flavour key: eu, na, eu2, na2, or eu3.
    @return Region, car lines, hint, band, mode, and the listening line.
    """
    os.environ["FLAVOUR"] = flavour
    # Re-exec the same mapping without importing the SDK Assets class.
    regions = {"eu": "UK/EU", "na": "US/CA", "eu2": "UK/EU", "na2": "US/CA", "eu3": "UK/EU"}
    cars = {
        "eu": ("FSK: FORD|TOYOTA", ""),
        "na": ("FSK: FORD|TOYOTA", ""),
        "eu2": ("OOK: VAUXHALL|OPEL|SAAB", "OOK: BMW|MINI|SCHRADER"),
        "na2": ("OOK: CHEVROLET|GM|SCHRADER", "OOK: SUBARU|NISSAN"),
        "eu3": ("FSK: RENAULT|FORD", ""),
    }
    hints = {
        "eu": "1 SPK 2 BAND * IF 0 LIGHT",
        "na": "1 SPK 2 BAND * IF 0 LIGHT",
        "eu2": "1 SPK  0 LIGHT",
        "na2": "1 SPK  0 LIGHT",
        "eu3": "1 SPK * IF 0 LIGHT",
    }
    band = "433.92" if flavour in ("eu", "eu2", "eu3") else "315.00"
    mode = "OOK" if flavour in ("eu2", "na2") else "FSK"
    return {
        "region": regions[flavour],
        "cars1": cars[flavour][0],
        "cars2": cars[flavour][1],
        "hint": hints[flavour],
        "band": band,
        "mode": mode,
        "listen": f"LISTENING {band} {regions[flavour]}",
    }


def test_rf_source() -> None:
    """Check the RF parking sequence in tpmsrx_app.c."""
    print("RF path (tpmsrx_app.c)")
    src = read("tpmsrx_app.c")
    check(
        re.search(r"#define\s+FREQ_315\s+31500000u", src) is not None,
        "FREQ_315 is 31500000 (×10 Hz)",
    )
    check(
        re.search(r"#define\s+FREQ_433\s+43392000u", src) is not None,
        "FREQ_433 is 43392000 (×10 Hz)",
    )
    check("F_FIRST" not in src and "N_PTS" not in src, "no TEMP433 thermometer sweep constants")
    # Mute must be cleared after PLL pulse: tones_off_rx then AF owner.
    m = re.search(
        r"static void applyRf\(void\)\s*\{(?P<body>.*?)^\}",
        src,
        re.S | re.M,
    )
    check(m is not None, "applyRf present")
    if m:
        body = m.group("body")
        i_tones = body.find("tones_off_rx")
        i_af = min(
            (i for i in (body.find("REG_47"), body.find("set_af")) if i >= 0),
            default=-1,
        )
        check(i_tones >= 0 and i_af > i_tones, "tones_off_rx before REG_47 / set_af")
        check("set_agc(false)" in body, "fixed AGC while listening")
        check("REG_2B" in body and "REG_73" in body and "REG_43" in body, "shared IF regs")
        check(
            "REG_47_BYPASS" in body and "APP_AF_AM" in body,
            "FSK bypass and OOK AM both programmed",
        )
    check(
        "bk_write(REG_2B, r2b)" in src and "set_agc(true)" in src,
        "restore REG_2B and AGC on exit",
    )
    check("bk_write(REG_73, r73)" in src, "restore REG_73 (AFC) on exit")
    check("bk_write(REG_73, r73)" in read("tpmsdbg_app.c"), "DBG restores REG_73 on exit")
    check("RSSI_CHIP" in src and "rssiDue" in src, "OOK RSSI read while the burst is on air")
    check("key == APP_KEY_EXIT && g.blTime == BL_ALWAYS" in src,
          "EXIT on a dark screen wakes it instead of quitting")
    check("idDigits(" in src and "ROW_CHARS" in src and "char str[48]" in src,
          "sensor rows fit 32 cells and the row buffer")
    check("audio_path(g.spk" in src and "APP_KEY_1" in src, "speaker toggle on the list apps")
    check("tpms_parse_" not in src or "dectpms" in src, "list app still decodes")


def test_layout_source() -> None:
    """Check the listening-screen layout in tpmsrx_app.c."""
    print("Main-list layout (tpmsrx_app.c)")
    src = read("tpmsrx_app.c")
    check("drawListHints" in src, "drawListHints helper")
    check("T_HINT, HINT_X, 49," in src, "key hints use body line 6 (y=49)")
    check(", 57, " not in src, "key hints stay inside the 56 px body")
    check("T_HINT" in src and "T_HINT1" not in src and "T_HINT2" not in src,
          "uses single T_HINT strip")
    check('put(str, ui + T_WAIT)' in src and "putBand(o, ui)" in src and "T_REGION" in src,
          "LISTENING line merges band and region")
    check("g.nRows <= 3u" in src, "free-row hints when 0–3 sensors")
    check("tinyCenter(str, 8, o)" in src and "ui + T_CARS;" in src and "y = 16;" in src,
          "listening and cars shifted up")
    check("tinyCenter(str, 24, o)" in src and "dec->ty_best" in src and "T_TYEND" in src,
          "FSK test line on the blank second car row")
    check("IF_PRESET[g.cfg.ifp]" in src and "foffSteps() * FOFF_STEP" in src,
          "FSK IF preset and tuning offset reach applyRf")
    check("LIGHT_ICON" in src and "if (g.cfg.disp != DISP_ON) return;" in src,
          "status bulb only while the force backlight option is on")


def test_assets_and_flavours() -> None:
    """Check flavour strings and that locked apps omit dead keys."""
    print("Flavour assets (gen_assets.py)")
    assets = read("gen_assets.py")
    check('"T_HINT"' in assets and "T_HINT1" not in assets and "T_HINT2" not in assets,
          "hint strings defined")
    for fl in ("eu", "na", "eu2", "na2", "eu3"):
        ui = flavour_ui(fl)
        check(ui["hint"] in assets, f"{fl} hint text in gen_assets")
        check(ui["region"] in assets, f"{fl} region in gen_assets")
        # FSK apps leave the second car line blank for the Toyota test line.
        if ui["mode"] == "FSK":
            cars2_ok = f'rows("{ui["cars1"]}", "")' in assets
        else:
            cars2_ok = f'rows("{ui["cars1"]}", "{ui["cars2"]}")' in assets
        check(cars2_ok, f"{fl} car lines in gen_assets")
        check(len(ui["cars1"]) * 4 <= 128 and len(ui["cars2"]) * 4 <= 128,
              f"{fl} car lines fit width")
        check("PSI MAY BE WRONG" not in assets,
              f"{fl} no safety warning rows on the listening screen")
        # Every app has one demod, so no hint offers a mode key. STAR is the
        # IF preset in the FSK apps and unused in the OOK apps.
        check("MODE" not in ui["hint"], f"{fl} hints omit mode")
        check(("* IF" in ui["hint"]) == (ui["mode"] == "FSK"), f"{fl} IF key only on FSK")
        # Headline length fits 128 px tiny font (4 px/glyph).
        check(len(ui["listen"]) * 4 <= 128, f"{fl} listening line fits width: {ui['listen']}")
        # Locked flavours must not advertise dead band/mode keys.
        if fl in ("eu2", "na2", "eu3"):
            check("2 BAND" not in ui["hint"], f"{fl} hints omit band")
    check("T_AUTO" not in assets and "T_MODE" not in assets, "no AUTO or MODE strings")
    hdr = read("dectpms.h")
    m = re.search(r"TPMS_FLAVOUR_EU2\) \|\| defined\(TPMS_FLAVOUR_NA2\)\n"
                  r"#define TPMS_HAVE_OOK 1\n#define TPMS_HAVE_SCHR 1", hdr)
    check(m is not None, "Schrader decodes in the OOK apps (EU2 / NA2)")
    check(re.search(r"defined\(TPMS_HOST_ALL\) \|\| defined\(TPMS_FLAVOUR_EU3\)\n"
                    r"#define TPMS_HAVE_RENA 1", hdr) is not None,
          "Renault decodes in TPMS EU3 only")
    check(re.search(r"TPMS_FLAVOUR_EU\) \|\| defined\(TPMS_FLAVOUR_NA\)\n"
                    r"#define TPMS_HAVE_TOYT 1", hdr) is not None,
          "Toyota decodes in TPMS EU / NA")
    check('"eu3": 2' in assets, "EU3 menu has no BAND item")


def test_dbg_app() -> None:
    """Check that the burst recorder does not decode and is built."""
    print("Burst recorder (tpmsdbg_app.c)")
    src = read("tpmsdbg_app.c")
    sh = read("build.sh")
    check("tpms_parse_" not in src, "recorder does not decode TPMS fields")
    check("REG_47_BYPASS" in src and "APP_AF_AM" in src, "same FSK bypass and OOK AM routes")
    check("APP_KEY_1" in src and "audio_path(g.spk" in src, "speaker toggle")
    check("meterTick" in src, "live meters")
    check('tpmsdbg_app.c' in sh and 'TPMS DBG' in sh, "build.sh packs TPMS DBG")
    check("SPIKE_DB" in src and "spikeTick()" in src, "RSSI wake-spike counter")
    check("nav_dir" in src and "case APP_KEY_MENU" in src and "wizOpen()" in src,
          "MENU opens the Yes / No wizard")
    m = re.search(r"#define\s+REFRESH_FAST\s+(\d+)u", src)
    check(m is not None and int(m.group(1)) > 1, "REFRESH_FAST counts polls, not samples")
    loop = src[src.find("static void listen(void)"):]
    i_key = loop.find("++g.keyCnt < KEY_EVERY")
    i_ref = loop.find("++g.refresh")
    check(0 <= i_key < i_ref, "redraw counter runs after the key-poll gate")


def test_cap_app() -> None:
    """Check that the K-plug capture app streams safely and is built."""
    print("K-plug capture (tpmscap_app.c)")
    src = read("tpmscap_app.c")
    sh = read("build.sh")
    tool = read("tools/kplug.html")
    check('tpmscap_app.c' in sh and 'TPMS CAP' in sh, "build.sh packs TPMS CAP")
    check(all(f"->{fn}(" not in src for fn in ("blit_full", "blit_status", "viewer_update")),
          "no K5Viewer frames mixed into the stream")
    check("uartClose()" in src and "USART1_BRR = g.brr;" in src,
          "the K-plug baud rate is restored on exit")
    check("CR3_OVER8" in src, "the baud change is skipped for an unknown UART mode")
    check("IF_PRESET[g.ifp]" in src and "foffSteps() * FOFF_STEP" in src,
          "same IF presets and tuning offset as TPMS EU / NA")
    check("case APP_KEY_0:" in src and "LIGHT_ICON" in src and "BL_ALWAYS" in src,
          "0 forces the backlight, as in TPMS EU")
    rx = read("tpmsrx_app.c")
    gate = "SENS_GATE[SENS_LEVELS] = { 60u, 40u, 28u };"
    check("case APP_KEY_3:" in src and gate in src and gate in rx,
          "3 cycles the same SENS levels as the TPMS EU menu")
    check("g.sens | (g.light << 2)" in src and "this.pendingSet = 2;" in tool,
          "the SENS level and the backlight travel in the settings record")
    check("#define CMD_SYNC       0xA5u" in src and "const CMD_SYNC = 0xA5;" in tool,
          "both ends use the same command sync byte")
    check("b == (uint8_t)~g.rxCmd" in src and "c ^ 0xFF" in tool,
          "commands carry an inverted check byte")
    nibbles = ("band: 0x10", "ifp: 0x20", "offset: 0x30", "sens: 0x40", "light: 0x50",
               "clear: 0x60", "report: 0x70")
    check(all(n in tool for n in nibbles) and all(f"case {i}u:" in src for i in range(1, 8)),
          "the page and the radio agree on the command fields")
    check("USART1_CR3 = g.cr3 & ~CR3_DMAR;" in src and "USART1_CR3 = g.cr3;" in src,
          "the K-plug receive DMA is handed back on exit")
    check("case APP_KEY_4:" in src and "if (g.ook) g.A->set_af(APP_AF_AM);" in src
          and "(g.ook << 3)" in src and "demod: 0x80" in tool and "case 8u:" in src,
          "4 and command 0x8v switch FSK / OOK; the demod travels in the settings record")
    check("function decodeOok(" in tool and all(m in tool for m in ("parseSchrader", "parseEg53",
          "parseBmw", "parseNissan")), "kplug.html decodes every OOK model of TPMS EU2 / NA2")
    check("CMD_GAP_MS" in tool and "sendChain" in tool,
          "the page spaces commands: TPMS CAP holds one until its next key poll")
    check('id="offSlider" type="range" min="-8" max="7" step="1"' in tool,
          "the offset slider covers the radio's -40 to +35 kHz in 5 kHz steps")
    for mark in ("MARK_GAP", "MARK_SET", "MARK_HIT"):
        check(f"#define {mark}" in src and mark in tool, f"{mark} shared with kplug.html")
    check("const BAUD = 115200;" in tool and "K-PLUG 115200:" in read("gen_cap_assets.py"),
          "both ends use 115200 baud")


def test_build_flavours() -> None:
    """Check that build.sh builds every flavour from one source."""
    print("Build flavours (build.sh)")
    sh = read("build.sh")
    for name in ("TPMS_FLAVOUR_EU", "TPMS_FLAVOUR_NA", "TPMS_FLAVOUR_EU2", "TPMS_FLAVOUR_NA2",
                 "TPMS_FLAVOUR_EU3"):
        check(name in sh, f"builds {name}")
    check('TAG = "v8.0.0"' in read("tools/fetch_sdk.py"), "SDK pinned to firmware v8.0.0")
    # Firmware v8 refuses header version 1 (v7) and v7 refuses version 2. A
    # stale sdk/ folder would pack version 1 without any build error.
    build = os.path.join(ROOT, "build")
    files = os.listdir(build) if os.path.isdir(build) else []
    apps = sorted(f for f in files if f.endswith(".app"))
    for name in apps:
        with open(os.path.join(build, name), "rb") as f:
            head = f.read(6)
        check(head == b"FAP1\x02\x00", f"{name} has the v8 header (version 2)")
    check('"${APP}_app.c"' in sh or "${APP}_app.c" in sh, "single tpmsrx_app.c for all apps")


def main() -> int:
    """Run the variant checks.

    @return Zero when every check passed.
    """
    print("variant / RF / layout host checks")
    test_rf_source()
    test_layout_source()
    test_assets_and_flavours()
    test_dbg_app()
    test_cap_app()
    test_build_flavours()
    if fails:
        print(f"{fails} check(s) failed")
        return 1
    print("variant checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
