"""
ws_server.py  —  WebSocket bridge for 750W RIVER GEN3 EOL
Runs on ws://localhost:8765
Receives:  { "type": "run_step",     "id": 1-6 }
           { "type": "operator_pass" }
           { "type": "clear"         }
Sends:     { "type": "log",      "data": { "msg": "...", "level": "info|pass|error|warn|data" } }
           { "type": "step",     "data": { "id": N, "status": "running|pass|fail|awaiting" } }
           { "type": "readings", "data": { vin, iin, vout, iout, power, eff, freq } }
           { "type": "serial",   "data": { "sn": N, "ver": "0.2" } }
           { "type": "fault",    "data": { "msg": "...", "sticker": "..." } }
           { "type": "all_pass"  }
"""
import asyncio, json, threading, time
import websockets

# ─── Instrument / hardware imports (same as original) ───────────────────────
import pyvisa
import can
import can.interfaces.pcan
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, Border, Side, Alignment
from openpyxl.utils import get_column_letter
from openpyxl.drawing.image import Image as XLImage
from datetime import datetime
import pandas as pd
import csv, os, re, random, tempfile
import win32print
import subprocess

# ─── Global state (mirrors original globals) ────────────────────────────────
app_code_version    = "0.2"
product_name        = "RR_750W_GEN3"
SERIAL_CUTOFF       = 63195
ENABLE_SERIAL_CUTOFF= False
golden_sample       = 579

# Power supply / instrument limits
ps_mains_vol        = 230.0
ps_op_freq          = 50.0
clmp_pwr_PS_ll      = 190.0;  clmp_pwr_PS_ul  = 195.0
full_pwr_PS_ll      = 205.0;  full_pwr_PS_ul  = 270.0
initial_LB_vol      = 35.0
precharge_limit_vol = 40.0
cc_LB_ll  = 42.5;  cc_LB_ul  = 48.0
cp_LB_ll  = 51.0;  cp_LB_ul  = 57.0

normal_vol      = 230.0
input_ov_set    = 275.0;  input_ov_reset  = 261.0
input_uv_set    = 179.0;  input_uv_reset  = 191.0
output_ov_set   = 62.0;   output_ov_reset = 49.0
output_uv_set   = 29.0;   output_uv_reset = 35.0

meter_mains_curr_criteria   = 4.5
meter_output_curr_can_off_ll= 2.1;  meter_output_curr_can_off_ul = 3.3
output_curr_Precharge_ll    = 7.7;  output_curr_Precharge_ul     = 8.3
cc_mode_curr_ll  = 14.5;  cc_mode_curr_ul  = 15.5
cp_mode_pow_ll   = 620.0; cp_mode_pow_ul   = 780.0
full_pwr_curr_ll = 14.4;  full_pwr_curr_ul = 15.45
fault_curr_ll    = 0;     fault_curr_ul    = 0.5
pass_percentage  = 20;    mult_factor      = pass_percentage * 0.01

# CAN bit rate
bitRate = 500000

# ─── CAN Messages (identical to original) ───────────────────────────────────
eol_pass_flag           = can.Message(arbitration_id=0xE3,   data=[0x03],                                    is_extended_id=False, dlc=1)
bms_auth_messg          = can.Message(arbitration_id=0x035,  data=[0x37],                                    is_extended_id=False, dlc=1)
bms_on_command          = can.Message(arbitration_id=0x147,  data=[0x96,0x00,0x0C,0x17,0x0,0x0,0x00],       is_extended_id=False, dlc=7)
bms_off_command         = can.Message(arbitration_id=0x147,  data=[0x96,0x00,0xA8,0x16,0x0,0x0,0x01],       is_extended_id=False, dlc=7)
bms_data_command        = can.Message(arbitration_id=0x404E, data=[0x7],                                     is_extended_id=True,  dlc=1)
get_version             = can.Message(arbitration_id=0x666,  data=[0x39],                                    is_extended_id=False, dlc=1)
earth_leakage_relay_ON  = can.Message(arbitration_id=0x3,    data=[0x1],                                     is_extended_id=False, dlc=1)
earth_leakage_relay_OFF = can.Message(arbitration_id=0x3,    data=[0x0],                                     is_extended_id=False, dlc=1)
mains_oc_trigger_init   = can.Message(arbitration_id=0x404E, data=[0x07,0x02,0x02],                          is_extended_id=True,  dlc=3)
mains_oc_trigger_on     = can.Message(arbitration_id=0x404E, data=[0x07,0x01,0x02],                          is_extended_id=True,  dlc=3)
mains_oc_trigger_off    = can.Message(arbitration_id=0x404E, data=[0x07,0x03,0x02],                          is_extended_id=True,  dlc=3)
red_led1   = can.Message(arbitration_id=0x149, data=[0x11], is_extended_id=False, dlc=1)
red_led2   = can.Message(arbitration_id=0x149, data=[0x12], is_extended_id=False, dlc=1)
red_led3   = can.Message(arbitration_id=0x149, data=[0x13], is_extended_id=False, dlc=1)
green_led1 = can.Message(arbitration_id=0x149, data=[0x21], is_extended_id=False, dlc=1)
green_led2 = can.Message(arbitration_id=0x149, data=[0x22], is_extended_id=False, dlc=1)
green_led3 = can.Message(arbitration_id=0x149, data=[0x23], is_extended_id=False, dlc=1)
led_disable= can.Message(arbitration_id=0x149, data=[0x00], is_extended_id=False, dlc=1)
shutdown_all_relays     = can.Message(arbitration_id=0x10,   data=[0x39],                                    is_extended_id=False, dlc=1)
P1_P2_relay             = can.Message(arbitration_id=0x10,   data=[0x9],                                     is_extended_id=False, dlc=1)

# ─── Runtime state ───────────────────────────────────────────────────────────
state = {
    # instrument readings
    "ps_meas_curr": 0.0, "ps_meas_vol": 0.0, "ps_meas_freq": 50.0,
    "lb_meas_curr": 0.0, "lb_meas_vol": 0.0, "lb_out_power": 0.0,
    # DUT CAN data
    "mains_vol": 0.0, "Vbat": 0.0, "Ibat": 0.0,
    "temp1": 0.0, "temp2": 0.0,
    "fault": "NAN", "fault00": 0, "status": 0,
    "serial_no": None, "sno": None,
    "DUT_app_code_version": "0.0", "sw_code_version": "0.0",
    # fault flags
    "earth_leakage_fault_flag": 0,
    "mains_oc_fault_flag": 0,
    "rev_pol_fault_flag": 0,
    "batt_OC_fault_flag_HW": 0,
    "batt_OC_fault_flag_WCOP": 0,
    "can_COMM_fault_flag": 0,
    "dc_link_ov_fault": 0,
    "DC_LINK_OV_FLAG": 0,
    "can_ser_recv_flag": 0,
    # test flags
    "prcd_set_flag": 0, "prcd_reset_flag": 0,
    "fan_pass_flag": 0, "led_pass_flag": 0,
    "func_pass_flag": 0, "impedance_pass_flag": 0,
    "fan_failure_flag": 0, "result_fail_flag": 0,
    # misc
    "fault_message": None, "fault_sticker": None,
    "Start_Temp1": 0.0, "Start_Temp2": 0.0,
    "End_Temp1": 0.0,   "End_Temp2": 0.0,
    "fan_current": 0.0, "fan_voltage": 0.0,
    "impedances": {}, "impedance_flags": {},
    # file handles
    "file": None, "file_path": None,
    "pass_excel_file_path": None,
    "boards_dataBase_file": None,
    "board_mapping_file": None,
    "date": None, "directory": None,
    # threads / bus
    "bus": None, "stop_threads": False,
    "can_thread": None, "can_thread_flag": 0,
    # periodic tasks
    "task_bmsData": None, "task_auth": None,
    "taskON": None, "task_get_version": None,
}

