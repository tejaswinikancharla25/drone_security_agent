// Security Alerts filtering and Acknowledge / Resolve actions

async function loadAlerts() {
  const priority = document.getElementById('filterAlertPriority')?.value || '';
  const status = document.getElementById('filterAlertStatus')?.value || '';

  const params = new URLSearchParams();
  if (priority) params.append('priority', priority);
  if (status) params.append('status', status);

  const res = await fetch(`/api/alerts?${params.toString()}`);
  const data = await res.json();
  const alerts = data.alerts || [];
  const tbody = document.getElementById('alertsTableBody');
  const countEl = document.getElementById('alertsCountBadge');
  if (countEl) countEl.textContent = `${alerts.length} alerts`;

  if (!alerts.length) {
    tbody.innerHTML = '<tr><td colspan="8" class="text-center text-muted py-4">No alerts match the selected filters.</td></tr>';
    return;
  }

  tbody.innerHTML = alerts.map(a => {
    const prioClass = `badge-${a.priority.toLowerCase()}`;
    const statusClass = a.status === 'NEW' ? 'badge-status-new' : a.status === 'ACKNOWLEDGED' ? 'badge-status-ack' : 'badge-status-resolved';
    const ackDisabled = a.status !== 'NEW' ? 'disabled' : '';
    const resDisabled = a.status === 'RESOLVED' ? 'disabled' : '';
    const frameBtn = a.frame_id
      ? `<button class="btn btn-sm btn-outline-info py-0 px-2" onclick="openFrameDetailModal(${a.frame_id})">#${a.frame_id}</button>`
      : '<span class="text-muted">N/A</span>';

    return `
      <tr>
        <td>#${a.alert_id}</td>
        <td><span class="badge-priority ${prioClass}">${a.priority}</span></td>
        <td>
          <strong>${a.title}</strong>
          <div class="small text-muted">${a.description}</div>
        </td>
        <td>${a.location}</td>
        <td><span class="text-info">${a.detected_object || '-'}</span></td>
        <td class="small text-nowrap">${a.timestamp}</td>
        <td><span class="badge-priority ${statusClass}">${a.status}</span></td>
        <td class="text-nowrap">
          ${frameBtn}
          <button class="btn btn-sm btn-outline-warning py-0 px-2 ms-1" ${ackDisabled} onclick="updateAlert(${a.alert_id}, 'acknowledge')">Acknowledge</button>
          <button class="btn btn-sm btn-outline-success py-0 px-2 ms-1" ${resDisabled} onclick="updateAlert(${a.alert_id}, 'resolve')">Resolve</button>
        </td>
      </tr>
    `;
  }).join('');
}

async function updateAlert(alertId, action) {
  const res = await fetch(`/api/alerts/${alertId}/${action}`, { method: 'POST' });
  if (res.ok) {
    await loadAlerts();
    if (typeof refreshGlobalStatus === 'function') refreshGlobalStatus();
  }
}

document.addEventListener('DOMContentLoaded', () => {
  loadAlerts();
  document.getElementById('filterAlertPriority')?.addEventListener('change', loadAlerts);
  document.getElementById('filterAlertStatus')?.addEventListener('change', loadAlerts);
});
