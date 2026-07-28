const $ = (selector) => document.querySelector(selector);
const output = $("#output");
let polling = false;
let pollTimer;

function appendText(parent, tag, text, className = "") {
  const node = document.createElement(tag);
  node.textContent = String(text ?? "—");
  if (className) node.className = className;
  parent.append(node);
  return node;
}
async function api(path, options = {}) {
  const response = await fetch(path, options);
  const body = response.status === 204 ? {} : await response.json();
  if (!response.ok) throw new Error(body.detail || `HTTP ${response.status}`);
  return body;
}
async function call(path, options = {}) {
  const started = performance.now();
  try {
    const response = await fetch(path, options);
    const body = await response.json();
    $("#status").textContent = response.status;
    $("#requestId").textContent = response.headers.get("X-Request-ID") || body.request_id || "—";
    $("#duration").textContent = `${(performance.now() - started).toFixed(1)} ms`;
    output.textContent = JSON.stringify(body, null, 2);
    await refreshTelemetry();
  } catch (error) { output.textContent = `Communication failure: ${error.message}`; }
}
$("#health").onclick = () => call("/health/ready");
$("#submit").onclick = () => call("/api/orders", {method:"POST",headers:{"Content-Type":"application/json"},
  body:JSON.stringify({product_id:"AZ-101",quantity:2,simulate_failure:$("#scenario").value})});
