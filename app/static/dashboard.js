"use strict";

let refreshIntervalMs = 5000;
const MAX_CHART_POINTS = 48;
const charts = {};
let toastTimer;
let historyLoaded = false;
let refreshInProgress = false;
let refreshTimer;
let lastSampleAt = null;

const byId = (id) => document.getElementById(id);
const formatNumber = (value, digits = 1) =>
  value === null || value === undefined || !Number.isFinite(Number(value))
    ? "—"
    : Number(value).toLocaleString(undefined, {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      });
const formatPower = (watts) =>
  watts === null || watts === undefined ? "—" : formatNumber(watts / 1000, 2);
const chartTime = (timestamp) =>
  new Date(timestamp).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
const setText = (id, value) => {
  const element = byId(id);
  if (element) element.textContent = value;
};
const setProgress = (id, value) => {
  const amount = Number(value);
  byId(id).style.width = Number.isFinite(amount)
    ? `${Math.max(0, Math.min(100, amount))}%`
    : "0%";
};

function showToast(message) {
  const toast = byId("toast");
  toast.textContent = message;
  toast.classList.add("visible");
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => toast.classList.remove("visible"), 4500);
}

async function getJson(path) {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${response.status})`);
  }
  return response.json();
}

function chartOptions(yTitle, suggestedMax, secondaryAxis) {
  const scales = {
    x: {
      grid: { display: false },
      border: { display: false },
      ticks: { color: "#708099", maxTicksLimit: 6, maxRotation: 0, font: { size: 8 } },
    },
    y: {
      beginAtZero: true,
      suggestedMax,
      title: { display: Boolean(yTitle), text: yTitle, color: "#71819a", font: { size: 8 } },
      grid: { color: "rgba(149,169,202,.08)" },
      border: { display: false },
      ticks: { color: "#708099", maxTicksLimit: 5, font: { size: 8 } },
    },
  };
  if (secondaryAxis) scales.y1 = { ...secondaryAxis, border: { display: false } };
  return {
    responsive: true,
    maintainAspectRatio: false,
    animation: { duration: 350 },
    interaction: { intersect: false, mode: "index" },
    plugins: {
      legend: {
        position: "bottom",
        labels: { color: "#91a0b7", boxWidth: 7, boxHeight: 7, usePointStyle: true, padding: 16, font: { size: 9 } },
      },
      tooltip: {
        backgroundColor: "#0b1120",
        borderColor: "rgba(149,169,202,.2)",
        borderWidth: 1,
        titleColor: "#eaf0f8",
        bodyColor: "#aab7ca",
        padding: 10,
        displayColors: true,
      },
    },
    scales,
  };
}

function createChart(id, datasets, yTitle, suggestedMax, secondaryAxis) {
  if (typeof Chart === "undefined") return null;
  const canvas = byId(id);
  if (!canvas) return null;
  return new Chart(canvas, {
    type: "line",
    data: { labels: [], datasets: datasets.map((dataset) => ({
      ...dataset,
      data: [],
      borderWidth: 2,
      pointRadius: 0,
      pointHoverRadius: 3,
      tension: 0.36,
      fill: dataset.fill ?? false,
    })) },
    options: chartOptions(yTitle, suggestedMax, secondaryAxis),
  });
}

function initializeCharts() {
  charts.battery = createChart("batteryChart", [
    { label: "Charge %", borderColor: "#738eff", backgroundColor: "rgba(115,142,255,.08)", fill: true, yAxisID: "y" },
    { label: "Voltage", borderColor: "#39d6a0", yAxisID: "y1" },
  ], "State of charge (%)", 100, {
    id: "y1", position: "right", min: 45, max: 60,
    title: { display: true, text: "Voltage (V)", color: "#71819a", font: { size: 8 } },
    grid: { drawOnChartArea: false },
    ticks: { color: "#708099", maxTicksLimit: 4, font: { size: 8 } },
  });
  charts.solar = createChart("solarChart", [
    { label: "Solar watts", borderColor: "#39d6a0", backgroundColor: "rgba(57,214,160,.09)", fill: true },
  ], "Power (W)", 3000);
  charts.grid = createChart("gridChart", [
    { label: "Voltage", borderColor: "#42c8e5", yAxisID: "y" },
    { label: "Frequency", borderColor: "#b690ff", yAxisID: "y1" },
  ], "Voltage (V)", 250, {
    id: "y1", position: "right", min: 49, max: 51,
    title: { display: true, text: "Frequency (Hz)", color: "#71819a", font: { size: 8 } },
    grid: { drawOnChartArea: false },
    ticks: { color: "#708099", maxTicksLimit: 4, font: { size: 8 } },
  });
  charts.load = createChart("loadChart", [
    { label: "Load watts", borderColor: "#b690ff", backgroundColor: "rgba(182,144,255,.08)", fill: true, yAxisID: "y" },
    { label: "Utilization %", borderColor: "#f5b84b", yAxisID: "y1" },
  ], "Power (W)", 5000, {
    id: "y1", position: "right", min: 0, max: 100,
    title: { display: true, text: "Load (%)", color: "#71819a", font: { size: 8 } },
    grid: { drawOnChartArea: false },
    ticks: { color: "#708099", maxTicksLimit: 4, font: { size: 8 } },
  });
}

function pushPoint(chart, timestamp, values) {
  if (!chart) return;
  const label = chartTime(timestamp);
  const lastIndex = chart.data.labels.length - 1;
  if (lastIndex >= 0 && chart.data.labels[lastIndex] === label) {
    values.forEach((value, index) => {
      chart.data.datasets[index].data[lastIndex] = value;
    });
  } else {
    chart.data.labels.push(label);
    values.forEach((value, index) => chart.data.datasets[index].data.push(value));
  }
  while (chart.data.labels.length > MAX_CHART_POINTS) {
    chart.data.labels.shift();
    chart.data.datasets.forEach((dataset) => dataset.data.shift());
  }
  chart.update("none");
}

function loadHistory(readings) {
  if (historyLoaded || !Array.isArray(readings)) return;
  readings.slice(-MAX_CHART_POINTS).forEach((reading) => appendCharts(reading, false));
  Object.values(charts).forEach((chart) => chart?.update("none"));
  historyLoaded = true;
}

function appendCharts(reading, update = true) {
  const timestamp = reading.timestamp;
  pushPoint(charts.battery, timestamp, [reading.battery_soc_pct, reading.battery_voltage_v]);
  pushPoint(charts.solar, timestamp, [reading.solar_generation_w]);
  pushPoint(charts.grid, timestamp, [reading.grid_voltage_v, reading.grid_frequency_hz]);
  pushPoint(charts.load, timestamp, [reading.load_power_w, reading.load_percent]);
  if (!update) {
    Object.values(charts).forEach((chart) => chart?.stop());
  }
}

function renderReading(reading) {
  setText("overviewSolar", formatPower(reading.solar_generation_w));
  setText("overviewBattery", formatNumber(reading.battery_soc_pct, 0));
  setText("overviewGrid", formatNumber(reading.grid_voltage_v, 0));
  setText("overviewLoad", formatPower(reading.load_power_w));
  setText("solarFoot", `${formatNumber(reading.daily_solar_energy_kwh, 2)} kWh generated today`);
  setText("batteryFoot", `${reading.battery_charge_state || "Status unavailable"} · ${formatNumber(reading.battery_voltage_v, 1)} V`);
  setText("gridFoot", reading.grid_available === null
    ? "Availability unavailable"
    : reading.grid_available
      ? `${formatNumber(reading.grid_frequency_hz, 2)} Hz · available`
      : "Grid unavailable");
  setText("loadFoot", `${formatNumber(reading.load_percent, 1)}% of rated capacity`);

  setText("flowSolar", `${formatNumber(reading.solar_generation_w, 0)} W`);
  setText("flowSolarLegend", `${formatNumber(reading.solar_generation_w, 0)} W`);
  setText("flowMode", reading.operating_mode || "Unavailable");
  setText("flowOutput", `${formatNumber(reading.output_voltage_v, 0)} V output`);
  setText("flowLoad", `${formatNumber(reading.load_power_w, 0)} W`);
  setText("flowBattery", `${formatNumber(reading.battery_power_w, 0)} W`);
  setText("flowGrid", `${formatNumber(reading.grid_power_w, 0)} W`);

  setText("solarStatus", reading.solar_generation_w === null
    ? "Unavailable"
    : reading.solar_generation_w > 5 ? "Generating" : "Standby");
  setText("batteryStatus", reading.battery_charge_state || "Unavailable");
  setText("gridStatus", reading.grid_available === null
    ? "Unavailable"
    : reading.grid_available ? "Available" : "Unavailable");
  setText("inverterStatus", reading.inverter_health || "Unavailable");
  setText("overviewMode", reading.operating_mode || "Unavailable");
  setText("batteryChargeState", `Battery ${reading.battery_charge_state || "status unavailable"}`);

  setText("batterySoc", formatNumber(reading.battery_soc_pct, 1));
  setText("batteryVoltage", formatNumber(reading.battery_voltage_v, 2));
  setText("batteryCurrent", formatNumber(reading.battery_current_a, 2));
  setText("batteryPower", formatNumber(reading.battery_power_w, 0));
  setText("batteryTemperature", formatNumber(reading.battery_temperature_c, 1));
  setProgress("batteryProgress", reading.battery_soc_pct);

  setText("pvVoltage", formatNumber(reading.pv_voltage_v, 1));
  setText("pvCurrent", formatNumber(reading.pv_current_a, 2));
  setText("solarGeneration", formatNumber(reading.solar_generation_w, 0));
  setText("solarToday", formatNumber(reading.daily_solar_energy_kwh, 2));

  setText("gridVoltage", formatNumber(reading.grid_voltage_v, 1));
  setText("gridFrequency", formatNumber(reading.grid_frequency_hz, 2));
  setText("gridPower", formatNumber(reading.grid_power_w, 0));
  setText("gridAvailability", reading.grid_available ? "Available" : "Unavailable");
  setText("gridConnectionLabel", reading.grid_available === null
    ? "Grid status unavailable"
    : reading.grid_available ? "Grid available" : "Grid interruption simulated");

  setText("outputVoltage", formatNumber(reading.output_voltage_v, 1));
  setText("outputFrequency", formatNumber(reading.output_frequency_hz, 2));
  setText("inverterTemperature", formatNumber(reading.inverter_temperature_c, 1));
  setText("inverterMode", reading.operating_mode || "Unavailable");
  setText("inverterHealth", reading.inverter_health || "Unavailable");
  setText("loadOutputVoltage", formatNumber(reading.output_voltage_v, 1));

  setText("loadPower", formatNumber(reading.load_power_w, 0));
  setText("loadPercent", formatNumber(reading.load_percent, 1));
  setText("loadEnergy", formatNumber(reading.estimated_load_energy_kwh, 2));
  setProgress("loadProgress", reading.load_percent);

  const warning = reading.inverter_health === "warning";
  const healthy = reading.inverter_health === "healthy";
  byId("healthChip").classList.toggle("warning", warning || !healthy);
  byId("healthChip").innerHTML = `<span class="status-dot ${warning || !healthy ? "amber" : "green"}"></span>${warning ? "Attention" : healthy ? "Healthy" : "Unavailable"}`;
  setDot("gridOverviewDot", reading.grid_available === null ? "amber" : reading.grid_available ? "green" : "red");
  setDot("gridStatusDot", reading.grid_available === null ? "amber" : reading.grid_available ? "green" : "red");
  setDot("solarStatusDot", reading.solar_generation_w === null ? "amber" : reading.solar_generation_w > 5 ? "green" : "amber");
  setDot("batteryStatusDot", reading.battery_charge_state ? "green" : "amber");
  setDot("inverterStatusDot", warning ? "amber" : healthy ? "green" : "amber");

  const date = new Date(reading.timestamp);
  lastSampleAt = date;
  setText("systemClock", date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }));
  setText("systemDate", date.toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" }));
  setText("lastUpdated", `Updated ${date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}`);
  setText("footerTimestamp", `LAST SAMPLE ${date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}`);
  appendCharts(reading);
  document.body.classList.remove("stale");
}

function setDot(id, color) {
  const dot = byId(id);
  dot.classList.remove("green", "amber", "red");
  dot.classList.add(color);
}

function renderAlerts(payload) {
  const alerts = payload.alerts || [];
  const activeCount = payload.active_count || 0;
  setText("alertCount", String(activeCount));
  const container = byId("alertList");
  if (alerts.length === 0) {
    container.innerHTML = '<div class="empty-state">No system alerts recorded. Simulation is operating normally.</div>';
    return;
  }
  container.innerHTML = alerts.slice(0, 8).map((alert) => {
    const time = new Date(alert.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    const state = alert.active ? "Active" : "Resolved";
    const severity = alert.severity === "critical" ? "critical" : "";
    return `<div class="alert-item ${severity}">
      <span class="alert-icon" aria-hidden="true">${alert.severity === "critical" ? "!" : "⚠"}</span>
      <span class="alert-copy"><strong>${escapeHtml(alert.code)} · ${state}</strong><span>${escapeHtml(alert.message)}</span></span>
      <span class="alert-time">${escapeHtml(time)}</span>
    </div>`;
  }).join("");
}

function clearCurrentReading() {
  [
    "overviewSolar", "overviewBattery", "overviewGrid", "overviewLoad",
    "solarFoot", "batteryFoot", "gridFoot", "loadFoot", "flowSolar",
    "flowSolarLegend", "flowMode", "flowOutput", "flowLoad", "flowBattery",
    "flowGrid", "solarStatus", "batteryStatus", "gridStatus", "inverterStatus",
    "overviewMode", "batteryChargeState", "batterySoc", "batteryVoltage",
    "batteryCurrent", "batteryPower", "batteryTemperature", "pvVoltage",
    "pvCurrent", "solarGeneration", "solarToday", "gridVoltage",
    "gridFrequency", "gridPower", "gridAvailability", "gridConnectionLabel",
    "outputVoltage", "outputFrequency", "inverterTemperature", "inverterMode",
    "inverterHealth", "loadOutputVoltage", "loadPower", "loadPercent",
    "loadEnergy", "systemClock", "systemDate",
  ].forEach((id) => setText(id, "—"));
  byId("batteryProgress").style.width = "0%";
  byId("loadProgress").style.width = "0%";
  ["gridOverviewDot", "gridStatusDot", "solarStatusDot", "inverterStatusDot"]
    .forEach((id) => setDot(id, "amber"));
  lastSampleAt = null;
  document.body.classList.add("stale");
  setText("lastUpdated", "Monitoring paused");
  setText("footerTimestamp", "NO LIVE SAMPLE");
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function renderConnection(connection) {
  const isLive = connection.simulation_mode && connection.connected;
  const configuredInterval = Number(connection.refresh_interval_seconds) * 1000;
  if (Number.isFinite(configuredInterval) && configuredInterval > 0) {
    refreshIntervalMs = configuredInterval;
  }
  const badge = byId("connectionBadge");
  badge.classList.toggle("offline", !isLive);
  badge.querySelector("span:last-child").textContent = isLive ? "SIMULATION" : "PAUSED";
  setText("sidebarDeviceState", isLive ? "Simulation active" : "Monitoring paused");
  byId("simulationBanner").classList.toggle("paused", !isLive);
  setText("simulationBannerTitle", isLive ? "SIMULATION MODE" : "MONITORING PAUSED");
  setText(
    "simulationBannerMessage",
    isLive
      ? "All readings are generated sample data — no physical inverter is connected or controlled."
      : connection.simulation_mode
        ? "The simulation adapter is disconnected. No current readings are available."
        : "Simulation is disabled. Hardware communication is not configured and no live readings are available.",
  );
  setText("simulationBannerTag", isLive ? "DEMO DATA" : "NO LIVE DATA");
  setText("refreshStatus", isLive ? "Refreshes automatically" : "Automatic updates paused");
  byId("refreshLiveDot").classList.toggle("paused", !isLive);
  setText("flowLiveLabel", isLive ? "LIVE" : "PAUSED");
  byId("flowLiveDot").classList.toggle("paused", !isLive);
  setText("batteryChartPeriod", isLive ? "LIVE" : "PAUSED");
  setText("gridChartPeriod", isLive ? "LIVE" : "PAUSED");
  setText("loadChartPeriod", isLive ? "LIVE" : "PAUSED");
  if (!isLive) {
    byId("healthChip").classList.add("warning");
    byId("healthChip").innerHTML = '<span class="status-dot amber"></span>Monitoring paused';
    clearCurrentReading();
  }
  const container = byId("serialDevices");
  if (connection.serial_scan_error) {
    container.innerHTML = `<span class="empty-state">Serial device scan failed: ${escapeHtml(connection.serial_scan_error)}</span>`;
  } else if (!connection.serial_ports.length) {
    container.innerHTML = '<span class="empty-state">No serial devices detected. Scanning does not open ports.</span>';
  } else {
    container.innerHTML = connection.serial_ports.map((port) =>
      `<span class="serial-device"><svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="5" y="3" width="14" height="18" rx="3"/><path d="M9 7h6"/></svg><strong>${escapeHtml(port.device)}</strong><span>${escapeHtml(port.description)}</span></span>`
    ).join("");
  }
}

async function refreshDashboard(manual = false) {
  if (refreshInProgress) return;
  refreshInProgress = true;
  const refreshButton = byId("refreshButton");
  refreshButton.classList.add("loading");
  try {
    const [connectionResult, alertsResult] = await Promise.allSettled([
      getJson("/api/system/connection"),
      getJson("/api/inverter/alerts"),
    ]);
    if (connectionResult.status === "rejected") throw connectionResult.reason;
    renderConnection(connectionResult.value);
    if (alertsResult.status === "rejected") throw alertsResult.reason;
    const alerts = alertsResult.value;
    renderAlerts(alerts);
    if (!connectionResult.value.simulation_mode) return;
    const reading = await getJson("/api/inverter/readings");
    if (!historyLoaded) {
      const history = await getJson("/api/inverter/history?hours=24&limit=500");
      loadHistory(history.readings);
    }
    renderReading(reading);
    if (manual) showToast("Dashboard readings refreshed.");
  } catch (error) {
    document.body.classList.add("stale");
    setText("lastUpdated", "Data connection unavailable");
    if (manual) showToast(error.message || "Unable to refresh monitoring data.");
  } finally {
    refreshButton.classList.remove("loading");
    refreshInProgress = false;
  }
}

function initializeNavigation() {
  const sidebar = byId("sidebar");
  const toggle = byId("menuToggle");
  const closeNavigation = () => {
    sidebar.classList.remove("open");
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-label", "Open navigation");
  };
  toggle.addEventListener("click", () => {
    const isOpen = sidebar.classList.toggle("open");
    toggle.setAttribute("aria-expanded", String(isOpen));
    toggle.setAttribute("aria-label", isOpen ? "Close navigation" : "Open navigation");
  });
  document.addEventListener("click", (event) => {
    if (
      sidebar.classList.contains("open") &&
      !sidebar.contains(event.target) &&
      !toggle.contains(event.target)
    ) {
      closeNavigation();
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && sidebar.classList.contains("open")) {
      closeNavigation();
      toggle.focus();
    }
  });
  document.querySelectorAll(".side-nav a").forEach((link) => {
    link.addEventListener("click", () => {
      document.querySelectorAll(".side-nav a").forEach((item) => item.classList.remove("active"));
      link.classList.add("active");
      closeNavigation();
    });
  });
  byId("refreshButton").addEventListener("click", () => refreshDashboard(true));
}

function initialize() {
  initializeCharts();
  initializeNavigation();
  refreshDashboard().finally(scheduleNextRefresh);
  window.setInterval(() => {
    if (!lastSampleAt) return;
    if (Date.now() - lastSampleAt.getTime() > refreshIntervalMs * 3) {
      document.body.classList.add("stale");
      setText(
        "lastUpdated",
        `Data stale · last sample ${lastSampleAt.toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
        })}`,
      );
    }
  }, 1000);
}

function scheduleNextRefresh() {
  window.clearTimeout(refreshTimer);
  refreshTimer = window.setTimeout(async () => {
    await refreshDashboard();
    scheduleNextRefresh();
  }, refreshIntervalMs);
}

document.addEventListener("DOMContentLoaded", initialize);
