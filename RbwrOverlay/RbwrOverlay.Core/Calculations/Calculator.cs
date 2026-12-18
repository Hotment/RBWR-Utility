using System.Globalization;
using System.Text.RegularExpressions;

namespace RbwrOverlay.Core.Calculations;

public enum FwpSplitMode
{
    Auto,
    Equal,
    LeadLag,
    Manual,
    Config
}

public sealed record FwpRangeRule(
    double MaxFlowKgS,
    double? FixedFwp1Percent,
    double? FixedFwp2Percent);

public sealed record RegressionModel(
    string Key,
    string Name,
    string Unit,
    string Type,
    double A,
    double B,
    double C,
    double D,
    string Equation);

public class Calculator
{
    public const string RegressionModelsSource = """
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
""";

    private static readonly Regex EntryRegex = new(
        "\"(?<key>[^\"]+)\"\\s*:\\s*\\{(?<body>[^}]*)\\}",
        RegexOptions.Compiled | RegexOptions.Singleline);

    private static readonly Regex StringFieldRegex = new(
        "\"(?<field>[^\"]+)\"\\s*:\\s*\"(?<val>[^\"]*)\"",
        RegexOptions.Compiled);

    private static readonly Regex NumberFieldRegex = new(
        "\"(?<field>[abcd])\"\\s*:\\s*(?<val>[-+]?\\d+(?:\\.\\d+)?(?:[eE][-+]?\\d+)?)",
        RegexOptions.Compiled);

    public static IReadOnlyDictionary<string, RegressionModel> DefaultUnit1Models { get; }
    public static IReadOnlyDictionary<string, RegressionModel> DefaultUnit2Models { get; }

    static Calculator()
    {
        var (u1, u2) = ParseRegressionModels(RegressionModelsSource);
        DefaultUnit1Models = u1;
        DefaultUnit2Models = u2;
    }

    public static (Dictionary<string, RegressionModel> Unit1, Dictionary<string, RegressionModel> Unit2) ParseRegressionModels(string source)
    {
        var u1 = new Dictionary<string, RegressionModel>(StringComparer.OrdinalIgnoreCase);
        var u2 = new Dictionary<string, RegressionModel>(StringComparer.OrdinalIgnoreCase);

        if (string.IsNullOrWhiteSpace(source))
        {
            return (u1, u2);
        }

        int u1Idx = source.IndexOf("UNIT_1_REGRESSION_MODELS", StringComparison.Ordinal);
        int u2Idx = source.IndexOf("UNIT_2_REGRESSION_MODELS", StringComparison.Ordinal);

        if (u1Idx >= 0 && u2Idx > u1Idx)
        {
            ParseSection(source.Substring(u1Idx, u2Idx - u1Idx), u1);
            ParseSection(source.Substring(u2Idx), u2);
        }
        else if (u1Idx >= 0)
        {
            ParseSection(source.Substring(u1Idx), u1);
        }
        else if (u2Idx >= 0)
        {
            ParseSection(source.Substring(u2Idx), u2);
        }

        return (u1, u2);
    }

    private static void ParseSection(string sectionText, Dictionary<string, RegressionModel> target)
    {
        foreach (Match match in EntryRegex.Matches(sectionText))
        {
            string key = match.Groups["key"].Value;
            string body = match.Groups["body"].Value;

            string name = key;
            string unit = string.Empty;
            string type = "quadratic";
            string equation = string.Empty;

            foreach (Match sm in StringFieldRegex.Matches(body))
            {
                string field = sm.Groups["field"].Value;
                string val = sm.Groups["val"].Value;
                switch (field)
                {
                    case "name": name = val; break;
                    case "unit": unit = val; break;
                    case "type": type = val; break;
                    case "equation": equation = val; break;
                }
            }

            double a = 0.0, b = 0.0, c = 0.0, d = 0.0;
            foreach (Match nm in NumberFieldRegex.Matches(body))
            {
                string field = nm.Groups["field"].Value;
                if (double.TryParse(nm.Groups["val"].Value, NumberStyles.Float, CultureInfo.InvariantCulture, out double num))
                {
                    switch (field)
                    {
                        case "a": a = num; break;
                        case "b": b = num; break;
                        case "c": c = num; break;
                        case "d": d = num; break;
                    }
                }
            }

            target[key] = new RegressionModel(key, name, unit, type, a, b, c, d, equation);
        }
    }

