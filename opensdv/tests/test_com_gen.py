"""com_gen: DBC -> Com layer. The generated C is compiled and compared against the hand-written
decoder/encoders in 09_vecu/cc_vecu/cc_can.c over random frames."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from opensdv.codegen import com_gen

REPO = Path(__file__).parents[2]
CC = REPO / "use_cases/cruise_control"
sys.path.insert(0, str(CC / "03_arxml"))

DBC = """VERSION ""
BU_: A B
BO_ 10 Tx: 2 A
 SG_ S1 : 3|5@1+ (1,0) [0|31] "" B
 SG_ S2 : 8|8@1+ (1,0) [0|255] "" B
BO_ 11 Rx: 2 B
 SG_ R1 : 0|4@1+ (1,0) [0|15] "" A
 SG_ R2 : 4|12@1+ (1,0) [0|4095] "" A
BO_ 12 Mot: 2 B
 SG_ M1 : 7|8@0+ (1,0) [0|255] "" A
"""


def test_rx_tx_split_by_node():
    h, c = com_gen.generate([DBC], {("Tx", "S1"): "f1", ("Tx", "S2"): "f2", ("Rx", "R1"): "f3"}, "A", "t.dbc")
    assert "Com_TxPack_Tx" in h and "Com_TxPack_Rx" not in h
    assert "case 11u" in c and "case 10u" not in c


def test_big_endian_rejected():
    with pytest.raises(ValueError, match="big-endian"):
        com_gen.generate([DBC], {("Mot", "M1"): "f"}, "A", "t.dbc")


def test_duplicate_can_id_rejected():
    other = "BU_: A B\nBO_ 10 Tx2: 1 A\n SG_ Z : 0|8@1+ (1,0) [0|1] \"\" B\n"
    with pytest.raises(ValueError, match="CAN id 10"):
        com_gen.generate([DBC, other], {("Tx", "S1"): "f", ("Tx2", "Z"): "g"}, "A", "t.dbc")


def test_unknown_signal_in_mapping_rejected():
    with pytest.raises(KeyError):
        com_gen.generate([DBC], {("Tx", "Nope"): "f"}, "A", "t.dbc")


HARNESS = r"""
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "Com_Cfg.h"
#include "cc_can.h"

