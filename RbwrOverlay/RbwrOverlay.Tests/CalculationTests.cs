using RbwrOverlay.Core.Calculations;
using Xunit;

namespace RbwrOverlay.Tests;

public class CalculationTests
{
    [Theory]
    [InlineData(0.0)]
    [InlineData(100.0)]
    [InlineData(500.0)]
    [InlineData(1000.0)]
    [InlineData(1500.0)]
    public void TestUnit1BidirectionalConversion(double demand)
    {
        var calc = new Calculator(61.32) { SelectedUnit = 1 };
        double thermal = calc.CalcThermal(demand);
        double genLoad = calc.CalcGenLoad(thermal);
        double flow = calc.CalcFlow(thermal);
        double recalculatedDemand = Math.Max(0.0, Math.Round(genLoad - calc.Usage, 2));

        Assert.True(thermal >= 0.0);
        Assert.True(flow >= 0.0);

        if (demand > 0.0)
        {
            Assert.True(Math.Abs(demand - recalculatedDemand) <= 0.05,
                $"Deviation for Demand {demand}: Recalc={recalculatedDemand}");
        }
    }

    [Theory]
    [InlineData(0.0)]
    [InlineData(100.0)]
    [InlineData(500.0)]
    [InlineData(1000.0)]
    [InlineData(1500.0)]
    public void TestUnit2BidirectionalConversion(double demand)
    {
        var calc = new Calculator(61.32) { SelectedUnit = 2 };
        double thermal = calc.CalcThermal(demand);
        double genLoad = calc.CalcGenLoad(thermal);
        double flow = calc.CalcFlow(thermal);
        double recalculatedDemand = Math.Max(0.0, Math.Round(genLoad - calc.Usage, 2));

        Assert.True(thermal >= 0.0);
        Assert.True(flow >= 0.0);

        if (demand > 0.0)
        {
            Assert.True(Math.Abs(demand - recalculatedDemand) <= 2.0,
                $"Deviation for Demand {demand}: Recalc={recalculatedDemand}");
        }
    }

    [Fact]
    public void TestDynamicUsageIncreasesWithDemand()
    {
        var calc = new Calculator(61.32) { SelectedUnit = 1 };
        calc.CalcThermal(500.0);
        double usage500 = calc.Usage;

        calc.CalcThermal(1000.0);
        double usage1000 = calc.Usage;

        Assert.True(usage1000 > usage500, $"Expected usage at 1000 MW ({usage1000}) > usage at 500 MW ({usage500})");
    }

    [Fact]
    public void TestRecirculationOverride()
    {
        var calc = new Calculator(61.32) { SelectedUnit = 1, RecircOverride = null };
        double thermalDefault = calc.CalcThermal(1000.0);

        calc.RecircOverride = 60.0;
        double thermalOverride = calc.CalcThermal(1000.0);

        Assert.True(thermalDefault > 0.0);
        Assert.True(thermalOverride > 0.0);
        Assert.NotEqual(thermalDefault, thermalOverride);
    }

    [Fact]
    public void TestTcrMssAndOclCalculationsSupportNegativeValues()
    {
        var calc = new Calculator(61.32) { SelectedUnit = 3 };
        double mss0 = calc.CalcMss(0.0);
        double ocl0 = calc.CalcOcl(0.0);
        Assert.True(mss0 < 0.0, $"Expected negative MSS at 0% thermal, got {mss0}");
        Assert.True(ocl0 < 0.0, $"Expected negative OCL at 0% thermal, got {ocl0}");
        Assert.InRange(mss0, -42.0, -41.0);
        Assert.InRange(ocl0, -30.0, -29.0);

        double thermal100 = 100.0;
        double mss = calc.CalcMss(thermal100);
        double ocl = calc.CalcOcl(thermal100);

        Assert.InRange(mss, 86.0, 87.5);
        Assert.InRange(ocl, 87.0, 88.0);
    }

    [Fact]
    public void TestDeaeratorInletAndTurbineControlValves()
    {
        var u1 = new Calculator(61.32) { SelectedUnit = 1 };
        double u1Dio50 = u1.CalcDeaeratorInletValve(50.0);
        double u1Tcv50 = u1.CalcTurbineControlValve(50.0);
        Assert.InRange(u1Dio50, 38.0, 40.0);
        Assert.InRange(u1Tcv50, 49.0, 50.5);
        Assert.InRange(u1.CalcDeaeratorInletValve(100.0), 13.5, 15.0);
        Assert.InRange(u1.CalcTurbineControlValve(100.0), 87.0, 88.5);
        Assert.Equal(100.0, u1.CalcTurbineControlValve(120.0));

        var u2 = new Calculator(61.32) { SelectedUnit = 2 };
        double u2Dio50 = u2.CalcDeaeratorInletValve(50.0);
        double u2Tcv50 = u2.CalcTurbineControlValve(50.0);
        Assert.InRange(u2Dio50, 37.0, 38.5);
        Assert.InRange(u2Tcv50, 50.0, 51.5);
        Assert.InRange(u2.CalcDeaeratorInletValve(100.0), 14.5, 16.0);
        Assert.InRange(u2.CalcTurbineControlValve(100.0), 89.5, 91.0);
        Assert.Equal(100.0, u2.CalcTurbineControlValve(120.0));
    }

