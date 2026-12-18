import math
from typing import Any

UNIT_1_APRM_TO_RECIRC_TABLE = {
    0: 0, 10: 27, 20: 28, 30: 28, 40: 36, 50: 43,
    60: 60, 70: 78, 80: 83, 90: 88, 100: 96, 110: 100,
}

UNIT_2_APRM_TO_RECIRC_TABLE = {
    0: 0, 10: 27, 20: 28, 30: 28, 40: 30, 50: 33,
    60: 42, 70: 68, 80: 75, 90: 79, 100: 86, 110: 90,
}


def get_recirc_pump_speed(aprm: float, unit: int = 1) -> float:
    table = UNIT_2_APRM_TO_RECIRC_TABLE if unit == 2 else UNIT_1_APRM_TO_RECIRC_TABLE
    keys = sorted(table.keys())
    if aprm <= keys[0]:
        return float(table[keys[0]])
    if aprm >= keys[-1]:
        return float(table[keys[-1]])
    for i in range(len(keys) - 1):
        k0, k1 = keys[i], keys[i + 1]
        if k0 <= aprm <= k1:
            t = (aprm - k0) / (k1 - k0)
            return float(table[k0] + t * (table[k1] - table[k0]))
    return float(table[keys[-1]])

def extract_unit_recirc_history(snapshots: Any, unit_num: int) -> list[tuple[float, float]]:
    if not isinstance(snapshots, dict):
        return []
    unit_key = "Unit2" if unit_num == 2 else "Unit1"
    points: list[tuple[float, float]] = []
    for ts in sorted(k for k in snapshots.keys() if not str(k).startswith("_")):
        snap = snapshots.get(ts)
        if not isinstance(snap, dict):
            continue
        u = snap.get(unit_key)
        if not isinstance(u, dict) or u.get("SCRAM"):
            continue
        try:
            aprm = float(u.get("APRM"))  # pyright: ignore[reportArgumentType]
            r1 = float(u.get("Recirc1"))  # pyright: ignore[reportArgumentType]
            r2 = float(u.get("Recirc2"))  # pyright: ignore[reportArgumentType]
        except (TypeError, ValueError):
            continue
        if aprm > 5.0 and r1 >= 10.0 and r2 >= 10.0:
            points.append((aprm, (r1 + r2) / 2.0))
    return points

def estimate_recirc_pump_speed(
    target_aprm: float,
    unit: int = 1,
    current_aprm: float | None = None,
    current_recirc: float | None = None,
    snapshots: list[tuple[float, float]] | None = None,
) -> float:
    base_target = get_recirc_pump_speed(target_aprm, unit)
    if (
        current_aprm is not None
        and current_recirc is not None
        and current_aprm > 5.0
        and current_recirc >= 10.0
    ):
        delta = base_target - get_recirc_pump_speed(current_aprm, unit)
        return max(0.0, min(100.0, float(current_recirc) + delta))

    if snapshots:
        for ha, hr in reversed(snapshots):
            if ha > 5.0 and hr >= 10.0:
                delta = base_target - get_recirc_pump_speed(ha, unit)
                return max(0.0, min(100.0, float(hr) + delta))

    return base_target


def estimate_next_recirc_for_unit(
    unit_state: Any,
    unit_num: int,
    next_demand: float | None = None,
    snapshots: Any = None,
) -> float | None:
    u = unit_state if isinstance(unit_state, dict) else {}
    target_demand = next_demand
    if target_demand is None:
        nd_keys = ("NextDemandU1", "Next Demand", "next_demand") if unit_num == 1 else ("NextDemandU2", "Next Demand", "next_demand")
        d_keys = ("DemandU1", "Demand", "demand") if unit_num == 1 else ("DemandU2", "Demand", "demand")
        for k in nd_keys + d_keys:
            val = u.get(k)
            if val is not None:
                try:
                    num = float(val)
                    if num >= 0:
                        target_demand = num
                        break
                except (TypeError, ValueError):
                    continue
    if target_demand is None or target_demand < 0:
        return None

    cur_aprm: float | None = None
    cur_recirc: float | None = None
    try:
        if u.get("APRM") is not None:
            cur_aprm = float(u["APRM"])
        if u.get("Recirc1") is not None and u.get("Recirc2") is not None:
            cur_recirc = (float(u["Recirc1"]) + float(u["Recirc2"])) / 2.0
    except (TypeError, ValueError):
        cur_aprm = None
        cur_recirc = None

    hist = extract_unit_recirc_history(snapshots, unit_num) if snapshots else None
    calc = ReactorCalculator(unit=unit_num)
    solved_thermal = calc.calc_thermal(
        target_demand,
        current_aprm=cur_aprm,
        current_recirc=cur_recirc,
        snapshots=hist,
    )
    est = estimate_recirc_pump_speed(
        solved_thermal,
        unit=unit_num,
        current_aprm=cur_aprm,
        current_recirc=cur_recirc,
        snapshots=hist,
    )
    return round(est, 1)