    public static double EvaluateRegressionModel(RegressionModel model, double x)
    {
        if (string.Equals(model.Type, "cubic", StringComparison.OrdinalIgnoreCase))
        {
            double x2 = x * x;
            double x3 = x2 * x;
            return (model.A * x3) + (model.B * x2) + (model.C * x) + model.D;
        }
        else
        {
            return (model.A * x * x) + (model.B * x) + model.C;
        }
    }

    public double Usage { get; set; }
    public int SelectedUnit { get; set; } = 1;
    public double? RecircOverride { get; set; }
    public double? LiveAprm { get; set; }
    public double? LiveRecirc { get; set; }
    public double? EstimatedNextRecirc { get; set; }

    public UsageCalculator UsageCalc1 { get; }
    public UsageCalculator UsageCalc2 { get; }

    public IReadOnlyDictionary<string, RegressionModel> Unit1Models { get; private set; } = DefaultUnit1Models;
    public IReadOnlyDictionary<string, RegressionModel> Unit2Models { get; private set; } = DefaultUnit2Models;

    public IReadOnlyDictionary<string, RegressionModel> ActiveModels =>
        SelectedUnit == 1 ? Unit1Models : Unit2Models;

    public Calculator(double usage = 61.32)
    {
        Usage = usage;
        UsageCalc1 = new UsageCalculator(1);
        UsageCalc2 = new UsageCalculator(2);
    }

    public void LoadRegressionModels(string pythonModelsSource)
    {
        var (u1, u2) = ParseRegressionModels(pythonModelsSource);
        if (u1.Count > 0) Unit1Models = u1;
        if (u2.Count > 0) Unit2Models = u2;
    }

    public void SetUsage(string valStr)
    {
        if (double.TryParse(valStr, NumberStyles.Any, CultureInfo.InvariantCulture, out double val))
        {
            Usage = val < 0 ? 0.0 : val;
        }
        else
        {
            Usage = 61.32;
        }
    }

    public double CalcParam(string paramKey, double thermal)
    {
        if (ActiveModels.TryGetValue(paramKey, out var model))
        {
            return EvaluateRegressionModel(model, thermal);
        }
        if (Unit2Models.TryGetValue(paramKey, out var fallbackModel))
        {
            return EvaluateRegressionModel(fallbackModel, thermal);
        }
        return 0.0;
    }

    public double CalcFlow(double thermal)
    {
        if (ActiveModels.TryGetValue("FWF", out var model))
        {
            return Math.Max(0.0, EvaluateRegressionModel(model, thermal));
        }
        return 0.0;
    }

    public double CalcGenLoad(double thermal)
    {
        if (ActiveModels.TryGetValue("TGL", out var model))
        {
            return Math.Max(0.0, EvaluateRegressionModel(model, thermal));
        }
        return 0.0;
    }

    public double CalcMss(double thermal)
    {
        return CalcParam("MSS", thermal);
    }

    public double CalcOcl(double thermal)
    {
        return CalcParam("OCL", thermal);
    }

    public double CalcDeaeratorInletValve(double thermal)
    {
        return Math.Clamp(CalcParam("DIO Intake", thermal), 0.0, 100.0);
    }

    public double CalcTurbineControlValve(double thermal)
    {
        return Math.Clamp(CalcParam("TCV", thermal), 0.0, 100.0);
    }

    public double CalcOcv(double fwpSpeedPercent)
    {
        if (fwpSpeedPercent <= 0.1) return 0.0;
        if (!Unit2Models.TryGetValue("OCV", out var model)) return 0.0;
        double speed = Math.Clamp(fwpSpeedPercent, 0.0, 100.0);
        return Math.Clamp(EvaluateRegressionModel(model, speed), 0.0, 100.0);
    }

    public double CalcMcv(double fwpSpeedPercent)
    {
        if (fwpSpeedPercent <= 0.1) return 0.0;
        if (!Unit2Models.TryGetValue("MCV", out var model)) return 0.0;
        double speed = Math.Clamp(fwpSpeedPercent, 0.0, 100.0);
        return Math.Clamp(EvaluateRegressionModel(model, speed), 0.0, 100.0);
    }