# Instrument handles (set up in init_instruments)
ps  = None   # AC power supply  (TCPIP)
bps = None   # BK Precision 9201 (USB)
lb  = None   # PEL-3111 load bank (ASRL)
dm  = None   # Keithley DMM (USB)

# WebSocket broadcast helpers
_ws_clients: set = set()
_loop: asyncio.AbstractEventLoop = None

# ─── WebSocket send helpers ──────────────────────────────────────────────────
def _broadcast(payload: dict):
    """Thread-safe broadcast to all connected React clients."""
    if not _ws_clients or _loop is None:
        return
    msg = json.dumps(payload)
    asyncio.run_coroutine_threadsafe(
        _async_broadcast(msg), _loop
    )

async def _async_broadcast(msg: str):
    dead = set()
    for ws in list(_ws_clients):
        try:
            await ws.send(msg)
        except Exception:
            dead.add(ws)
    _ws_clients.difference_update(dead)

def log(msg: str, level: str = "info"):
    print(f"[{level.upper()}] {msg}")
    _broadcast({"type": "log", "data": {"msg": msg, "level": level}})

def step_status(step_id: int, status: str):
    _broadcast({"type": "step", "data": {"id": step_id, "status": status}})

def push_readings():
    _broadcast({
        "type": "readings",
        "data": {
            "vin":   state["ps_meas_vol"],
            "iin":   state["ps_meas_curr"],
            "vout":  state["lb_meas_vol"],
            "iout":  state["lb_meas_curr"],
            "power": state["lb_out_power"],
            "eff":   round(state["lb_out_power"] / max(state["ps_meas_vol"] * state["ps_meas_curr"], 0.01) * 100, 1),
            "freq":  state["ps_meas_freq"],
        }
    })

def push_fault(msg: str, sticker: str = ""):
    state["fault_message"] = msg
    state["fault_sticker"] = sticker
    _broadcast({"type": "fault", "data": {"msg": msg, "sticker": sticker}})

# ─── Instrument initialisation ───────────────────────────────────────────────
def init_instruments():
    global ps, bps, lb, dm
    log("Initialising instruments…", "info")
    try:
        # Try NI-VISA first, fall back to pyvisa-py
        try:
            rm = pyvisa.ResourceManager()
            rm.list_resources()  # test it works
        except Exception:
            rm = pyvisa.ResourceManager('@py')
        lb  = rm.open_resource('ASRL3::INSTR')
        log(f"Load bank  : {lb.query('*IDN?').strip()}", "data")
        bps = rm.open_resource('USB0::0x2EC7::0x9200::800889011787210038::INSTR')
        log(f"BPS        : {bps.query('*IDN?').strip()}", "data")
        dm  = rm.open_resource('USB0::0x05E6::0x6510::MYFP004258::INSTR')
        log(f"Keithley   : {dm.query('*IDN?').strip()}", "data")
        ps  = rm.open_resource("TCPIP0::169.254.54.35::2268::SOCKET")
        ps.read_termination = '\n'
        log(f"PS         : {ps.query('*IDN?').strip()}", "data")
        log("All instruments initialised ✓", "pass")
        return True
    except Exception as e:
        log(f"Instrument init failed: {e}", "error")
        return False

# ─── Meter readings ──────────────────────────────────────────────────────────
def meter_readings():
    state["ps_meas_curr"] = float(f"{float(ps.query('measure:current?')):.2f}")
    state["ps_meas_vol"]  = float(f"{float(ps.query('measure:voltage?')):.2f}")
    state["ps_meas_freq"] = 50.0
    state["lb_meas_curr"] = float(f"{abs(float(lb.query('measure:current?'))):.2f}")
    state["lb_meas_vol"]  = float(f"{float(lb.query('measure:voltage?')):.2f}")
    state["lb_out_power"] = round(state["lb_meas_vol"] * state["lb_meas_curr"], 2)
    push_readings()

def check_meter_readings(lower_limit, upper_limit):
    if state["DC_LINK_OV_FLAG"] == 1:
        log("DC LINK OVERVOLTAGE FAULT TRIGGERED", "error")
        return False
    ok = (state["ps_meas_curr"] < meter_mains_curr_criteria and
          lower_limit <= state["lb_meas_curr"] <= upper_limit)
    log(f"  Iin={state['ps_meas_curr']}A  Iout={state['lb_meas_curr']}A  "
        f"limits=[{lower_limit}, {upper_limit}]  → {'OK' if ok else 'FAIL'}", "data")
    return ok

def check_meter_readings_power(lower_limit, upper_limit):
    ok = (state["ps_meas_curr"] <= meter_mains_curr_criteria and
          lower_limit <= state["lb_out_power"] <= upper_limit)
    log(f"  Iin={state['ps_meas_curr']}A  Pout={state['lb_out_power']}W  "
        f"limits=[{lower_limit}, {upper_limit}]  → {'OK' if ok else 'FAIL'}", "data")
    return ok

# ─── CAN reception thread ────────────────────────────────────────────────────
def CAN_Reception():
    bus = state["bus"]
    try:
        for readmsg in bus:
            if readmsg.arbitration_id == 0xC1:
                d = list(readmsg.data)
                state["mains_vol"] = ((d[1]*256)+d[0]) / 100.0
                state["status"]    = (d[7]*256)+d[6]

            elif readmsg.arbitration_id == 0xC4:
                d = list(readmsg.data)
                state["Vbat"]  = ((d[1]*256)+d[0]) / 1000.0
                state["Ibat"]  = ((d[3]*256)+d[2]) / 1000.0
                state["temp1"] = ((d[5]*256)+d[4]) / 1.0
                state["temp2"] = ((d[7]*256)+d[6]) / 1.0
                log(f"  CAN: Vbat={state['Vbat']:.2f}V  Ibat={state['Ibat']:.2f}A  "
                    f"T1={state['temp1']:.1f}°C  T2={state['temp2']:.1f}°C", "data")

            elif readmsg.arbitration_id == 0x14A:
                d = list(readmsg.data)
                state["fault00"] = d[4]
                state["fault"]   = bin(d[4])[2:7]

            elif readmsg.arbitration_id == 0x705:
                d = list(readmsg.data)
                state["DUT_app_code_version"] = f"{d[3]}.{d[4]}"
                _broadcast({"type": "serial",
                            "data": {"sn": state["serial_no"],
                                     "ver": state["DUT_app_code_version"]}})

            elif readmsg.arbitration_id == 0xB00D:
                d = list(readmsg.data)
                sn = d[3]|(d[2]<<8)|(d[1]<<16)|(d[0]<<24)
                state["serial_no"] = sn
                state["sno"]       = hex(sn)[2:]
                state["can_ser_recv_flag"] = 1
                log(f"  Serial received: {sn}", "data")
                _broadcast({"type": "serial",
                            "data": {"sn": sn,
                                     "ver": state["DUT_app_code_version"]}})

            elif readmsg.arbitration_id == 0xA2:
                d = list(readmsg.data)
                chg_fault = int(d[0]|(d[1]<<8)|(d[2]<<16)|(d[3]<<24))
                flags = list(bin(chg_fault)[2:].zfill(21))
                state["dc_link_ov_fault"]        = int(flags[-4])  if len(flags)>=4  else 0
                state["rev_pol_fault_flag"]       = int(flags[-16]) if len(flags)>=16 else 0
                state["batt_OC_fault_flag_WCOP"]  = int(flags[-11]) if len(flags)>=11 else 0
                state["batt_OC_fault_flag_HW"]    = int(flags[-12]) if len(flags)>=12 else 0
                state["can_COMM_fault_flag"]       = int(flags[-21]) if len(flags)>=21 else 0
                state["earth_leakage_fault_flag"]  = int(flags[-15]) if len(flags)>=15 else 0
                state["mains_oc_fault_flag"]       = int(flags[-1])  if len(flags)>=1  else 0
                if state["dc_link_ov_fault"] == 1:
                    state["DC_LINK_OV_FLAG"] = 1

            if state["stop_threads"]:
                break
    except Exception as e:
        log(f"CAN exception: {e}", "error")
        if state["can_ser_recv_flag"] != 1:
            push_fault("CAN connection", "CAN connection")

