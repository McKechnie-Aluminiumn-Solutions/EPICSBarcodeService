const API_BASE = "";

// ------------------------
// Fetch system health
// ------------------------
async function fetchHealth() {
  try {
    const res = await fetch(`${API_BASE}/health`);
    const health = await res.json();

    const color =
      health.mode === "full" ? "green" :
      health.mode === "degraded" ? "orange" : "red";

    document.getElementById("status").innerHTML = `
      <div>
        <span style="
          display:inline-block;
          width:10px;
          height:10px;
          border-radius:50%;
          background:${color};
        "></span>
        <strong>${health.mode}</strong>
        | Redis: ${health.redis ? "✅" : "❌"}
      </div>

      ${
        health.mode === "degraded"
          ? `<div style="color:orange">
              ⚠️ Running in degraded mode (Redis unavailable)
            </div>`
          : ""
      }
    `;
  } catch {
    document.getElementById("status").innerHTML = `
      <div style="color:red">❌ API Offline</div>
    `;
  }
}

// ------------------------
// Generate barcode
// ------------------------
async function generate() {
  const data = document.getElementById("data").value;
  const type = document.getElementById("type").value;

  const res = await fetch(
    `/generate?data=${encodeURIComponent(data)}&type=${type}`
  );

  const blob = await res.blob();
  const url = URL.createObjectURL(blob);

  document.getElementById("result").innerHTML = `
    <img src="${url}" />
  `;
}

// ------------------------
// Auto refresh health
// ------------------------
setInterval(fetchHealth, 60000);
fetchHealth();