    [Fact]
    public void TestPastedPythonRegressionModelsAreParsedAndUsed()
    {
        Assert.True(Calculator.DefaultUnit1Models.ContainsKey("FWF"));
        Assert.True(Calculator.DefaultUnit1Models.ContainsKey("TGL"));
        Assert.True(Calculator.DefaultUnit2Models.ContainsKey("FWF"));
        Assert.True(Calculator.DefaultUnit2Models.ContainsKey("TGL"));
        Assert.True(Calculator.DefaultUnit2Models.ContainsKey("MSS"));
        Assert.True(Calculator.DefaultUnit2Models.ContainsKey("OCL"));

        const string customModels = """
UNIT_1_REGRESSION_MODELS: dict[str, dict[str, Any]] = {
    "FWF": {
        "name": "Feedwater Flow",
        "unit": "kg/s",
        "type": "quadratic",
        "a": 0.0,
        "b": 10.0,
        "c": 100.0,
        "equation": "y = 10x + 100",
    },
    "TGL": {
        "name": "Turbine Generator Load",
        "unit": "MWe",
        "type": "quadratic",
        "a": 0.0,
        "b": 12.0,
        "c": -100.0,
        "equation": "y = 12x - 100",
    },
}

UNIT_2_REGRESSION_MODELS: dict[str, dict[str, Any]] = {
    "MSS": {
        "name": "Main Steam Sealing",
        "unit": "%",
        "type": "cubic",
        "a": 0.0,
        "b": 0.0,
        "c": 0.5,
        "d": 10.0,
        "equation": "y = 0.5x + 10",
    },
}
""";

        var calc = new Calculator(61.32) { SelectedUnit = 1 };
        calc.LoadRegressionModels(customModels);

        Assert.Equal(600.0, calc.CalcFlow(50.0), 3);
        Assert.Equal(500.0, calc.CalcGenLoad(50.0), 3);

        calc.SelectedUnit = 3;
        Assert.Equal(35.0, calc.CalcMss(50.0), 3);
    }

    [Fact]
    public void TestFwpOcvAndMcvUsePumpSpeedNotRtp()
    {
        var calc = new Calculator(61.32) { SelectedUnit = 1 };

        // Pump off returns 0%
        Assert.Equal(0.0, calc.CalcOcv(0.0));
        Assert.Equal(0.0, calc.CalcMcv(0.0));
        Assert.Equal(0.0, calc.CalcOcv(0.05));
        Assert.Equal(0.0, calc.CalcMcv(0.05));

        // Very low speed clamps negative OCV to 0%
        Assert.Equal(0.0, calc.CalcOcv(10.0));
        Assert.InRange(calc.CalcMcv(10.0), 4.5, 5.5);

        // Mid/high pump speeds match Unit 2 FWP Bay cubic curves regardless of SelectedUnit
        Assert.InRange(calc.CalcOcv(50.0), 30.0, 31.5);
        Assert.InRange(calc.CalcMcv(50.0), 38.0, 39.5);
        Assert.InRange(calc.CalcOcv(70.0), 48.0, 49.5);
        Assert.InRange(calc.CalcMcv(70.0), 54.5, 55.5);
        Assert.InRange(calc.CalcOcv(100.0), 72.5, 73.5);
        Assert.InRange(calc.CalcMcv(100.0), 77.8, 78.8);
    }