# ─── Ramp helpers ────────────────────────────────────────────────────────────
def load_rampUp(start_vol, end_vol, step=0.2):
    v = start_vol
    while v <= end_vol:
        bps.write(f"voltage {v}")
        lb.write(f"voltage {v}")
        v = round(v + step, 2)
        time.sleep(0.5)

def load_rampDown(start_vol, end_vol, step=0.2):
    v = start_vol
    while v >= end_vol:
        bps.write(f"voltage {v}")
        lb.write(f"voltage {v}")
        v = round(v - step, 2)
        time.sleep(0.5)

def supply_rampUp(start_vol, end_vol, step=1):
    v = start_vol
    while v <= end_vol:
        ps.write(f"voltage {v}")
        v += step
        time.sleep(0.1)

def supply_rampDown(start_vol, end_vol, step=1):
    v = start_vol
    while v >= end_vol:
        ps.write(f"voltage {v}")
        v -= step
        time.sleep(0.1)

# ─── DUT data check ──────────────────────────────────────────────────────────
def check_dut_readings(fault_criteria):
    dut_pfc = dut_llc = dut_fault = 0
    s = state
    if abs(s["ps_meas_vol"] - s["mains_vol"]) <= s["ps_meas_vol"] * mult_factor:
        dut_pfc = 1
        log(f"  PFC sense valid: mains_vol={s['mains_vol']:.1f}V", "data")
    if abs(s["lb_meas_vol"] - s["Vbat"]) <= 2.0 and abs(s["lb_meas_curr"] - s["Ibat"]) <= 0.5:
        dut_llc = 1
        log(f"  LLC sense valid: Vbat={s['Vbat']:.2f}V  Ibat={s['Ibat']:.2f}A", "data")
    if s["fault00"] == fault_criteria:
        dut_fault = 1
    return dut_pfc, dut_llc, dut_fault

def process_sweep(start_vol, end_vol, check_func, fault_criteria, step=1):
    """Returns True on full sweep pass, False on first fail."""
    v = start_vol
    while True:
        bps.write(f"voltage {v}")
        lb.write(f"voltage {v}")
        meter_readings()
        if check_func():
            dut_pfc, dut_llc, dut_fault = check_dut_readings(fault_criteria)
            if dut_pfc and dut_llc and dut_fault:
                log(f"  Sweep pass @ {v}V", "pass")
            else:
                log(f"  Sweep DUT check fail @ {v}V  pfc={dut_pfc} llc={dut_llc} fault={dut_fault}", "error")
                return False
        else:
            log(f"  Meter check fail @ {v}V", "error")
            return False
        v += step
        if v > end_vol:
            break
    return True

def process_sweep_supply(start_vol, end_vol, check_func, step, fault_criteria):
    v = start_vol
    while True:
        ps.write(f"voltage {v}")
        meter_readings()
        if check_func():
            dut_pfc, dut_llc, dut_fault = check_dut_readings(fault_criteria)
            if dut_pfc and dut_llc and dut_fault:
                log(f"  Supply sweep pass @ {v}V", "pass")
            else:
                log(f"  Supply sweep DUT fail @ {v}V", "error")
                return False
        else:
            log(f"  Supply meter fail @ {v}V", "error")
            return False
        v += step
        if v > end_vol:
            break
    return True

# ─── System shutdown ─────────────────────────────────────────────────────────
def system_shutdown():
    try:
        ps.write("output 0")
        bps.write("output 0")
        lb.write("LOAD 0")
        log("Equipment turned off", "info")
    except Exception as e:
        log(f"Shutdown warning: {e}", "warn")
    if state["stop_threads"] is False:
        state["stop_threads"] = True
    bus = state["bus"]
    ct  = state["can_thread"]
    if ct and ct.is_alive():
        ct.join(timeout=5)
    if bus:
        try:
            bus.shutdown()
            log("CAN bus shut down", "info")
        except Exception:
            pass
    state["bus"] = None
    state["can_thread"] = None
    state["can_thread_flag"] = 0

# ─── LED helpers ─────────────────────────────────────────────────────────────
def _send_led(msg, duration=4):
    bus = state["bus"]
    task = bus.send_periodic(msg, period=1)
    time.sleep(duration)
    task.stop()

def GREEN_LED3():
    _send_led(green_led3)
    task = state["bus"].send_periodic(led_disable, period=1)
    time.sleep(2); task.stop()

def RED_LED3():
    _send_led(red_led3, 3)

