// Frame Index & SQL Search Page

async function runFrameSearch(preset = null) {
  const params = new URLSearchParams();
  if (preset) {
    params.append('preset', preset);
  } else {
    const obj = document.getElementById('searchObject')?.value.trim();
    const loc = document.getElementById('searchLocation')?.value.trim();
    const start = document.getElementById('searchStartTime')?.value.trim();
    const end = document.getElementById('searchEndTime')?.value.trim();
    const ev = document.getElementById('searchEventType')?.value.trim();
    const kw = document.getElementById('searchKeyword')?.value.trim();

    if (obj) params.append('object', obj);
    if (loc) params.append('location', loc);
    if (start) params.append('start_time', start);
    if (end) params.append('end_time', end);
    if (ev) params.append('event_type', ev);
    if (kw) params.append('keyword', kw);
  }

  const res = await fetch(`/api/search?${params.toString()}`);
  const data = await res.json();
  const results = data.results || [];
  const tbody = document.getElementById('searchResultsBody');
  const badge = document.getElementById('searchResultCount');
  if (badge) badge.textContent = `${results.length} matching frames`;

  if (!results.length) {
    tbody.innerHTML = '<tr><td colspan="7" class="text-center text-muted py-4">No matching indexed frames found.</td></tr>';
    return;
  }

  tbody.innerHTML = results.map(f => {
    const prio = f.alert_priority || 'NONE';
    const prioClass = prio === 'HIGH' ? 'badge-high' : prio === 'MEDIUM' ? 'badge-medium' : prio === 'LOW' ? 'badge-low' : 'badge-none';
    return `
      <tr>
        <td><strong>#${f.frame_id}</strong></td>
        <td class="small text-nowrap">${f.timestamp}</td>
        <td>${f.location}</td>
        <td>${f.description}</td>
        <td><span class="text-info fw-semibold">${f.detected_objects}</span></td>
        <td>${f.event_type}</td>
        <td class="text-nowrap">
          <span class="badge-priority ${prioClass} me-2">${prio === 'NONE' ? 'CLEAR' : prio}</span>
          <button class="btn btn-sm btn-cyan py-0 px-2" onclick="openFrameDetailModal(${f.frame_id})">View Details</button>
        </td>
      </tr>
    `;
  }).join('');
}

function resetSearchFilters() {
  ['searchObject', 'searchLocation', 'searchStartTime', 'searchEndTime', 'searchEventType', 'searchKeyword']
    .forEach(id => {
      const el = document.getElementById(id);
      if (el) el.value = '';
    });
  runFrameSearch();
}

document.addEventListener('DOMContentLoaded', () => {
  const form = document.getElementById('frameSearchForm');
  if (form) {
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      runFrameSearch();
    });
  }
  runFrameSearch();
});