# =========================================================================
# REGRESSION MODEL EQUATIONS
# Unit 1: Quadratic (y = a*x^2 + b*x + c)
# Unit 2: Cubic (y = a*x^3 + b*x^2 + c*x + d)
# Parameter x = Core RTP / APRM (%) for all models except OCV & MCV,
# which use x = individual FWP pump speed (%) in 0..100%.
# =========================================================================

UNIT_1_REGRESSION_MODELS: dict[str, dict[str, Any]] = {
    "FWF": {
        "name": "Feedwater Flow",
        "unit": "kg/s",
        "type": "quadratic",
        "a": 0.005886446886,
        "b": 13.73489499,
        "c": 105.928083,
        "equation": "y = 0.0059x^2 + 13.7349x + 105.9281",
    },
    "TCV": {
        "name": "Turbine Control Valve",
        "unit": "%",
        "type": "quadratic",
        "a": -0.00118974359,
        "b": 0.935565812,
        "c": 5.905726496,
        "equation": "y = -0.0012x^2 + 0.9356x + 5.9057",
    },
    "CRP": {
        "name": "Condenser Recirculation Pump",
        "unit": "%",
        "type": "quadratic",
        "a": -8.805860806e-05,
        "b": 0.7933676679,
        "c": 6.818485958,
        "equation": "y = -0.0001x^2 + 0.7934x + 6.8185",
    },
    "DIO Intake": {
        "name": "Deaerator Intake",
        "unit": "%",
        "type": "quadratic",
        "a": 0.006874236874,
        "b": -1.526903541,
        "c": 98.06593407,
        "equation": "y = 0.0069x^2 - 1.5269x + 98.0659",
    },
    "DIO Output": {
        "name": "Deaerator Output",
        "unit": "%",
        "type": "quadratic",
        "a": -0.0017997558,
        "b": -0.03670573871,
        "c": 75.81684982,
        "equation": "y = -0.0018x^2 - 0.0367x + 75.8168",
    },
    "TGL": {
        "name": "Turbine Generator Load",
        "unit": "MWe",
        "type": "quadratic",
        "a": 0.005396825397,
        "b": 12.99801221,
        "c": -135.3540904,
        "equation": "y = 0.0054x^2 + 12.9980x - 135.3541",
    },
}