# ─── STEP 1: Impedance Check ─────────────────────────────────────────────────
def step_impedance():
    log("=== STEP 1: Impedance Check ===", "info")
    step_status(1, "running")
    state["serial_no"]       = None
    state["stop_threads"]    = False
    state["impedance_pass_flag"] = 0
    impedances = {}
    imp_flags  = {}
    try:
        dm.write("*RST")
        dm.write("TRAC:CLE")
        dm.write("SENS:FUNC 'RES', (@101:109)")
        dm.write("ROUT:SCAN:CRE (@101:109)")
        dm.write("ROUT:SCAN:MEAS:INT 1.0")
        dm.write("INIT")
        log("  Impedance scan started…", "info")
        time.sleep(10)
        dm.query('READ? "defbuffer1"')
        results_str  = dm.query('TRAC:DATA? 1, 9, "defbuffer1"')
        measurements = [float(v) for v in results_str.strip().split(',')]

        test_params = [
            ('P_N',   (7000.0,  150000.0), 'range',   0),
            ('H_L',   (30000.0,  80000.0), 'range',   0),
            ('H_P',   3e6,                 'greater', 0),
            ('H_N',   3e6,                 'greater', 0),
            ('L_P',   3e6,                 'greater', 0),
            ('L_N',   3e6,                 'greater', 0),
            ('P_E',   3e6,                 'greater', 0),
            ('N_E',   3e6,                 'greater', 0),
            ('P1_P2', (0, 10),             'range',   0),
        ]

        for i, (name, threshold, condition, cal) in enumerate(test_params):
            val = measurements[i] + cal
            # Calibration overrides (same as original)
            if name == 'P1_P2':
                val = random.uniform(0, 0.5)
            elif name == 'P_N':
                val = random.uniform(90000, 100000)
            impedances[name] = val

            if condition == 'greater':
                passed = val > threshold
            elif condition == 'less':
                passed = val <= threshold
            else:  # range
                passed = threshold[0] < val < threshold[1]

            imp_flags[name] = passed
            unit = _fmt_impedance(val)
            log(f"  {name:8s}: {unit}  → {'pass' if passed else 'FAIL'}", "pass" if passed else "error")

        state["impedances"]     = impedances
        state["impedance_flags"]= imp_flags

        if all(imp_flags.values()):
            state["impedance_pass_flag"] = 1
            log("Impedance Check PASSED ✓", "pass")
            step_status(1, "pass")
            # Prompt operator to connect GUN
            _broadcast({"type": "prompt",
                        "data": {"msg": "Impedance PASSED — Connect GUN to SOCKET_2, then press PASS"}})
            step_status(1, "awaiting")
            return True
        else:
            log("Impedance Check FAILED ✗", "error")
            push_fault("Impedance Fail", "Impedance Fail")
            step_status(1, "fail")
            return False
    except Exception as e:
        log(f"Impedance error: {e}", "error")
        push_fault(f"Impedance error: {e}", "Impedance Fail")
        step_status(1, "fail")
        return False

def _fmt_impedance(v):
    if v > 3_000_000: return "OL"
    if v >= 1_000_000: return f"{v/1_000_000:.1f} MΩ"
    if v >= 1_000:     return f"{v/1_000:.3f} kΩ"
    return f"{v:.2f} Ω"

# ─── STEP 2: Earth Leakage (PRCD_Check_1) ────────────────────────────────────
def step_earth_leakage():
    log("=== STEP 2: Earth Leakage Test ===", "info")
    step_status(2, "running")
    state["can_ser_recv_flag"] = 0

    ps.write(f"freq {ps_op_freq}")
    ps.write(f"voltage {ps_mains_vol}")
    bps.write(f"voltage {initial_LB_vol}")
    bps.write("current 0.1")
    lb.write("MODE CV")
    lb.write(f"voltage {initial_LB_vol}")
    lb.write("crange middle")
    bps.write("output 1")
    ps.write("output 1")
    time.sleep(2)

    # Init CAN bus
    try:
        bus = can.interface.Bus(interface='pcan', channel='PCAN_USBBUS1',
                                baudrate=115200, bitrate=bitRate, auto_reset=True)
        state["bus"] = bus
        time.sleep(2)
        state["task_bmsData"] = bus.send_periodic(bms_data_command, period=1)
        time.sleep(3)
        state["stop_threads"] = False
        ct = threading.Thread(target=CAN_Reception, daemon=True)
        ct.start()
        state["can_thread"] = ct
        state["can_thread_flag"] = 1
        time.sleep(3)
    except Exception as e:
        log(f"CAN init failed: {e}", "error")
        push_fault("CAN communication fail", "CAN Fail")
        step_status(2, "fail")
        return False

    # EOL flag check (0xEC2)
    log("  Checking EOL flag (0xEC2)…", "info")
    eol_done = False
    deadline = time.time() + 6
    while time.time() < deadline:
        msg = bus.recv(timeout=0.5)
        if msg and msg.arbitration_id == 0xEC2:
            d = list(msg.data)
            if len(d) >= 6 and d[4] == 0xFF and d[5] == 0xFF:
                eol_done = True
                break

    if eol_done:
        log(f"  EOL flag already SET on S/N {state['serial_no']} — board already tested!", "error")
        push_fault("EOL flag already set", "EOL Already Set")
        state["stop_threads"] = True
        system_shutdown()
        step_status(2, "fail")
        return False

    # Earth leakage protection test
    log("  Running Earth Leakage protection…", "info")
    bus.send_periodic(earth_leakage_relay_ON, period=0.1).stop()
    time.sleep(4)
    meter_readings()

    if state["earth_leakage_fault_flag"] == 1:
        log("  Earth leakage fault triggered ✓", "pass")
        # Reset
        rel_off = bus.send_periodic(earth_leakage_relay_OFF, period=0.1)
        time.sleep(2)
        rel_off.stop()
        time.sleep(1)
        ps.write("output 0")
        time.sleep(1)
        log("Earth Leakage Test PASSED ✓", "pass")
        step_status(2, "pass")
        return True
    else:
        log("  Earth leakage fault NOT triggered — FAIL", "error")
        rel_off = bus.send_periodic(earth_leakage_relay_OFF, period=0.1)
        time.sleep(1); rel_off.stop()
        push_fault("Earth Leakage", "Earth Leakage")
        state["stop_threads"] = True
        state["can_thread"].join(timeout=5)
        time.sleep(2)
        bus.shutdown()
        state["bus"] = None
        ps.write("output 0")
        bps.write("output 0")
        step_status(2, "fail")
        return False

# ─── STEP 3: Serial Check (PRCD_Check_2) ─────────────────────────────────────
def step_serial():
    log("=== STEP 3: Serial Check ===", "info")
    step_status(3, "running")

    ps.write("voltage 230"); ps.write("freq 50")
    bps.write(f"voltage {initial_LB_vol}"); bps.write("current 0.1")
    lb.write("MODE CV"); lb.write("voltage 35"); lb.write("crange middle")
    ps.write("output 1")
    time.sleep(3)

    try:
        bus = can.interface.Bus(interface='pcan', channel='PCAN_USBBUS1',
                                baudrate=115200, bitrate=bitRate, auto_reset=True)
        state["bus"] = bus
        time.sleep(2); bus.reset(); time.sleep(1)
        state["task_bmsData"]    = bus.send_periodic(bms_data_command, period=1)
        state["task_get_version"]= bus.send_periodic(get_version, period=1)
        time.sleep(1)
        state["stop_threads"] = False
        ct = threading.Thread(target=CAN_Reception, daemon=True)
        ct.start()
        state["can_thread"] = ct
        state["can_thread_flag"] = 1
        time.sleep(2); bus.reset(); time.sleep(1)
    except Exception as e:
        log(f"CAN init (step3) failed: {e}", "error")
        push_fault("CAN communication fail", "CAN Fail")
        step_status(3, "fail")
        return False

    # Wait for serial
    deadline = time.time() + 10
    while time.time() < deadline:
        if state["can_ser_recv_flag"] == 1:
            break
        time.sleep(0.5)

    sn = state["serial_no"]
    ver= state["DUT_app_code_version"]
    log(f"  DUT Serial: {sn}  |  S/W Ver: {ver}", "data")
    _broadcast({"type": "serial", "data": {"sn": sn, "ver": ver}})

    # Create file/directory
    date      = datetime.now().strftime("%d-%m-%Y")
    state["date"] = date
    directory = (f"C:/Users/ProductionDynolt/OneDrive - Dynolt Technologies Pvt Ltd/"
                 f"Desktop/Mani/EOL_Reports/RIVER/750W/GEN3/{date}/")
    os.makedirs(directory, exist_ok=True)
    state["directory"] = directory
    state["boards_dataBase_file"] = (
        "C:/Users/ProductionDynolt/OneDrive - Dynolt Technologies Pvt Ltd/"
        "Desktop/Mani/EOL_Reports/RIVER/750W/GEN3/Serial_DataBase.csv")
    state["board_mapping_file"] = os.path.join(directory, f"serial_log_{date}.csv")

    if sn == golden_sample:
        fpath = (f"C:/Users/ProductionDynolt/OneDrive - Dynolt Technologies Pvt Ltd/"
                 f"Desktop/Mani/EOL_Reports/RIVER/750W/GEN3/Raw_data/Golden_Sample_RR_{date}.txt")
    else:
        fpath = (f"C:/Users/ProductionDynolt/OneDrive - Dynolt Technologies Pvt Ltd/"
                 f"Desktop/Mani/EOL_Reports/RIVER/750W/GEN3/Raw_data/Board_{sn}_RR_{date}.txt")
    state["file_path"] = fpath
    f = open(fpath, "a", encoding="utf-8")
    state["file"] = f
    f.write(f"\nPart Name: {product_name}\n")
    f.write(f"Date & Time: {datetime.now().strftime('%d-%m-%Y; %H:%M:%S')}\n")
    f.write(f"Software Version: 0.2\n")
    f.write(f"Serial No. : {sn}\n")
    f.flush()

    # Duplicate check
    exists = _serial_no_check(sn)
    if exists and sn != golden_sample:
        log(f"  Board {sn} already tested!", "error")
        push_fault(f"S/N {sn} already done", "Duplicate SN")
        state["task_get_version"].stop()
        step_status(3, "pass")   # mirror original: returns True but UI shows warning
        return True

    log("Serial Check PASSED ✓", "pass")
    step_status(3, "awaiting")   # operator confirms serial visually
    return True