static void dump(unsigned id) {
    printf("%u | %u %u %u %u %u %u %u %u %u %u\n", id, g_can_bus.vehicle_speed, g_can_bus.actual_speed,
        g_can_bus.brake_pedal, g_can_bus.hmi_command, g_can_bus.hmi_set_speed,
        g_can_bus.cc_state, g_can_bus.ic_set_speed, g_can_bus.cc_warning, g_can_bus.cc_active, g_can_bus.ic_warning);
}
int main(void) {
    static const unsigned ids[] = {200, 201, 300, 500};
    srand(1234);
    for (int n = 0; n < 2000; n++) {
        CanFrameType fr; memset(&fr, 0, sizeof fr);
        fr.id = ids[rand() % 4]; fr.dlc = 4;
        for (int i = 0; i < 8; i++) fr.data[i] = (uint8_t)rand();
        memset((void *)&g_can_bus, 0, sizeof g_can_bus);
        Cc_Can_Decode(&fr); printf("H "); dump(fr.id);
        memset((void *)&g_can_bus, 0, sizeof g_can_bus);
        Com_RxIndication(fr.id, fr.data, fr.dlc); printf("G "); dump(fr.id);
    }
    for (int n = 0; n < 2000; n++) {
        g_can_bus.cc_active = rand() & 1; g_can_bus.cc_set_speed = (uint8_t)rand();
        g_can_bus.cc_state = (uint8_t)rand(); g_can_bus.cc_warning = (uint8_t)rand();
        CanFrameType fr; memset(&fr, 0, sizeof fr);
        Cc_Can_EncodeCcCommand(&fr);
        uint8_t d[8]; uint8_t dlc;
        Com_TxPack_CC_Command(d, &dlc);
        printf("T %d %d\n", memcmp(fr.data, d, 2), dlc);
        g_can_bus.ic_cc_state = (uint8_t)rand(); g_can_bus.ic_set_speed = (uint8_t)rand();
        g_can_bus.ic_warning = (uint8_t)rand();
        uint8_t act = (uint8_t)rand(); g_can_bus.ic_actual_speed = act;
        Cc_Can_EncodeIcDisplay(&fr, act / 2.0f);
        Com_TxPack_IC_Display(d, &dlc);
        printf("I %d %d\n", memcmp(fr.data, d, 4), dlc);
    }
    return 0;
}
"""


@pytest.mark.skipif(shutil.which("gcc") is None, reason="gcc not installed")
def test_generated_com_matches_handwritten_cc_can(tmp_path):
    import generate_com
    h, c = com_gen.generate(
        [(CC / "02_network_db/cruise_control.dbc").read_text(),
         (CC / "02_network_db/ic_signals/ic_cluster.dbc").read_text()],
        {**generate_com.CORE_MAP, **generate_com.CLUSTER_MAP}, generate_com.NODE, "test")
    (tmp_path / "Com_Cfg.h").write_text(h)
    (tmp_path / "Com_Cfg.c").write_text(c)
    (tmp_path / "harness.c").write_text(HARNESS)
    exe = tmp_path / "harness"
    r = subprocess.run(
        ["gcc", "-B/usr/bin", "-Wall", "-o", str(exe), str(tmp_path / "harness.c"), str(tmp_path / "Com_Cfg.c"),
         str(CC / "06_src/BSW/ComStack/Can_Com.c"), str(CC / "09_vecu/cc_vecu/cc_can.c"),
         f"-I{tmp_path}", f"-I{CC / '06_src/include'}", f"-I{CC / '06_src/BSW/ComStack'}",
         f"-I{CC / '09_vecu/cc_vecu'}", f"-I{REPO / 'opensdv/vmcal'}"],
        capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout.splitlines()
    hand = [l[2:] for l in out if l.startswith("H ")]
    gen = [l[2:] for l in out if l.startswith("G ")]
    assert len(hand) == len(gen) == 2000
    assert hand == gen   # cc_can.c now agrees with the DBC on every RX signal, incl. CC_HMI_SetSpeed
    assert all(l == "T 0 4" for l in out if l.startswith("T ")), "CC_Command bytes differ"
    assert all(l == "I 0 4" for l in out if l.startswith("I ")), "IC_Display bytes differ"


def test_checked_in_com_cfg_is_current():
    import generate_com
    h, c = com_gen.generate(
        [(CC / "02_network_db/cruise_control.dbc").read_text(),
         (CC / "02_network_db/ic_signals/ic_cluster.dbc").read_text()],
        {**generate_com.CORE_MAP, **generate_com.CLUSTER_MAP}, generate_com.NODE,
        "02_network_db/cruise_control.dbc + ic_signals/ic_cluster.dbc")
    assert (CC / "06_src/BSW/ComStack/Com_Cfg.h").read_text() == h
    assert (CC / "06_src/BSW/ComStack/Com_Cfg.c").read_text() == c


def test_hil_server_cc_hmi_frame_matches_dbc():
    """tools/hil_can_server.py must encode CC_HMI the way the DBC defines it (SetSpeed at bit 4)."""
    import importlib.util
    from opensdv.core import dbc
    spec = importlib.util.spec_from_file_location("hil_can_server", REPO / "tools/hil_can_server.py")
    hil = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hil)
    msgs = dbc.parse((CC / "02_network_db/cruise_control.dbc").read_text())
    for cmd, spd in [(1, 80), (1, 255), (3, 0), (2, 17), (5, 200)]:
        frames = [f for f in hil.encode_signals({"cc_command": cmd, "cc_set_speed": spd}) if f[0] == 500]
        assert len(frames) == 1
        got = dbc.decode(msgs[500], frames[0][1])
        assert got["CC_HMI_Command"] == cmd and got["CC_HMI_SetSpeed"] == spd, (cmd, spd, got)