UNIT_2_REGRESSION_MODELS: dict[str, dict[str, Any]] = {
    "FWF": {
        "name": "Feedwater Flow",
        "unit": "kg/s",
        "type": "cubic",
        "a": 0.0005007109276,
        "b": -0.06112934297,
        "c": 15.90900097,
        "d": 101.8426385,
        "equation": "y = 0.0005x^3 - 0.0611x^2 + 15.9090x + 101.8426",
    },
    "TCV": {
        "name": "Turbine Control Valve",
        "unit": "%",
        "type": "cubic",
        "a": 2.430913886e-05,
        "b": -0.004585483316,
        "c": 1.061906891,
        "d": 5.638046096,
        "equation": "y = 0.0000x^3 - 0.0046x^2 + 1.0619x + 5.6380",
    },
    "CRP": {
        "name": "Condenser Recirculation Pump",
        "unit": "%",
        "type": "cubic",
        "a": 2.346061232e-05,
        "b": -0.002704334365,
        "c": 0.8839516684,
        "d": 6.755985552,
        "equation": "y = 0.0000x^3 - 0.0027x^2 + 0.8840x + 6.7560",
    },
    "SJAE": {
        "name": "Steam Jet Air Ejector",
        "unit": "%",
        "type": "cubic",
        "a": 0.0001049535604,
        "b": -0.01745717234,
        "c": 1.393526832,
        "d": 6.779514964,
        "equation": "y = 0.0001x^3 - 0.0175x^2 + 1.3935x + 6.7795",
    },
    "DIO Intake": {
        "name": "Deaerator Intake",
        "unit": "%",
        "type": "cubic",
        "a": -0.0001064098154,
        "b": 0.02439800482,
        "c": -2.229598097,
        "d": 100.9217406,
        "equation": "y = -0.0001x^3 + 0.0244x^2 - 2.2296x + 100.9217",
    },
    "DIO Output": {
        "name": "Deaerator Output",
        "unit": "%",
        "type": "cubic",
        "a": -2.006650613e-05,
        "b": 0.002555899553,
        "c": -0.3398320147,
        "d": 82.51410389,
        "equation": "y = 0.0000x^3 + 0.0026x^2 - 0.3398x + 82.5141",
    },
    "TGL": {
        "name": "Turbine Generator Load",
        "unit": "MWe",
        "type": "cubic",
        "a": -1.031991744e-06,
        "b": 0.005510835913,
        "c": 12.99032508,
        "d": -135.0562436,
        "equation": "y = 0.0000x^3 + 0.0055x^2 + 12.9903x - 135.0562",
    },
    "MSS": {
        "name": "Main Steam Sealing",
        "unit": "%",
        "type": "cubic",
        "a": 3.8791423e-05,
        "b": -0.008498280014,
        "c": 1.302672285,
        "d": -0.2261437908,
        "equation": "y = 0.0000x^3 - 0.0085x^2 + 1.3027x - 0.2261",
    },
    "OCL": {
        "name": "Oil Cooling",
        "unit": "%",
        "type": "cubic",
        "a": 9.618163055e-05,
        "b": -0.01448090815,
        "c": 1.675139319,
        "d": -31.64262126,
        "equation": "y = 0.0001x^3 - 0.0145x^2 + 1.6751x - 31.6426",
    },
    "OCV": {
        "name": "Oil Cooler Valve",
        "unit": "%",
        "type": "cubic",
        "a": -1.01010101e-05,
        "b": 0.001333333333,
        "c": 0.8385858586,
        "d": -13.44,
        "equation": "y = 0.0000x^3 + 0.0013x^2 + 0.8386x - 13.4400",
    },
    "MCV": {
        "name": "Motor Coolant Valve",
        "unit": "%",
        "type": "cubic",
        "a": -2.136752137e-06,
        "b": 0.0002162004662,
        "c": 0.8029817405,
        "d": -2.17,
        "equation": "y = 0.0000x^3 + 0.0002x^2 + 0.8030x - 2.1700",
    },
}


def evaluate_regression_model(model: dict[str, Any], x: float) -> float:
    m_type = model.get("type", "quadratic")
    if m_type == "cubic":
        a = float(model.get("a", 0.0))
        b = float(model.get("b", 0.0))
        c = float(model.get("c", 0.0))
        d = float(model.get("d", 0.0))
        return (a * (x ** 3)) + (b * (x ** 2)) + (c * x) + d
    else:
        a = float(model.get("a", 0.0))
        b = float(model.get("b", 0.0))
        c = float(model.get("c", 0.0))
        return (a * (x ** 2)) + (b * x) + c


def calculate_fwp_valves(fwp_speed_percent: float) -> dict[str, dict[str, Any]]:
    speed = max(0.0, min(100.0, float(fwp_speed_percent)))
    results: dict[str, dict[str, Any]] = {}
    for param_key in ("OCV", "MCV"):
        model_info = UNIT_2_REGRESSION_MODELS.get(param_key)
        if not model_info:
            continue
        val = 0.0 if speed <= 0.1 else max(0.0, min(100.0, evaluate_regression_model(model_info, speed)))
        results[param_key] = {
            "name": model_info.get("name", param_key),
            "unit": model_info.get("unit", ""),
            "value": round(val, 4),
            "display": f"{val:.2f}",
            "equation": model_info.get("equation", ""),
            "model_type": model_info.get("type", "cubic"),
        }
    return results