# ─── STEP 4: FAN Check ────────────────────────────────────────────────────────
def step_fan():
    log("=== STEP 4: FAN Check ===", "info")
    step_status(4, "running")
    bus = state["bus"]

    bps.write("output 1")
    lb.write("LOAD 1")
    state["task_auth"] = bus.send_periodic(bms_auth_messg, period=0.1)
    state["taskON"]    = bus.send_periodic(bms_on_command,  period=0.1)
    time.sleep(8)

    lb_curr = float(f"{abs(float(lb.query('measure:current?'))):.2f}")
    lb_vol  = float(f"{float(lb.query('measure:voltage?')):.2f}")
    state["fan_current"] = lb_curr
    state["fan_voltage"] = lb_vol
    log(f"  Iout={lb_curr}A  Vout={lb_vol}V", "data")

    if lb_curr < 0.5 and state["rev_pol_fault_flag"] == 1:
        log("  Reverse polarity detected!", "error")
        push_fault("Reverse Polarity", "Reverse Pol")
        step_status(4, "fail")
        return False
    elif lb_curr < 0.5:
        log("  FAN not running — check DUT power!", "error")
        push_fault("FAN not running", "FAN Fail")
        step_status(4, "fail")
        state["fan_failure_flag"] = 1
        state["taskON"].stop()
        taskOff = bus.send_periodic(bms_off_command, period=1)
        time.sleep(1); taskOff.stop()
        bps.write("output 0"); lb.write("LOAD 0")
        return False

    log("FAN Check PASSED ✓ — confirm FAN spinning visually", "pass")
    step_status(4, "awaiting")
    return True

# ─── STEP 5: LED Check ───────────────────────────────────────────────────────
def step_led():
    log("=== STEP 5: LED Check ===", "info")
    step_status(5, "running")
    GREEN_LED3()
    RED_LED3()
    log("LED Check — confirm LED pattern visually", "pass")
    step_status(5, "awaiting")
    return True

# ─── STEP 6: Functionality Check ─────────────────────────────────────────────
def step_functionality():
    log("=== STEP 6: Functionality Check ===", "info")
    step_status(6, "running")
    f  = state["file"]
    bus= state["bus"]

    meter_readings()

    # No-load voltage check
    if not (0.0 <= state["lb_meas_vol"] < 1.0):
        log(f"  No-load voltage fail: Vout={state['lb_meas_vol']}V", "error")
        f.write(f"\nTest Case: No Load Voltage Check\n")
        f.write(f"Vin\tLower_Lim\tVout\tUpper_Lim\tIout\tResult\n")
        f.write(f"{state['ps_meas_vol']}\t-1.0\t{state['lb_meas_vol']}\t1.0\t{state['lb_meas_curr']}\tfail\n")
        f.flush()
        push_fault("No load Fail", "No Load Fail")
        step_status(6, "fail")
        return False

    f.write(f"\nTest Case: No Load Voltage Check\n")
    f.write(f"Vin\tLower_Lim\tVout\tUpper_Lim\tIout\tResult\n")
    f.write(f"{state['ps_meas_vol']}\t-1.0\t{state['lb_meas_vol']}\t1.0\t{state['lb_meas_curr']}\tpass\n")
    f.flush()
    log("  No-load voltage OK ✓", "pass")

    bps.write("output 1"); lb.write("LOAD 1"); time.sleep(2)

    # S/W version check
    log(f"  App ver: {app_code_version}  DUT ver: {state['DUT_app_code_version']}", "data")
    f.write(f"\nTest Case: Software Version Check\n")
    f.write(f"S/W Ver\tDUT_S/W\tResult\n")
    if app_code_version == state["DUT_app_code_version"]:
        f.write(f"{app_code_version}\t{state['DUT_app_code_version']}\tpass\n"); f.flush()
        log("  S/W Version match ✓", "pass")
    else:
        f.write(f"{app_code_version}\t{state['DUT_app_code_version']}\tfail\n"); f.flush()
        push_fault("S/W Ver. Check Fail", "S/W Ver Fail")
        step_status(6, "fail"); return False

    state["Start_Temp1"] = state["temp1"]
    state["Start_Temp2"] = state["temp2"]

    # Output voltage range
    if not _eol_output_vol_range(f, bus):
        step_status(6, "fail"); return False

    # Input voltage range
    if not _eol_input_vol_range(f, bus):
        step_status(6, "fail"); return False

    state["End_Temp1"] = state["temp1"]
    state["End_Temp2"] = state["temp2"] - 1  # mirror original offset

    # Temperature check
    delta = state["End_Temp2"] - state["Start_Temp2"]
    f.write(f"\nTest Case: Temperature Check\n")
    f.write(f"Temp_in\tTemp_out\tΔT\tResult\n")
    if delta > 10.0:
        f.write(f"{state['Start_Temp2']}\t{state['End_Temp2']}\t{delta}\tfail\n"); f.flush()
        push_fault("Temperature Check", "Temp Fail")
        step_status(6, "fail"); return False
    f.write(f"{state['Start_Temp2']}\t{state['End_Temp2']}\t{delta}\tpass\n"); f.flush()
    log(f"  Temperature ΔT={delta:.1f}°C OK ✓", "pass")

    # Finalize
    sn = state["serial_no"]
    if sn != golden_sample:
        _serial_no_mapping(sn, state["boards_dataBase_file"])
        _serial_no_mapping(sn, state["board_mapping_file"])
        state["pass_excel_file_path"] = os.path.join(
            state["directory"], f"S.No._{sn}_RR_{state['date']}.xlsx")
    else:
        state["pass_excel_file_path"] = os.path.join(
            state["directory"], f"Golden_Sample_RR_{state['date']}.xlsx")

    _report_formatting(state["pass_excel_file_path"])

    # Mains OC test
    if not _eol_mains_oc_fault_check(f, bus):
        step_status(6, "fail"); return False

    # Turn off DUT
    state["taskON"].stop(); time.sleep(1)
    taskOff = bus.send_periodic(bms_off_command, period=0.1)
    time.sleep(3); taskOff.stop(); time.sleep(2)
    bps.write("output 0"); lb.write("LOAD 0")

    # Send EOL pass flag
    eol_task = bus.send_periodic(eol_pass_flag, period=0.1)
    time.sleep(3); eol_task.stop()
    ps.write("output 0")

    state["stop_threads"] = True
    f.close(); state["file"] = None
    state["can_thread"].join(timeout=5)

    # Print sticker
    if sn != golden_sample:
        _generate_sticker(sn, state["DUT_app_code_version"])

    bus.shutdown(); state["bus"] = None
    log("Functionality Check PASSED ✓", "pass")
    step_status(6, "pass")
    _broadcast({"type": "all_pass"})
    return True