    [Fact]
    public void TestResolveFwpSplitModes()
    {
        // Equal 50/50 split
        var eq = Calculator.ResolveFwpSplit(1360.0, FwpSplitMode.Equal, null, null, false, 50, 50);
        Assert.Equal(68.0, eq.Fwp1Percent, 2);
        Assert.Equal(68.0, eq.Fwp2Percent, 2);
        Assert.False(eq.UsedLiveSpeeds);

        // Lead-Lag 1 -> 2
        var llLow = Calculator.ResolveFwpSplit(810.0, FwpSplitMode.LeadLag, null, null, false, 50, 50);
        Assert.Equal(81.0, llLow.Fwp1Percent, 2);
        Assert.Equal(0.0, llLow.Fwp2Percent, 2);

        var llHigh = Calculator.ResolveFwpSplit(1360.0, FwpSplitMode.LeadLag, null, null, false, 50, 50);
        Assert.Equal(100.0, llHigh.Fwp1Percent, 2);
        Assert.Equal(36.0, llHigh.Fwp2Percent, 2);

        // Manual independent speeds (clamped 0..100)
        var man = Calculator.ResolveFwpSplit(1000.0, FwpSplitMode.Manual, 20, 30, true, 68.0, 120.0);
        Assert.Equal(68.0, man.Fwp1Percent, 2);
        Assert.Equal(100.0, man.Fwp2Percent, 2);
        Assert.False(man.UsedLiveSpeeds);

        // Manual with FWP 2 set to Auto (FWP 1 = 70%, FWP 2 adjusts to remaining demand)
        var manP2Auto = Calculator.ResolveFwpSplit(1360.0, FwpSplitMode.Manual, null, null, false, 70.0, 10.0, manualFwp1Auto: false, manualFwp2Auto: true);
        Assert.Equal(70.0, manP2Auto.Fwp1Percent, 2);
        Assert.Equal(66.0, manP2Auto.Fwp2Percent, 2);

        // Manual with FWP 2 Auto when FWP 1 alone exceeds demand -> FWP 2 turns off (0%)
        var manP2AutoLow = Calculator.ResolveFwpSplit(600.0, FwpSplitMode.Manual, null, null, false, 70.0, 50.0, manualFwp1Auto: false, manualFwp2Auto: true);
        Assert.Equal(70.0, manP2AutoLow.Fwp1Percent, 2);
        Assert.Equal(0.0, manP2AutoLow.Fwp2Percent, 2);

        // Manual with FWP 1 set to Auto (FWP 2 = 80%, FWP 1 adjusts to remaining demand)
        var manP1Auto = Calculator.ResolveFwpSplit(1360.0, FwpSplitMode.Manual, null, null, false, 10.0, 80.0, manualFwp1Auto: true, manualFwp2Auto: false);
        Assert.Equal(56.0, manP1Auto.Fwp1Percent, 2);
        Assert.Equal(80.0, manP1Auto.Fwp2Percent, 2);

        // Auto live direct
        var autoLive = Calculator.ResolveFwpSplit(1360.0, FwpSplitMode.Auto, 40.0, 84.0, true, 50, 50);
        Assert.Equal(40.0, autoLive.Fwp1Percent, 2);
        Assert.Equal(84.0, autoLive.Fwp2Percent, 2);
        Assert.True(autoLive.UsedLiveSpeeds);

        // Auto single-pump scaling on upcoming demand (preserve active pump 2)
        var autoP2 = Calculator.ResolveFwpSplit(800.0, FwpSplitMode.Auto, 0.0, 70.0, false, 50, 50);
        Assert.Equal(0.0, autoP2.Fwp1Percent, 2);
        Assert.Equal(80.0, autoP2.Fwp2Percent, 2);
        Assert.False(autoP2.UsedLiveSpeeds);

        // Auto dual-pump ratio scaling with overflow spill into other pump
        var autoSpill = Calculator.ResolveFwpSplit(1600.0, FwpSplitMode.Auto, 25.0, 75.0, false, 50, 50);
        Assert.Equal(60.0, autoSpill.Fwp1Percent, 2);
        Assert.Equal(100.0, autoSpill.Fwp2Percent, 2);

        // Auto offline fallback: single pump <= 1000 kg/s, equal > 1000 kg/s
        var autoOff1 = Calculator.ResolveFwpSplit(700.0, FwpSplitMode.Auto, null, null, false, 50, 50);
        Assert.Equal(70.0, autoOff1.Fwp1Percent, 2);
        Assert.Equal(0.0, autoOff1.Fwp2Percent, 2);

        var autoOff2 = Calculator.ResolveFwpSplit(1400.0, FwpSplitMode.Auto, null, null, false, 50, 50);
        Assert.Equal(70.0, autoOff2.Fwp1Percent, 2);
        Assert.Equal(70.0, autoOff2.Fwp2Percent, 2);

        // Secret Config mode: follows ConfigFwpRanges schedule across 100-1200 MW
        var cfg100 = Calculator.ResolveFwpSplit(398.0, FwpSplitMode.Config, null, null, false, 50, 50);
        Assert.Equal(39.8, cfg100.Fwp1Percent, 2);
        Assert.Equal(0.0, cfg100.Fwp2Percent, 2);

        var cfg500 = Calculator.ResolveFwpSplit(811.0, FwpSplitMode.Config, null, null, false, 50, 50);
        Assert.Equal(0.0, cfg500.Fwp1Percent, 2);
        Assert.Equal(81.1, cfg500.Fwp2Percent, 2);

        var cfg650 = Calculator.ResolveFwpSplit(966.0, FwpSplitMode.Config, null, null, false, 50, 50);
        Assert.Equal(38.0, cfg650.Fwp1Percent, 2);
        Assert.Equal(58.6, cfg650.Fwp2Percent, 2);

        var cfg800 = Calculator.ResolveFwpSplit(1130.0, FwpSplitMode.Config, null, null, false, 50, 50);
        Assert.Equal(40.0, cfg800.Fwp1Percent, 2);
        Assert.Equal(73.0, cfg800.Fwp2Percent, 2);

        var cfg1200 = Calculator.ResolveFwpSplit(1623.0, FwpSplitMode.Config, null, null, false, 50, 50);
        Assert.Equal(68.0, cfg1200.Fwp1Percent, 2);
        Assert.Equal(94.3, cfg1200.Fwp2Percent, 2);

        // Overflow above 1680 kg/s spills into FWP 1 up to 1700 kg/s
        var cfg1690 = Calculator.ResolveFwpSplit(1690.0, FwpSplitMode.Config, null, null, false, 50, 50);
        Assert.Equal(69.0, cfg1690.Fwp1Percent, 2);
        Assert.Equal(100.0, cfg1690.Fwp2Percent, 2);
    }
}