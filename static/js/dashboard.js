// Overview Dashboard KPIs, Chart.js visualizations, and live activity feed

let objChart = null;
let prioChart = null;
let locChart = null;
let timeChart = null;

function createOrUpdateChart(existing, canvasId, config) {
  if (typeof Chart === 'undefined') return null;
  const ctx = document.getElementById(canvasId);
  if (!ctx) return null;

  if (existing) {
    existing.data.labels = config.data.labels;
    existing.data.datasets[0].data = config.data.datasets[0].data;
    existing.update('none');
    return existing;
  }
  return new Chart(ctx, config);
}

async function loadDashboard() {
  try {
    const [statsRes, alertsRes, logsRes] = await Promise.all([
      fetch('/api/dashboard/stats'),
      fetch('/api/alerts?limit=6'),
      fetch('/api/logs?limit=8'),
    ]);
    const stats = await statsRes.json();
    const alertsData = await alertsRes.json();
    const logsData = await logsRes.json();

    const kpis = stats.kpis || {};
    document.getElementById('kpiFrames').textContent = kpis.total_frames ?? 0;
    document.getElementById('kpiObjects').textContent = kpis.total_objects ?? 0;
    document.getElementById('kpiAlerts').textContent = kpis.total_alerts ?? 0;
    document.getElementById('kpiHighAlerts').textContent = kpis.high_priority_alerts ?? 0;
    document.getElementById('kpiDrones').textContent = kpis.active_drones ?? 1;
    document.getElementById('kpiBattery').textContent = (kpis.current_battery ?? 100) + '%';

    const charts = stats.charts || {};
    const commonTicks = { color: '#8ea5c6', font: { size: 11 } };
    const commonGrid = { color: 'rgba(148, 163, 184, 0.1)' };

    objChart = createOrUpdateChart(objChart, 'chartObjects', {
      type: 'doughnut',
      data: {
        labels: charts.object_distribution?.labels || [],
        datasets: [{
          data: charts.object_distribution?.values || [],
          backgroundColor: ['#00d4ff', '#3b82f6', '#10b981', '#f59e0b', '#a855f7', '#ef4444'],
          borderColor: '#0e1a30',
          borderWidth: 2,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: 'bottom', labels: { color: '#e6f0ff' } } },
      },
    });

    prioChart = createOrUpdateChart(prioChart, 'chartPriorities', {
      type: 'bar',
      data: {
        labels: charts.alerts_by_priority?.labels || ['HIGH', 'MEDIUM', 'LOW'],
        datasets: [{
          label: 'Alerts',
          data: charts.alerts_by_priority?.values || [0, 0, 0],
          backgroundColor: ['#ef4444', '#f59e0b', '#00d4ff'],
          borderRadius: 6,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { ticks: commonTicks, grid: commonGrid },
          y: { beginAtZero: true, ticks: { ...commonTicks, precision: 0 }, grid: commonGrid },
        },
      },
    });

    locChart = createOrUpdateChart(locChart, 'chartLocations', {
      type: 'bar',
      data: {
        labels: charts.events_by_location?.labels || [],
        datasets: [{
          label: 'Indexed Frames',
          data: charts.events_by_location?.values || [],
          backgroundColor: '#3b82f6',
          borderRadius: 6,
        }],
      },
      options: {
        indexAxis: 'y',
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { beginAtZero: true, ticks: { ...commonTicks, precision: 0 }, grid: commonGrid },
          y: { ticks: commonTicks, grid: commonGrid },
        },
      },
    });

    timeChart = createOrUpdateChart(timeChart, 'chartTimeline', {
      type: 'line',
      data: {
        labels: charts.events_over_time?.labels || [],
        datasets: [{
          label: 'Frames Processed',
          data: charts.events_over_time?.values || [],
          borderColor: '#00d4ff',
          backgroundColor: 'rgba(0, 212, 255, 0.15)',
          fill: true,
          tension: 0.35,
          pointRadius: 4,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { ticks: commonTicks, grid: commonGrid },
          y: { beginAtZero: true, ticks: { ...commonTicks, precision: 0 }, grid: commonGrid },
        },
      },
    });

    // Recent alerts panel
    const alertsBody = document.getElementById('recentAlertsBody');
    const alerts = alertsData.alerts || [];
    alertsBody.innerHTML = alerts.length
      ? alerts.map(a => `
          <tr>
            <td><span class="badge-priority badge-${a.priority.toLowerCase()}">${a.priority}</span></td>
            <td><strong>${a.title}</strong><div class="small text-muted">${a.description}</div></td>
            <td>${a.location}</td>
            <td class="text-nowrap small">${a.timestamp}</td>
            <td><span class="badge-priority badge-status-${a.status === 'NEW' ? 'new' : a.status === 'ACKNOWLEDGED' ? 'ack' : 'resolved'}">${a.status}</span></td>
          </tr>`).join('')
      : '<tr><td colspan="5" class="text-muted">No security alerts recorded.</td></tr>';

    // Recent logs panel
    const logsBody = document.getElementById('recentLogsBody');
    const logs = logsData.logs || [];
    logsBody.innerHTML = logs.length
      ? logs.map(l => `
          <tr>
            <td class="text-nowrap small">${l.timestamp}</td>
            <td>${l.location}</td>
            <td><span class="text-info fw-semibold">${l.detected_object}</span></td>
            <td>${l.event_type}</td>
            <td><button class="btn btn-sm btn-outline-info py-0 px-2" onclick="openFrameDetailModal(${l.frame_id})">Frame #${l.frame_id}</button></td>
          </tr>`).join('')
      : '<tr><td colspan="5" class="text-muted">No event logs yet.</td></tr>';
  } catch (err) {
    console.error('Failed to load dashboard data:', err);
  }
}

document.addEventListener('DOMContentLoaded', () => {
  loadDashboard();
  setInterval(loadDashboard, 4000);
});
