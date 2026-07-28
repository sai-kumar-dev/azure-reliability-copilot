const output = document.querySelector("#output");
async function call(path, options = {}) {
  const started = performance.now();
  try {
    const response = await fetch(path, options);
    const body = await response.json();
    document.querySelector("#status").textContent = response.status;
    document.querySelector("#requestId").textContent =
      response.headers.get("X-Request-ID") || body.request_id || "—";
    document.querySelector("#duration").textContent = `${(performance.now() - started).toFixed(1)} ms`;
    output.textContent = JSON.stringify(body, null, 2);
  } catch (error) { output.textContent = `Communication failure: ${error.message}`; }
}
document.querySelector("#health").onclick = () => call("/health/ready");
document.querySelector("#submit").onclick = () => call("/api/orders", {
  method: "POST", headers: {"Content-Type": "application/json"},
  body: JSON.stringify({product_id: "AZ-101", quantity: 2,
    simulate_failure: document.querySelector("#scenario").value})
});
document.querySelector("#summary").onclick = async () => {
  const sample = await fetch("/api/incidents/sample").then(r => r.json());
  call("/api/incidents/summarize", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify(sample)});
};