    public static IReadOnlyList<FwpRangeRule> ConfigFwpRanges { get; } = new FwpRangeRule[]
    {
        // @fwp-ranges-begin
        new(630.0, null, 0.0),
        new(958.0, 0.0, null),
        new(1005.0, 38.0, null),
        new(1300.0, 40.0, null),
        new(1700.0, 68.0, null),
        new(double.PositiveInfinity, null, 100.0),
        // @fwp-ranges-end
    };

    public static (double Fwp1Percent, double Fwp2Percent, bool UsedLiveSpeeds) ResolveFwpSplit(
        double totalFlowKgS,
        FwpSplitMode mode,
        double? liveFwp1,
        double? liveFwp2,
        bool useLiveDirect,
        double manualFwp1,
        double manualFwp2,
        bool manualFwp1Auto = false,
        bool manualFwp2Auto = false)
    {
        double totalPct = Math.Clamp(totalFlowKgS / 10.0, 0.0, 200.0);

        switch (mode)
        {
            case FwpSplitMode.Manual:
            {
                if (manualFwp1Auto && manualFwp2Auto)
                {
                    double p1Auto = Math.Clamp(totalPct, 0.0, 100.0);
                    double p2Auto = Math.Clamp(totalPct - 100.0, 0.0, 100.0);
                    return (p1Auto, p2Auto, false);
                }
                if (manualFwp2Auto)
                {
                    double p1 = Math.Clamp(manualFwp1, 0.0, 100.0);
                    double p2 = Math.Clamp(totalPct - p1, 0.0, 100.0);
                    return (p1, p2, false);
                }
                if (manualFwp1Auto)
                {
                    double p2 = Math.Clamp(manualFwp2, 0.0, 100.0);
                    double p1 = Math.Clamp(totalPct - p2, 0.0, 100.0);
                    return (p1, p2, false);
                }
                return (Math.Clamp(manualFwp1, 0.0, 100.0), Math.Clamp(manualFwp2, 0.0, 100.0), false);
            }

            case FwpSplitMode.Equal:
            {
                double half = Math.Clamp(totalPct / 2.0, 0.0, 100.0);
                return (half, half, false);
            }

            case FwpSplitMode.LeadLag:
            {
                double p1 = Math.Clamp(totalPct, 0.0, 100.0);
                double p2 = Math.Clamp(totalPct - 100.0, 0.0, 100.0);
                return (p1, p2, false);
            }

            case FwpSplitMode.Config:
            {
                FwpRangeRule? matched = null;
                foreach (var rule in ConfigFwpRanges)
                {
                    if (totalFlowKgS <= rule.MaxFlowKgS)
                    {
                        matched = rule;
                        break;
                    }
                }
                matched ??= ConfigFwpRanges.Count > 0 ? ConfigFwpRanges[^1] : new FwpRangeRule(double.PositiveInfinity, null, 0.0);

                if (matched.FixedFwp1Percent.HasValue && matched.FixedFwp2Percent.HasValue)
                {
                    return (
                        Math.Clamp(matched.FixedFwp1Percent.Value, 0.0, 100.0),
                        Math.Clamp(matched.FixedFwp2Percent.Value, 0.0, 100.0),
                        false);
                }

                if (matched.FixedFwp1Percent.HasValue)
                {
                    double p1 = Math.Clamp(matched.FixedFwp1Percent.Value, 0.0, 100.0);
                    double rawP2 = totalPct - p1;
                    if (rawP2 > 100.0)
                    {
                        double overflow = rawP2 - 100.0;
                        p1 = Math.Clamp(p1 + overflow, 0.0, 100.0);
                        return (p1, 100.0, false);
                    }
                    return (p1, Math.Clamp(rawP2, 0.0, 100.0), false);
                }

                if (matched.FixedFwp2Percent.HasValue)
                {
                    double p2 = Math.Clamp(matched.FixedFwp2Percent.Value, 0.0, 100.0);
                    double rawP1 = totalPct - p2;
                    if (rawP1 > 100.0)
                    {
                        double overflow = rawP1 - 100.0;
                        p2 = Math.Clamp(p2 + overflow, 0.0, 100.0);
                        return (100.0, p2, false);
                    }
                    return (Math.Clamp(rawP1, 0.0, 100.0), p2, false);
                }

                double fallbackHalf = Math.Clamp(totalPct / 2.0, 0.0, 100.0);
                return (fallbackHalf, fallbackHalf, false);
            }

            case FwpSplitMode.Auto:
            default:
            {
                if (useLiveDirect && liveFwp1.HasValue && liveFwp2.HasValue)
                {
                    return (
                        Math.Clamp(liveFwp1.Value, 0.0, 100.0),
                        Math.Clamp(liveFwp2.Value, 0.0, 100.0),
                        true);
                }

                if (liveFwp1.HasValue && liveFwp2.HasValue)
                {
                    double l1 = Math.Clamp(liveFwp1.Value, 0.0, 100.0);
                    double l2 = Math.Clamp(liveFwp2.Value, 0.0, 100.0);

                    if (l1 > 0.1 && l2 <= 0.1)
                    {
                        return totalPct <= 100.0
                            ? (totalPct, 0.0, false)
                            : (100.0, Math.Clamp(totalPct - 100.0, 0.0, 100.0), false);
                    }

                    if (l2 > 0.1 && l1 <= 0.1)
                    {
                        return totalPct <= 100.0
                            ? (0.0, totalPct, false)
                            : (Math.Clamp(totalPct - 100.0, 0.0, 100.0), 100.0, false);
                    }

                    if (l1 > 0.1 && l2 > 0.1)
                    {
                        double r1 = l1 / (l1 + l2);
                        double p1 = totalPct * r1;
                        double p2 = totalPct - p1;
                        if (p1 > 100.0)
                        {
                            double overflow = p1 - 100.0;
                            p1 = 100.0;
                            p2 = Math.Clamp(p2 + overflow, 0.0, 100.0);
                        }
                        else if (p2 > 100.0)
                        {
                            double overflow = p2 - 100.0;
                            p2 = 100.0;
                            p1 = Math.Clamp(p1 + overflow, 0.0, 100.0);
                        }

                        return (Math.Clamp(p1, 0.0, 100.0), Math.Clamp(p2, 0.0, 100.0), false);
                    }
                }

                if (totalPct <= 100.0)
                {
                    return (totalPct, 0.0, false);
                }

                double fallbackHalf = Math.Clamp(totalPct / 2.0, 0.0, 100.0);
                return (fallbackHalf, fallbackHalf, false);
            }
        }
    }

