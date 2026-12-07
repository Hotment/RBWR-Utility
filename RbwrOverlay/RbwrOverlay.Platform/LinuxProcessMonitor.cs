using System.Diagnostics;
using RbwrOverlay.Core.Services;

namespace RbwrOverlay.Platform;

public class LinuxProcessMonitor : IProcessMonitor
{
    private readonly ILoggingService _logger;
    private readonly CancellationTokenSource _cts = new();
    private Task? _monitorTask;
    private bool _isRobloxActive;
    private bool _isDisposed;
    private volatile bool _isRobloxRunning;
    private long _currentPlaceId;
    private string? _currentJobId;
    private int _slowPollCounter;

    public bool IsRobloxRunning => _isRobloxRunning;
    public long? CurrentPlaceId => Interlocked.Read(ref _currentPlaceId) is var id && id > 0 ? id : null;
    public string? CurrentJobId => _currentJobId;

    public bool IsRobloxActive
    {
        get => _isRobloxActive;
        private set
        {
            if (_isRobloxActive != value)
            {
                _isRobloxActive = value;
                RobloxActiveChanged?.Invoke(this, value);
            }
        }
    }

    public event EventHandler<bool>? RobloxActiveChanged;

    public LinuxProcessMonitor(ILoggingService? logger = null)
    {
        _logger = logger ?? LoggingService.Instance;
    }

    public void StartMonitoring()
    {
        if (_monitorTask != null) return;
        _monitorTask = Task.Run(MonitorLoopAsync);
    }

    public void StopMonitoring()
    {
        _cts.Cancel();
    }

    private async Task MonitorLoopAsync()
    {
        int ourPid = Environment.ProcessId;

        while (!_cts.Token.IsCancellationRequested)
        {
            try
            {
                bool isRobloxRunning = false;
                var procs = Process.GetProcesses();
                foreach (var p in procs)
                {
                    try
                    {
                        if (p.Id == ourPid) continue;
                        string name = p.ProcessName.ToLowerInvariant();
                        if (name.Contains("roblox") || name.Contains("sober") || name.Contains("vinegar"))
                        {
                            isRobloxRunning = true;
                        }
                    }
                    catch
                    {
                    }
                    finally
                    {
                        p.Dispose();
                    }
                }

                _isRobloxRunning = isRobloxRunning;
                IsRobloxActive = isRobloxRunning;

                if (_slowPollCounter++ % 4 == 0)
                {
                    RefreshRobloxLogState(isRobloxRunning);
                }
            }
            catch (Exception ex)
            {
                _logger.Warning($"Error in Linux process monitor: {ex.Message}");
            }

            try
            {
                await Task.Delay(500, _cts.Token);
            }
            catch (OperationCanceledException)
            {
                break;
            }
        }
    }

    private void RefreshRobloxLogState(bool running)
    {
        if (running)
        {
            var joinInfo = RobloxLogReader.GetLastJoinedGame();
            long placeId = joinInfo?.PlaceId ?? 0;
            Interlocked.Exchange(ref _currentPlaceId, placeId);
            _currentJobId = (placeId == RobloxLogReader.RbwrPlaceId && !string.IsNullOrEmpty(joinInfo?.JobId))
                ? joinInfo.Value.JobId
                : null;
        }
        else
        {
            Interlocked.Exchange(ref _currentPlaceId, 0);
            _currentJobId = null;
        }
    }

    public string GetForegroundWindowInfo() => "Linux Process Monitor";

    public void Dispose()
    {
        if (_isDisposed) return;
        _isDisposed = true;
        _cts.Cancel();
        _cts.Dispose();
        GC.SuppressFinalize(this);
    }
}