$("#summary").onclick = async () => {
  const sample = await api("/api/incidents/sample");
  call("/api/incidents/summarize",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(sample)});
};
function renderList(panel, title, value) {
  appendText(panel, "h4", title);
  const list = document.createElement("ul");
  (Array.isArray(value) ? value : [value]).forEach(item => appendText(list, "li", item));
  panel.append(list);
}
function renderAnalysis(panel, data, scope) {
  panel.replaceChildren(); appendText(panel, "h3", `${scope} Analysis`);
  ["health_assessment","executive_summary","overview","outcome","probable_cause",
   "dominant_failure_pattern","latency_findings","latency_assessment","confidence"]
    .filter(key => data[key] !== undefined).forEach(key => renderList(panel,key.replaceAll("_"," "),data[key]));
  ["key_findings","affected_routes","evidence","prioritized_actions","recommended_actions","limitations"]
    .filter(key => data[key]).forEach(key => renderList(panel,key.replaceAll("_"," "),data[key]));
  appendText(panel,"p",`Provider: ${data.generated_by} · Model: ${data.model} · Attempts: ${(data.attempted_providers||[]).join(" → ")}`,"muted");
  if (data.fallback_used) appendText(panel,"p",`Local/provider fallback used: ${data.fallback_reason}`,"muted");
}
async function providerStatus() {
  const data = await api("/api/ai/status");
  $("#provider-status").textContent = `Gemini ${data.gemini_configured?"configured":"unavailable"}${data.gemini_cooldown_active?" (cooldown)":""} · Groq ${data.groq_configured?"configured":"unavailable"}${data.groq_cooldown_active?" (cooldown)":""} · Azure OpenAI ${data.azure_openai_configured?"configured":"unavailable"} · Local available · Cloud ${data.cloud_providers_allowed===false?"disabled":"enabled"}`;
}
function filters() {
  const params = new URLSearchParams({limit:"100",include_health:$("#include-health").checked,
    include_static:$("#include-static").checked,include_internal:$("#include-internal").checked});
  [["status",$("#status-filter").value],["route",$("#route-filter").value],
   ["failure_type",$("#failure-filter").value],["success",$("#success-filter").value]]
    .forEach(([key,value]) => { if(value) params.set(key,value); });
  return params;
}
function renderMetrics(data) {
  const panel=$("#metric-cards"); panel.replaceChildren();
  [["Business requests",data.total_business_requests],["Successful",data.successful_requests],
   ["Client rejections",data.client_error_requests],["Server failures",data.server_error_requests],
   ["Server error rate",`${data.server_error_rate_percentage}%`],
   ["Slow successes",data.slow_successful_requests],["P95 latency",`${data.p95_latency_ms} ms`],
   ["Uptime",`${Math.round(data.uptime_seconds)} s`]].forEach(([label,value])=>{
     const card=appendText(panel,"div","", "metric"); appendText(card,"span",label); appendText(card,"strong",value);
   });
}
async function showRequest(id) {
  const data=await api(`/api/telemetry/requests/${encodeURIComponent(id)}`);
  const panel=$("#request-detail"); panel.replaceChildren();
  appendText(panel,"p",`${data.request.method} ${data.request.route} · ${data.request.status_code} · ${data.request.latency_ms} ms`);
  appendText(panel,"code",data.request.request_id);
  const timeline=appendText(panel,"div","", "timeline");
  data.events.forEach(event=>appendText(timeline,"p",`+${event.relative_ms} ms · ${event.severity} · ${event.event_name} · ${event.failure_type}`));
  appendText(panel,"p",data.interpretation);
  const link=appendText(panel,"a","Export request"); link.href=`/api/telemetry/requests/${encodeURIComponent(id)}/export`;
  $("#request-analysis").replaceChildren(); $("#request-dialog").showModal();
}
async function analyzeRequest(id) {
  const data=await api(`/api/telemetry/requests/${encodeURIComponent(id)}/analyze`,{method:"POST",
    headers:{"Content-Type":"application/json"},body:JSON.stringify({provider:$("#provider-selector").value,force_refresh:false})});
  await showRequest(id); renderAnalysis($("#request-analysis"),data,"Request");
}
function renderRows(rows) {
  const body=$("#request-rows"); body.replaceChildren();
  rows.forEach(row=>{const tr=document.createElement("tr");
    [new Date(row.completed_at).toLocaleTimeString(),row.method,row.route,row.status_code,
     `${row.latency_ms} ms`,row.failure_type].forEach(value=>appendText(tr,"td",value));
    const idCell=appendText(tr,"td","");const idCode=appendText(idCell,"code",row.request_id,"request-id");
    idCode.title=row.request_id;
    const actions=appendText(tr,"td","","table-actions"); const actionItems=[["View",()=>showRequest(row.request_id)]];
    if(row.category==="business")actionItems.push(["Analyze",()=>analyzeRequest(row.request_id)]);
    actionItems.forEach(([label,handler])=>{const button=appendText(actions,"button",label);button.onclick=handler;});
    if(row.category!=="business")appendText(actions,"span","Internal control request","muted");
    const link=appendText(actions,"a","Export");link.href=`/api/telemetry/requests/${encodeURIComponent(row.request_id)}/export`; tr.append(actions);body.append(tr);
  });
}
async function refreshTelemetry() {
  if (polling || document.hidden) return; polling=true;
  try {const [summary,session]=await Promise.all([api("/api/telemetry/session/summary"),api(`/api/telemetry/session?${filters()}`)]);
    renderMetrics(summary);renderRows(session.requests);await providerStatus();
  } catch(error){$("#provider-status").textContent=`Telemetry unavailable: ${error.message}`;} finally{polling=false;}
}
$("#refresh-telemetry").onclick=refreshTelemetry;
$("#analyze-session").onclick=async()=>renderAnalysis($("#session-analysis"),await api("/api/telemetry/session/analyze",
  {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({provider:$("#provider-selector").value,force_refresh:false})}),"Session");
$("#reset-session").onclick=async()=>{if(confirm("Reset process-local telemetry? Azure telemetry is unaffected.")){await api("/api/telemetry/session/reset",{method:"POST"});await refreshTelemetry();}};
$("#auto-refresh").onchange=()=>schedulePolling();
function schedulePolling(){clearInterval(pollTimer);if($("#auto-refresh").checked)pollTimer=setInterval(refreshTelemetry,2000);}
document.addEventListener("visibilitychange",()=>{if(!document.hidden)refreshTelemetry();});
schedulePolling();refreshTelemetry();