    private double SolveThermalFromLoad(double targetGross)
    {
        if (targetGross <= 0.0) return 0.0;
        if (!ActiveModels.TryGetValue("TGL", out var model)) return 0.0;

        if (string.Equals(model.Type, "cubic", StringComparison.OrdinalIgnoreCase))
        {
            double a = model.A;
            double b = model.B;
            double c = model.C;
            double d = model.D;
            double x = c != 0.0 ? Math.Max(0.0, (targetGross - d) / c) : 0.0;
            for (int i = 0; i < 8; i++)
            {
                double x2 = x * x;
                double fx = (a * x2 * x) + (b * x2) + (c * x) + d - targetGross;
                double fpx = (3.0 * a * x2) + (2.0 * b * x) + c;
                if (fpx == 0.0) break;
                x = Math.Max(0.0, x - (fx / fpx));
            }
            return x;
        }
        else
        {
            double a = model.A;
            double b = model.B;
            double c = model.C;
            double inner = (b * b) - (4.0 * a * (c - targetGross));
            if (inner < 0.0 || a == 0.0) return 0.0;
            return Math.Max(0.0, (-b + Math.Sqrt(inner)) / (2.0 * a));
        }
    }

    public double CalcThermal(double demand)
    {
        double currentUsage = Usage;
        double thermal = 0.0;

        for (int i = 0; i < 5; i++)
        {
            double targetGross = demand + currentUsage;
            thermal = SolveThermalFromLoad(targetGross);
            double flow = CalcFlow(thermal);
            UsageCalculator uCalc = (SelectedUnit == 1) ? UsageCalc1 : UsageCalc2;
            double? effectiveOverride = RecircOverride ?? EstimatedNextRecirc;
            currentUsage = uCalc.CalculateUsage(flow, thermal, effectiveOverride, LiveAprm, LiveRecirc);
        }

        Usage = currentUsage;
        return thermal;
    }
}