def calculate_regression_parameters(
    unit: int,
    rtp: float,
    fwp_speed: float | None = None,
) -> dict[str, Any]:
    selected_unit = 2 if int(unit) == 2 else 1
    models = UNIT_2_REGRESSION_MODELS if selected_unit == 2 else UNIT_1_REGRESSION_MODELS

    resolved_fwp_speed = fwp_speed
    if selected_unit == 2 and resolved_fwp_speed is None:
        fwf_model = models.get("FWF")
        if fwf_model:
            total_pct = max(0.0, evaluate_regression_model(fwf_model, rtp)) / 10.0
            resolved_fwp_speed = total_pct if total_pct <= 100.0 else total_pct / 2.0
            resolved_fwp_speed = max(0.0, min(100.0, resolved_fwp_speed))
        else:
            resolved_fwp_speed = max(0.0, min(100.0, float(rtp)))

    results: dict[str, Any] = {}
    for param_key, model_info in models.items():
        if selected_unit == 2 and param_key in ("OCV", "MCV"):
            spd = max(0.0, min(100.0, float(resolved_fwp_speed or 0.0)))
            val = 0.0 if spd <= 0.1 else max(0.0, min(100.0, evaluate_regression_model(model_info, spd)))
        else:
            val = evaluate_regression_model(model_info, rtp)
        results[param_key] = {
            "name": model_info.get("name", param_key),
            "unit": model_info.get("unit", ""),
            "value": round(val, 4),
            "display": f"{val:.2f}",
            "equation": model_info.get("equation", ""),
            "model_type": model_info.get("type", "quadratic"),
        }
    return results


class UsageCalculator:
    def __init__(self, unit: int):
        self.unit = unit
        if unit == 1:
            self.feedwater_usage = 0.014
            self.condenser_usage = 0.014
            self.condenser_circ_usage = 6.5
            self.recirculation_usage = 0.028
        else:
            self.feedwater_usage = 0.014
            self.condenser_usage = 3.5
            self.condenser_circ_usage = 6.5
            self.recirculation_usage = 0.01
            self.tower_makeup_usage = 0.5

    def calculate_usage(
        self,
        feedwater_flow: float,
        aprm: float,
        override_speed: float | None = None,
        current_aprm: float | None = None,
        current_recirc: float | None = None,
        snapshots: list[tuple[float, float]] | None = None,
    ) -> float:
        feedwater_usage = self.feedwater_usage * feedwater_flow
        condenser_usage = self.condenser_usage if self.unit == 2 else self.condenser_usage * feedwater_flow
        speed = (
            override_speed
            if override_speed is not None
            else estimate_recirc_pump_speed(
                aprm,
                self.unit,
                current_aprm=current_aprm,
                current_recirc=current_recirc,
                snapshots=snapshots,
            )
        )
        recirculation_usage = self.recirculation_usage * speed * 10
        const_usage = (self.condenser_circ_usage * 2) + (self.tower_makeup_usage if self.unit == 2 else 0)
        total = feedwater_usage + condenser_usage + const_usage + recirculation_usage
        return round(total, 4)

class ReactorCalculator:
    def __init__(self, unit: int = 1, usage: float = 61.32):
        self.selected_unit = 1 if unit != 2 else 2
        self.usage = usage
        self.usage_calc1 = UsageCalculator(1)
        self.usage_calc2 = UsageCalculator(2)
        self.recirc_override: float | None = None
        self.models = UNIT_2_REGRESSION_MODELS if self.selected_unit == 2 else UNIT_1_REGRESSION_MODELS

    def calc_flow(self, thermal: float) -> float:
        model = self.models.get("FWF")
        if model:
            return max(0.0, evaluate_regression_model(model, thermal))
        return 0.0

    def calc_gen_load(self, thermal: float) -> float:
        model = self.models.get("TGL")
        if model:
            return max(0.0, evaluate_regression_model(model, thermal))
        return 0.0

    def calc_param(self, param_key: str, thermal: float) -> float:
        model = self.models.get(param_key)
        if model:
            return evaluate_regression_model(model, thermal)
        return 0.0

    def _solve_thermal_from_load(self, target_gross: float) -> float:
        if target_gross <= 0:
            return 0.0
        model = self.models.get("TGL")
        if not model:
            return 0.0

        m_type = model.get("type", "quadratic")
        if m_type == "cubic":
            a = float(model.get("a", 0.0))
            b = float(model.get("b", 0.0))
            c = float(model.get("c", 0.0))
            d = float(model.get("d", 0.0))
            x = max(0.0, (target_gross - d) / c if c != 0 else 0.0)
            for _ in range(8):
                fx = (a * (x ** 3)) + (b * (x ** 2)) + (c * x) + d - target_gross
                fpx = (3 * a * (x ** 2)) + (2 * b * x) + c
                if fpx == 0:
                    break
                x = max(0.0, x - (fx / fpx))
            return x
        else:
            a = float(model.get("a", 0.0))
            b = float(model.get("b", 0.0))
            c = float(model.get("c", 0.0))
            inner = (b ** 2) - 4 * a * (c - target_gross)
            if inner < 0:
                return 0.0
            return max(0.0, (-b + math.sqrt(inner)) / (2 * a))

    def calc_thermal(
        self,
        demand: float,
        current_aprm: float | None = None,
        current_recirc: float | None = None,
        snapshots: list[tuple[float, float]] | None = None,
    ) -> float:
        current_usage = self.usage
        thermal = 0.0
        for _ in range(5):
            target_gross = demand + current_usage
            thermal = self._solve_thermal_from_load(target_gross)
            flow = self.calc_flow(thermal)
            u_calc = self.usage_calc1 if self.selected_unit == 1 else self.usage_calc2
            current_usage = u_calc.calculate_usage(
                flow,
                thermal,
                override_speed=self.recirc_override,
                current_aprm=current_aprm,
                current_recirc=current_recirc,
                snapshots=snapshots,
            )

        self.usage = current_usage
        return thermal