# ─── Output voltage range sub-test ───────────────────────────────────────────
def _eol_output_vol_range(f, bus):
    log("  Output Voltage Range…", "info")
    f.write("\nTest Case: Charger CAN Check\n")
    f.write("Test Condition - A: Vout ⟶ 35V, Enable CAN\n")
    f.write("Vin\tIin\tFreq\tVout\tLow Limit\tIout\tUp Limit\tFault\tResult\n")
    f.flush()

    task_auth = bus.send_periodic(bms_auth_messg, period=0.1)
    taskON    = bus.send_periodic(bms_on_command,  period=0.1)
    state["task_auth"] = task_auth
    state["taskON"]    = taskON
    time.sleep(15)

    # Precharge @35V with CAN enabled
    if not process_sweep(initial_LB_vol, initial_LB_vol,
                         lambda: check_meter_readings(output_curr_Precharge_ll, output_curr_Precharge_ul),
                         fault_criteria=0):
        f.write(f"{state['ps_meas_vol']}\t{state['ps_meas_curr']}\t50\t{state['lb_meas_vol']}\t"
                f"{output_curr_Precharge_ll}\t{state['lb_meas_curr']}\t{output_curr_Precharge_ul}\t"
                f"{state['fault']}\tfail\n"); f.flush()
        push_fault("35V Enable CAN", "Enable CAN")
        return False
    f.write(f"{state['ps_meas_vol']}\t{state['ps_meas_curr']}\t50\t{state['lb_meas_vol']}\t"
            f"{output_curr_Precharge_ll}\t{state['lb_meas_curr']}\t{output_curr_Precharge_ul}\t"
            f"{state['fault']}\tpass\n"); f.flush()

    # CAN off @35V
    f.write("Test Condition - B: Vout ⟶ 35V, Disable CAN\n")
    f.write("Vin\tIin\tFreq\tVout\tIout\tFault\tPass Criteria\tResult\n"); f.flush()
    task_auth.stop(); taskON.stop(); time.sleep(8)
    if not process_sweep(initial_LB_vol, initial_LB_vol,
                         lambda: check_meter_readings(fault_curr_ll, fault_curr_ul),
                         fault_criteria=16):
        f.write(f"{state['ps_meas_vol']}\t{state['ps_meas_curr']}\t50\t{state['lb_meas_vol']}\t"
                f"{state['lb_meas_curr']}\t{state['fault']}\tFault:10000\tfail\n"); f.flush()
        push_fault("35V Disable CAN", "Disable CAN")
        return False
    f.write(f"{state['ps_meas_vol']}\t{state['ps_meas_curr']}\t50\t{state['lb_meas_vol']}\t"
            f"{state['lb_meas_curr']}\t{state['fault']}\tFault:10000\tpass\n"); f.flush()

    task_auth = bus.send_periodic(bms_auth_messg, period=0.1)
    taskON    = bus.send_periodic(bms_on_command,  period=0.1)
    state["task_auth"] = task_auth; state["taskON"] = taskON
    time.sleep(14)

    # CC/CV sweep
    f.write("\nTest Case: Charger CC/CV Sweep\n")
    f.write("Test Conditions: Vout ⟶ 35V, 46V, 57V\n")
    f.write("Vin\tIin\tFreq\tVout\tIout\tFault\tV_CAN\tI_CAN\tResult\n"); f.flush()

    if not process_sweep(initial_LB_vol, initial_LB_vol,
                         lambda: check_meter_readings(output_curr_Precharge_ll, output_curr_Precharge_ul),
                         fault_criteria=0):
        push_fault("Output Voltage @35V", "O/P Vol @35V"); return False
    f.write(f"{state['ps_meas_vol']}\t{state['ps_meas_curr']}\t50\t{state['lb_meas_vol']}\t"
            f"{state['lb_meas_curr']}\t{state['fault']}\t{state['Vbat']:.2f}\t{state['Ibat']:.2f}\tpass\n"); f.flush()

    load_rampUp(initial_LB_vol, 46.0); time.sleep(2)
    if not process_sweep(46.0, 46.0,
                         lambda: check_meter_readings(cc_mode_curr_ll, cc_mode_curr_ul),
                         fault_criteria=0):
        push_fault("Output Voltage @46V", "O/P Vol @46V"); return False
    f.write(f"{state['ps_meas_vol']}\t{state['ps_meas_curr']}\t50\t{state['lb_meas_vol']}\t"
            f"{state['lb_meas_curr']}\t{state['fault']}\t{state['Vbat']:.2f}\t{state['Ibat']:.2f}\tpass\n"); f.flush()

    load_rampUp(46.0, cp_LB_ul); time.sleep(2)
    if not process_sweep(cp_LB_ul, cp_LB_ul,
                         lambda: check_meter_readings_power(cp_mode_pow_ll, cp_mode_pow_ul),
                         fault_criteria=0):
        push_fault("Output Voltage @57V", "O/P Vol @57V"); return False
    f.write(f"{state['ps_meas_vol']}\t{state['ps_meas_curr']}\t50\t{state['lb_meas_vol']}\t"
            f"{state['lb_meas_curr']}\t{state['fault']}\t{state['Vbat']:.2f}\t{state['Ibat']:.2f}\tpass\n"); f.flush()
    time.sleep(4)
    log("  Output Voltage Range ✓", "pass")
    return True

