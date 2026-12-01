// Live Drone Monitoring controls, telemetry display, and map updates

async function sendSimulationCommand(action) {
  const feedbackEl = document.getElementById('simActionFeedback');
  try {
    const res = await fetch(`/api/simulation/${action}`, { method: 'POST' });
    const data = await res.json();
    if (feedbackEl) {
      feedbackEl.textContent = data.message || `Command '${action}' executed.`;
      feedbackEl.className = 'small text-info mt-2';
    }
    await refreshMonitoring();
    if (typeof refreshGlobalStatus === 'function') refreshGlobalStatus();
  } catch (err) {
    if (feedbackEl) {
      feedbackEl.textContent = `Error executing ${action}: ${err}`;
      feedbackEl.className = 'small text-danger mt-2';
    }
  }
}

async function refreshMonitoring() {
  try {
    const [statusRes, framesRes] = await Promise.all([
      fetch('/api/simulation/status'),
      fetch('/api/search?limit=8'),
    ]);
    const sim = await statusRes.json();
    const framesData = await framesRes.json();
    const tel = sim.latest_telemetry || {};
    const coords = sim.coordinates || {};

    document.getElementById('monDroneId').textContent = sim.drone_id || 'DRONE_001';
    document.getElementById('monSimState').textContent = sim.state || 'IDLE';
    document.getElementById('monLocation').textContent = tel.location || sim.current_location || '--';
    document.getElementById('monTimestamp').textContent = tel.timestamp || '--';
    document.getElementById('monCoords').textContent =
      tel.latitude !== undefined ? `${tel.latitude}, ${tel.longitude} (Demo GPS)` : '--';
    document.getElementById('monAltitude').textContent = (tel.altitude ?? '--') + ' m';
    document.getElementById('monSpeed').textContent = (tel.speed ?? '--') + ' m/s';
    document.getElementById('monFlightStatus').textContent = tel.status || '--';

    const bat = tel.battery ?? sim.battery ?? 100;
    document.getElementById('monBatteryText').textContent = bat + '%';
    const batBar = document.getElementById('monBatteryBar');
    if (batBar) {
      batBar.style.width = bat + '%';
      batBar.className = 'progress-bar ' + (bat < 20 ? 'bg-danger' : bat < 45 ? 'bg-warning' : 'bg-info');
    }

    // Move drone marker on property map
    const marker = document.getElementById('droneMapMarker');
    if (marker && coords.map_x !== undefined && coords.map_y !== undefined) {
      marker.style.left = coords.map_x + '%';
      marker.style.top = coords.map_y + '%';
    }

    // Highlight active zone
    const activeLoc = tel.location || sim.current_location;
    document.querySelectorAll('.map-zone').forEach((el) => {
      if (el.dataset.zone === activeLoc) {
        el.classList.add('active-zone');
      } else {
        el.classList.remove('active-zone');
      }
    });

    // Update live feed table
    const feedBody = document.getElementById('liveFramesFeed');
    const frames = framesData.results || [];
    if (feedBody) {
      feedBody.innerHTML = frames.length
        ? frames.map(f => `
            <tr>
              <td>#${f.frame_id}</td>
              <td class="small text-nowrap">${f.timestamp}</td>
              <td>${f.location}</td>
              <td>${f.description}</td>
              <td><span class="text-info">${f.detected_objects}</span></td>
              <td>${f.event_type}</td>
              <td><button class="btn btn-sm btn-outline-info py-0 px-2" onclick="openFrameDetailModal(${f.frame_id})">Inspect</button></td>
            </tr>`).join('')
        : '<tr><td colspan="7" class="text-muted">No frames processed yet.</td></tr>';
    }
  } catch (err) {
    console.error('Monitoring refresh error:', err);
  }
}

document.addEventListener('DOMContentLoaded', () => {
  refreshMonitoring();
  setInterval(refreshMonitoring, 2500);
});