def calculate_reactor_metrics(
    unit: int = 1,
    demand: float | None = None,
    thermal: float | None = None,
    recirc_override: float | None = None,
    current_aprm: float | None = None,
    current_recirc: float | None = None,
    snapshots: list[tuple[float, float]] | None = None,
) -> dict[str, Any]:
    """
    Computes reactor operational metrics for Unit 1 or Unit 2.
    Accepts generator demand setpoint (MWe) or APRM/RTP (%).
    """
    selected_unit = 2 if int(unit) == 2 else 1
    calc = ReactorCalculator(unit=selected_unit)

    override_val: float | None = None
    if recirc_override is not None:
        try:
            override_val = max(0.0, min(100.0, float(recirc_override)))
            calc.recirc_override = override_val
        except (ValueError, TypeError):
            override_val = None

    if demand is None and thermal is None:
        raise ValueError("Either 'demand' (MWe) or 'thermal' / 'aprm' / 'rtp' (%) must be provided.")

    if demand is not None:
        demand_val = max(0.0, float(demand))
        solved_thermal = calc.calc_thermal(
            demand_val,
            current_aprm=current_aprm,
            current_recirc=current_recirc,
            snapshots=snapshots,
        )
        flow = calc.calc_flow(solved_thermal)
        gen_load = calc.calc_gen_load(solved_thermal)
        usage = calc.usage
        net_output = max(0.0, gen_load - usage)
    else:
        assert thermal is not None
        thermal_val = max(0.0, min(250.0, float(thermal)))
        solved_thermal = thermal_val
        flow = calc.calc_flow(thermal_val)
        gen_load = calc.calc_gen_load(thermal_val)
        u_calc = calc.usage_calc1 if selected_unit == 1 else calc.usage_calc2
        calc.usage = u_calc.calculate_usage(
            flow,
            thermal_val,
            override_speed=override_val,
            current_aprm=current_aprm,
            current_recirc=current_recirc,
            snapshots=snapshots,
        )
        usage = calc.usage
        net_output = max(0.0, gen_load - usage)
        demand_val = net_output

    speed = (
        override_val
        if override_val is not None
        else estimate_recirc_pump_speed(
            solved_thermal,
            selected_unit,
            current_aprm=current_aprm,
            current_recirc=current_recirc,
            snapshots=snapshots,
        )
    )
    scram_limit = 108.0
    scram_risk = solved_thermal > scram_limit

    regression_params = calculate_regression_parameters(selected_unit, solved_thermal)
    simplified_params = {k: v["value"] for k, v in regression_params.items()}

    return {
        "unit": selected_unit,
        "demand_mwe": round(demand_val, 2),
        "thermal_percent": round(solved_thermal, 3),
        "rtp_percent": round(solved_thermal, 3),
        "aprm_percent": round(solved_thermal, 3),
        "flow_kg_s": round(flow, 2),
        "gen_load_mwe": round(gen_load, 2),
        "station_usage_mwe": round(usage, 2),
        "net_output_mwe": round(net_output, 2),
        "recirc_pump_speed": round(speed, 1),
        "estimated_next_recirc": round(speed, 1),
        "is_recirc_overridden": override_val is not None,
        "scram_risk": scram_risk,
        "scram_limit_percent": scram_limit,
        "parameters": simplified_params,
        "regression_parameters": regression_params,
    }