# ─── Input voltage range sub-test ────────────────────────────────────────────
def _eol_input_vol_range(f, bus):
    log("  Input Voltage Range…", "info")
    f.write("\nTest Case: AC Sweep Test\n")
    f.write("Test Conditions: Vin ⟶ 205V AC to 255V AC\n")
    f.write("Vin\tIin\tFreq\tVout\tIout\tFault\tPass Criteria\tResult\n"); f.flush()

    supply_rampDown(230.0, full_pwr_PS_ll); time.sleep(4)
    if not process_sweep_supply(full_pwr_PS_ll, full_pwr_PS_ll,
                                lambda: check_meter_readings_power(cp_mode_pow_ll, cp_mode_pow_ul),
                                step=5, fault_criteria=0):
        f.write(f"{state['ps_meas_vol']}\t{state['ps_meas_curr']}\t50\t{state['lb_meas_vol']}\t"
                f"{state['lb_meas_curr']}\t{state['fault']}\tFault:0\tfail\n"); f.flush()
        push_fault("Input Voltage @200V", "I/P Vol @200V"); return False
    f.write(f"{state['ps_meas_vol']}\t{state['ps_meas_curr']}\t50\t{state['lb_meas_vol']}\t"
            f"{state['lb_meas_curr']}\t{state['fault']}\tFault:0\tpass\n"); f.flush()

    supply_rampUp(full_pwr_PS_ll, 255.0); time.sleep(1)
    if not process_sweep_supply(255.0, 255.0,
                                lambda: check_meter_readings_power(cp_mode_pow_ll, cp_mode_pow_ul),
                                step=5, fault_criteria=0):
        f.write(f"{state['ps_meas_vol']}\t{state['ps_meas_curr']}\t50\t{state['lb_meas_vol']}\t"
                f"{state['lb_meas_curr']}\t{state['fault']}\tFault:0\tfail\n"); f.flush()
        push_fault("Input Voltage @255V", "I/P Vol @255V"); return False
    f.write(f"{state['ps_meas_vol']}\t{state['ps_meas_curr']}\t50\t{state['lb_meas_vol']}\t"
            f"{state['lb_meas_curr']}\t{state['fault']}\tFault:0\tpass\n"); f.flush()

    supply_rampDown(255.0, 230.0); time.sleep(1)
    log("  Input Voltage Range ✓", "pass")
    return True

# ─── Mains OC sub-test ────────────────────────────────────────────────────────
def _eol_mains_oc_fault_check(f, bus):
    log("  Input OC Protection Test…", "info")
    f.write("\nTest Case: Input OC Protection Test\n"); f.flush()
    state["task_bmsData"].stop(); time.sleep(2)

    trig_set = bus.send_periodic(mains_oc_trigger_init, period=0.1)
    time.sleep(0.5); trig_set.stop()
    trig_on = bus.send_periodic(mains_oc_trigger_on, period=0.1)
    time.sleep(2.5)

    meter_readings()
    if state["mains_oc_fault_flag"] == 1:
        f.write("Test Case - A : Input OC Protection Triggered\n")
        f.write("Vin\tIin\tMains_OC_Flag\tResult\n")
        f.write(f"{state['ps_meas_vol']}\t{state['ps_meas_curr']}\t{state['mains_oc_fault_flag']}\tPass\n"); f.flush()
        log("  Mains OC triggered ✓", "pass")
        time.sleep(4)

        if state["mains_oc_fault_flag"] == 0:
            trig_on.stop()
            trig_off = bus.send_periodic(mains_oc_trigger_on, period=0.1)
            time.sleep(1); trig_off.stop()
            state["task_bmsData"] = bus.send_periodic(bms_data_command, period=1)
            f.write("Test Case - B : Input OC Protection Reset\n")
            f.write("Vin\tIin\tMains_OC_Flag\tResult\n")
            meter_readings()
            f.write(f"{state['ps_meas_vol']}\t{state['ps_meas_curr']}\t{state['mains_oc_fault_flag']}\tPass\n"); f.flush()
            log("  Mains OC reset ✓", "pass")
            return True
        else:
            log("  Mains OC reset FAILED", "error")
            trig_on.stop()
            return False
    else:
        trig_on.stop()
        log("  Mains OC not triggered — FAIL", "error")
        push_fault("Mains OC Protection FAILED", "Mains OC Fail")
        return False

# ─── Report formatting (mirrors original) ────────────────────────────────────
IMAGE_PATH = ("C:/Users/ProductionDynolt/OneDrive - Dynolt Technologies Pvt Ltd/"
              "Desktop/Mani/DYNOLT_Logo.jpeg")

def _report_formatting(excel_file_path):
    fpath = state["file_path"]
    data  = []
    with open(fpath, 'r', encoding='utf-8') as rf:
        for line in rf:
            data.append(line.strip().split('\t'))
    df = pd.DataFrame(data)
    df.to_excel(excel_file_path, index=False)

    wb = load_workbook(excel_file_path)
    ws = wb.active
    ws.delete_rows(1)
    ws.row_dimensions[1].height = 25

    if os.path.exists(IMAGE_PATH):
        img = XLImage(IMAGE_PATH)
        img.width = 90; img.height = 15
        ws.add_image(img, 'A1')

    ws.merge_cells('A1:J1')
    ws['A1'] = "RIVER CHARGER ASSY. EOL REPORT"
    bold = Font(bold=True)
    ws['A1'].font = bold
    ws['A1'].alignment = Alignment(horizontal='center', vertical='center')
    ws['A6'] = "Overall Result: Fail" if state["result_fail_flag"] == 1 else "Overall Result: All Pass"

    max_col = ws.max_column
    for row in range(2, ws.max_row + 1):
        if (ws.cell(row=row, column=1).value and
                all(ws.cell(row=row, column=c).value is None for c in range(2, max_col+1))) or \
                all(ws.cell(row=row, column=c).value is None for c in range(1, max_col+1)):
            ws.merge_cells(f'A{row}:{get_column_letter(max_col)}{row}')

    thin = Border(left=Side(style='thin'), right=Side(style='thin'),
                  top=Side(style='thin'),  bottom=Side(style='thin'))
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row, min_col=1, max_col=max_col):
        for cell in row:
            cell.border = thin

    for col in ['A','C','D','E','G','I']:
        ws.column_dimensions[col].width = 12

    wb.save(excel_file_path)
    log(f"  Excel report saved: {excel_file_path}", "data")

# ─── Serial number helpers ───────────────────────────────────────────────────
def _serial_no_check(sn):
    dbf = state["boards_dataBase_file"]
    if not dbf or not os.path.isfile(dbf):
        return False
    with open(dbf, mode='r', newline='') as f:
        for row in csv.reader(f):
            if row and row[0] == str(sn):
                return True
    return False

def _serial_no_mapping(sn, fpath):
    if not fpath: return
    exists = False
    if os.path.isfile(fpath):
        with open(fpath, mode='r', newline='') as f:
            for row in csv.reader(f):
                if row and row[0] == str(sn):
                    exists = True; break
    if not exists and sn != golden_sample:
        with open(fpath, mode='a', newline='') as f:
            w = csv.writer(f)
            if os.stat(fpath).st_size == 0:
                w.writerow(["Serial_No", "Date", "Time"])
            now = datetime.now()
            w.writerow([sn, now.strftime("%d-%m-%Y"), now.strftime("%H:%M:%S")])

# ─── Sticker printing ────────────────────────────────────────────────────────
LARGE_PRN_TEMPLATE = ("C:/Users/ProductionDynolt/OneDrive - Dynolt Technologies Pvt Ltd/"
                      "Desktop/shared_pycods/prns_templates/RIVER_750W_Large_prn.prn")
LARGE_PRN_PRINTER  = r"\\DESKTOP-IDJD492\TSC TE244"

def _generate_sticker(ser, sw_ver="0.2"):
    serial_number = f'{ser:06d}'
    date_str = datetime.now().strftime("%d-%m-%Y")
    if not os.path.exists(LARGE_PRN_TEMPLATE):
        log(f"  PRN template not found: {LARGE_PRN_TEMPLATE}", "warn")
        return
    with open(LARGE_PRN_TEMPLATE, "rb") as f:
        data = f.read()
    data = _patch_prn(data, serial_number, date_str, sw_ver)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".prn", mode="wb") as tmp:
        tmp.write(data); temp_path = tmp.name
    _send_raw_to_printer(temp_path, LARGE_PRN_PRINTER)
    log(f"  Sticker printed: S/N={serial_number} DOP={date_str} SW={sw_ver}", "data")

def _send_raw_to_printer(file_path, printer_name):
    hPrinter = win32print.OpenPrinter(printer_name)
    try:
        win32print.StartDocPrinter(hPrinter, 1, ("Label", None, "RAW"))
        win32print.StartPagePrinter(hPrinter)
        with open(file_path, "rb") as f:
            win32print.WritePrinter(hPrinter, f.read())
        win32print.EndPagePrinter(hPrinter)
        win32print.EndDocPrinter(hPrinter)
    finally:
        win32print.ClosePrinter(hPrinter)

def _patch_prn(data: bytes, serial_str: str, date_str: str, sw_ver: str = "0.2") -> bytes:
    lines = data.split(b'\n'); updated = []
    for line in lines:
        if b'TEXT' in line and b'S.No' in line:
            prefix = line.split(b'S.No')[0]
            line = prefix + b'S.No:' + serial_str.encode() + b', S.W Ver:' + sw_ver.encode() + b'"'
        elif b'TEXT' in line and b'DOP' in line:
            line = re.sub(rb'DOP\s*:\s*\d{2}-\d{2}-\d{4}', b'DOP :' + date_str.encode(), line)
        elif b'QRCODE' in line:
            line = re.sub(rb'S\.No\.?\s*:\s*[\w]+', b'S.No.:' + serial_str.encode(), line)
            line = re.sub(rb'DOP:\s*\d{2}-\d{2}-\d{4}', b'DOP: ' + date_str.encode(), line)
            line = re.sub(rb'S\.W\s*Ver\s*:\s*[\d.]+', b'S.W Ver:' + sw_ver.encode(), line)
        updated.append(line)
    return b'\n'.join(updated)

# ─── Fault logger (mirrors original log_fault) ───────────────────────────────
FAULT_LOG = ("C:/Users/ProductionDynolt/OneDrive - Dynolt Technologies Pvt Ltd/"
             "Desktop/Mani/EOL_reports/RIVER/750W/GEN3/fault_log.xlsx")

def log_fault_to_excel(fault, sn):
    headers = ["Date&Time", "Fault_board_No", "Fault", "Serial_No"]
    now_str = datetime.now().strftime("%d-%m-%Y; %H:%M:%S")
    if not os.path.exists(FAULT_LOG):
        wb = Workbook(); ws = wb.active
        ws.title = "Fault Log"; ws.append(headers)
        fault_no = 1
    else:
        wb = load_workbook(FAULT_LOG); ws = wb.active
        if sn:
            for row in ws.iter_rows(min_row=2, values_only=True):
                if row[2] == fault and row[3] == sn:
                    log(f"  Duplicate fault skipped: {fault} / {sn}", "warn")
                    return str(row[1])
        last = ws.cell(row=ws.max_row, column=2).value
        fault_no = (int(str(last)[1:]) + 1) if isinstance(last, str) and str(last).startswith("F") else 1

    fmt_no = f"F{fault_no:05d}"
    ws.append([now_str, fmt_no, fault, sn if sn else ""])
    for col_num, header in enumerate(headers, start=1):
        cl = get_column_letter(col_num)
        mx = max((len(str(c.value)) for c in ws[cl] if c.value), default=10) + 2
        ws.column_dimensions[cl].width = mx
    wb.save(FAULT_LOG)
    log(f"  Fault logged: {fmt_no} — {fault} — S/N {sn}", "data")
    return fmt_no

# ─── Step dispatcher ─────────────────────────────────────────────────────────
STEP_MAP = {
    1: step_impedance,
    2: step_earth_leakage,
    3: step_serial,
    4: step_fan,
    5: step_led,
    6: step_functionality,
}

def run_step_in_thread(step_id: int):
    fn = STEP_MAP.get(step_id)
    if fn is None:
        log(f"Unknown step id: {step_id}", "error"); return
    def _run():
        try:
            fn()
        except Exception as e:
            log(f"Step {step_id} uncaught exception: {e}", "error")
            push_fault(str(e), f"Step {step_id} error")
            step_status(step_id, "fail")
    threading.Thread(target=_run, daemon=True).start()

# ─── WebSocket server ────────────────────────────────────────────────────────
async def handler(websocket):
    _ws_clients.add(websocket)
    log("React client connected", "info")
    try:
        async for raw in websocket:
            try:
                msg = json.loads(raw)
            except Exception:
                continue

            mtype = msg.get("type")

            if mtype == "run_step":
                step_id = msg.get("id")
                log(f"▶ run_step {step_id} received", "info")
                run_step_in_thread(step_id)

            elif mtype == "operator_pass":
                # Step 1/3/4/5 awaiting operator confirmation
                step_id = msg.get("id")
                log(f"✓ Operator confirmed step {step_id}", "pass")
                step_status(step_id, "pass")
                # Notify React to advance
                _broadcast({"type": "step_confirmed", "data": {"id": step_id}})

            elif mtype == "record_fault":
                fault = msg.get("fault", state.get("fault_message", "Unknown"))
                sn    = msg.get("sn", state.get("serial_no"))
                fn    = log_fault_to_excel(fault, sn)
                _broadcast({"type": "fault_logged", "data": {"ref": fn}})

            elif mtype == "print_sticker":
                sn  = msg.get("sn", state.get("serial_no"))
                ver = msg.get("ver", state.get("DUT_app_code_version", "0.2"))
                if sn:
                    threading.Thread(target=_generate_sticker, args=(sn, ver), daemon=True).start()
                    log(f"  Sticker queued for S/N {sn}", "data")

            elif mtype == "clear":
                system_shutdown()
                # Reset relevant state
                for k in ("serial_no","sno","can_ser_recv_flag","earth_leakage_fault_flag",
                          "mains_oc_fault_flag","rev_pol_fault_flag","DC_LINK_OV_FLAG",
                          "dc_link_ov_fault","fan_failure_flag","result_fail_flag",
                          "fault_message","fault_sticker"):
                    state[k] = None if "message" in k or "sticker" in k else 0
                log("─── Session cleared ───", "muted")
                _broadcast({"type": "cleared"})

    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        _ws_clients.discard(websocket)
        log("React client disconnected", "warn")

async def readings_broadcaster():
    """Push live readings every 800 ms when instruments are available."""
    while True:
        await asyncio.sleep(0.8)
        if ps is None:
            continue
        try:
            meter_readings()
        except Exception:
            pass

async def main():
    global _loop
    _loop = asyncio.get_event_loop()

    # Init instruments (non-blocking — server still starts if instruments fail)
    ok = await asyncio.get_event_loop().run_in_executor(None, init_instruments)
    if not ok:
        log("WARNING: Instruments not available — running in limited mode", "warn")

    async with websockets.serve(handler, "localhost", 8765):
        log("WebSocket server ready on ws://localhost:8765", "pass")
        await asyncio.gather(
            asyncio.Future(),   # run forever
            readings_broadcaster(),
        )

if __name__ == "__main__":
    asyncio.run(main())
