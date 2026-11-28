import { useCallback, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Search, Trash2 } from "lucide-react";
import { api } from "../lib/api";
import { useResource } from "../lib/resource";
import { Empty, Loading, Metric, Notice, PageTitle, PanelHeading, Refresh, RequestDetails, RequestTable,
  Status, cacheNames, date, modelName, ms, number, percent, strategies, unknown } from "../components";
import type { Attempt, Trace } from "../types";

function NativeTimings({attempt}: {attempt: Attempt}) {
  const stages = [
    {name: "Load", value: attempt.load_ms, tone: "load"},
    {name: "Prompt evaluation", value: attempt.prompt_eval_ms, tone: "prompt"},
    {name: "Generation", value: attempt.generation_ms, tone: "generation"},
  ];
  const total = stages.reduce((sum, stage) => sum + Math.max(0, stage.value ?? 0), 0);
  if (!total) return null;
  return <div className="native-timings">
    <div className="native-timing-bar" aria-hidden="true">{stages.map(stage =>
      <span key={stage.tone} className={stage.tone} style={{width: percent(Math.max(0, stage.value ?? 0) / total)}}/>)}</div>
    <div className="attempt-data" aria-label="Measured model phases">{stages.map(stage =>
      <span key={stage.tone}>{stage.name} <span className="tabular">{ms(stage.value)}</span></span>)}</div>
  </div>;
}

function AttemptHistory({trace}: {trace: Trace}) {
  const started = Date.parse(trace.request.timestamp);
  const durations = trace.attempts.map(attempt => Math.max(0, Date.parse(attempt.timestamp) - started));
  const maxTime = Math.max(1, trace.request.latency_ms, ...trace.attempts.map((item, i) => durations[i] + item.latency_ms));
  return <section className="attempt-section">
    <PanelHeading title="Model attempt sequence" detail="Positions use recorded start times. Bars show measured attempt durations."/>
    {trace.attempts.length ? <div className="attempt-list">
      <div className="attempt-scale tabular muted"><span>Request start</span><span>{ms(maxTime)}</span></div>
      {trace.attempts.map((item, i) => <div className="attempt-item" key={i}>
        <div className="attempt-head"><strong>{i + 1}. {modelName(item.model)}</strong>
          <Status ok={item.status === "success"}>{item.status === "success" ? "Success" : "Failed"}</Status></div>
        <div className="attempt-track" aria-label={modelName(item.model) + " measured start and duration"}>
          <div style={{left: (durations[i] / maxTime * 100) + "%", width: (item.latency_ms / maxTime * 100) + "%"}}/>
        </div>
        <div className="attempt-data"><span className="tabular">{ms(item.latency_ms)} wall</span>
          <span>{number(item.total_tokens)} tokens</span></div>
        <NativeTimings attempt={item}/>
        {item.error_message && <p className="muted">{item.error_message}</p>}
      </div>)}
    </div> : <Empty title="No model attempts">This request was served from cache or ended before generation.</Empty>}
  </section>;
}

export function TracesPage() {
  const [params, setParams] = useSearchParams();
  const requestId = params.get("request");
  const [page, setPage] = useState(0);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [strategy, setStrategy] = useState("");
  const pageSize = 25;
  const list = useResource(useCallback((signal: AbortSignal) => api.requests(pageSize, page * pageSize, signal), [page]));
  const detail = useResource(useCallback((signal: AbortSignal) => api.trace(requestId ?? "", signal), [requestId]), !!requestId);
  const needle = query.trim().toLowerCase();
  const rows = (list.data ?? []).filter(row => (!status || row.status === status) && (!strategy || row.routing_strategy === strategy) &&
    (!needle || [row.request_id, row.selected_model, row.responding_model, strategies[row.routing_strategy],
      cacheNames[row.cache_status]].some(value => value?.toLowerCase().includes(needle))));
  const trace = detail.data?.request.request_id === requestId ? detail.data : undefined;
  return <>
    <PageTitle title="Routing & traces" description="Inspect how each live request was routed, served, and recorded.">
      <Refresh loading={list.loading} onClick={() => {list.refresh(); if (requestId) detail.refresh();}}/>
    </PageTitle>
    <section className="surface">
      <PanelHeading title="Request history" detail="Filters apply to the current page."/>
      <div className="table-controls">
        <label className="search-input"><Search size={16}/><input aria-label="Search requests" placeholder="Search ID, model, or cache outcome"
          value={query} onChange={event => setQuery(event.target.value)}/></label>
        <select aria-label="Filter by status" value={status} onChange={event => setStatus(event.target.value)}>
          <option value="">All statuses</option><option value="success">Success</option><option value="failure">Failed</option>
        </select>
        <select aria-label="Filter by strategy" value={strategy} onChange={event => setStrategy(event.target.value)}>
          <option value="">All strategies</option>{Object.entries(strategies).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </div>
      {list.error ? <Notice message={list.error} retry={list.refresh}/> : list.loading ? <Loading/> : <RequestTable rows={rows} selected={requestId}/>}
      <div className="pagination"><span>Page {page + 1}{list.data ? " · " + rows.length + " shown" : ""}</span>
        <button className="button" disabled={page === 0 || list.loading} onClick={() => setPage(page - 1)}>Previous</button>
        <button className="button" disabled={list.data?.length !== pageSize || list.loading} onClick={() => setPage(page + 1)}>Next</button></div>
    </section>
    <section className="surface trace-panel">
      <PanelHeading title="Trace inspector" detail={requestId ?? undefined}
        action={requestId && <button className="button" onClick={() => setParams({})}>Close trace</button>}/>
      {!requestId && <Empty title="Select a request">Open a request ID above to see its model attempts and timing.</Empty>}
      {requestId && !trace && (detail.error ? <Notice message={detail.error} retry={detail.refresh}/> : <Loading label="Loading request trace…"/>)}
      {trace && <div className="trace-grid"><AttemptHistory trace={trace}/><div className="trace-details"><RequestDetails row={trace.request}/></div></div>}
    </section>
  </>;
}

async function loadCache(signal: AbortSignal) {
  const [stats, rows] = await Promise.all([api.cache(signal), api.requests(100, 0, signal)]);
  return {stats, rows: rows.filter(row => row.cache_lookup_ms != null).slice(0, 12)};
}

export function CachePage() {
  const resource = useResource(loadCache);
  const [token, setToken] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const stats = resource.data?.stats;
  const hits = stats ? stats.exact_hits + stats.semantic_hits : undefined;
  async function invalidate(event: FormEvent) {
    event.preventDefault();
    if (busy || !token.trim()) return;
    setBusy(true); setError("");
    try {
      const result = await api.invalidate(token.trim());
      setToken(""); dialog.current?.close(); resource.refresh();
      setMessage(result.deleted.toLocaleString() + " cache entries invalidated.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Cache invalidation failed.");
    } finally { setBusy(false); }
  }
  return <>
    <PageTitle title="Semantic cache" description="Inspect response reuse, compatibility settings, and lookup performance.">
      <div className="action-group"><Refresh loading={resource.loading} onClick={resource.refresh}/>
        <button className="button" disabled={!stats?.entries} onClick={() => {setToken(""); setError(""); setMessage(""); dialog.current?.showModal();}}>
          <Trash2 size={15}/> Invalidate cache</button></div>
    </PageTitle>
    {message && <div className="callout" role="status">{message}</div>}
    {resource.error && <Notice message={resource.error} retry={resource.refresh}/>}
    {resource.loading && !stats && <Loading/>}
    {stats && <>
      <div className="surface glass metrics" aria-label="Cache totals">
        <Metric label="Exact hits" value={number(stats.exact_hits)} detail="Identical request content"/>
        <Metric label="Semantic hits" value={number(stats.semantic_hits)} detail="Compatible definition prompts"/>
        <Metric label="Cache misses" value={number(stats.misses)} detail="Eligible lookups without reuse"/>
        <Metric label="Stored entries" value={number(stats.entries)} detail="Unexpired responses"/>
      </div>
      <section className="surface cache-policy">
        <PanelHeading title="Reuse policy" detail="Caching is disabled by default and can be enabled for eligible requests in Playground."/>
        <div className="policy-grid">
          <div><span>Exact matching</span><Status ok={stats.exact_ready}>{stats.exact_ready ? "Ready" : "Unavailable"}</Status></div>
          <div><span>Semantic matching</span><Status ok={stats.semantic_ready}>{stats.semantic_ready ? "Ready" : "Unavailable"}</Status></div>
          <div><span>Similarity threshold</span><strong className="tabular">{number(stats.similarity_threshold, 3)}</strong></div>
          <div><span>Expiry</span><strong>{stats.ttl_seconds % 3600 === 0
            ? number(stats.ttl_seconds / 3600) + (stats.ttl_seconds === 3600 ? " hour" : " hours")
            : stats.ttl_seconds % 60 === 0 ? number(stats.ttl_seconds / 60) + " min" : number(stats.ttl_seconds) + " s"}</strong>
            <small className="tabular muted">{number(stats.ttl_seconds)} seconds</small></div>
          <div><span>Avoided inference calls</span><strong className="tabular">{number(hits)}</strong></div>
        </div>
        <p className="section-note">Reuse is limited to compatible public definitions. Semantic similarity alone does not establish answer equivalence.</p>
      </section>
      {!!hits && stats.misses > 0 && <section className="surface reuse-mix">
        <PanelHeading title="Lookup outcomes" detail="Eligible lookups recorded by the gateway"/>
        <div className="reuse-track" role="img" aria-label={hits + (hits === 1 ? " hit" : " hits") + " and "
          + stats.misses + (stats.misses === 1 ? " miss" : " misses")}>
          <span style={{width: percent(hits / (hits + stats.misses))}}/>
        </div>
        <div className="reuse-labels"><span>{number(hits)} {hits === 1 ? "hit" : "hits"}</span>
          <span>{number(stats.misses)} {stats.misses === 1 ? "miss" : "misses"}</span></div>
      </section>}
      <section className="surface"><PanelHeading title="Recent lookups" detail="Cache activity within the latest 100 live requests"/>
        {resource.data?.rows.length ? <div className="table-wrap" role="region" aria-label="Recent cache lookups" tabIndex={0}><table>
          <thead><tr><th>Request</th><th>Time</th><th>Outcome</th><th className="numeric">Lookup</th><th className="numeric">Similarity</th></tr></thead>
          <tbody>{resource.data.rows.map(row => <tr key={row.request_id}><td><Link className="tabular" to={"/traces?request=" + row.request_id}>{row.request_id.slice(0,8)}</Link></td>
            <td className="nowrap">{date(row.timestamp)}</td><td>{cacheNames[row.cache_status]}</td>
            <td className="numeric tabular">{ms(row.cache_lookup_ms)}</td><td className="numeric tabular">{number(row.cache_similarity, 3)}</td></tr>)}</tbody>
        </table></div> : <Empty title="No cache lookups yet" kind="cache">Enable caching for a public definition prompt to record a lookup.</Empty>}
      </section>
    </>}
    <dialog ref={dialog} aria-labelledby="invalidate-title" onClose={() => {setToken(""); setError("");}} onCancel={event => {if (busy) event.preventDefault();}}>
      <form onSubmit={invalidate}>
        <h2 id="invalidate-title">Invalidate cached responses?</h2>
        <p>All stored responses will be removed. Request history and cache counters will remain available.</p>
        <label>Local admin token<input type="password" value={token} autoComplete="off" onChange={event => setToken(event.target.value)} required/></label>
        {error && <Notice message={error}/>}
        <div className="dialog-actions"><button className="button" type="button" disabled={busy} onClick={() => dialog.current?.close()}>Cancel</button>
          <button className="button primary" type="submit" disabled={busy || !token.trim()}>{busy ? "Invalidating…" : "Confirm invalidation"}</button></div>
      </form>
    </dialog>
  </>;
}

const readable = <T,>(value: PromiseSettledResult<T>) => value.status === "fulfilled" ? value.value : undefined;
async function loadSystem(signal: AbortSignal) {
  const [health, models, router, summary, cache, hardware] = await Promise.allSettled([
    api.health(signal), api.models(signal), api.router(signal), api.summary(signal), api.cache(signal), api.resources(signal),
  ]);
  return {health: readable(health), models: readable(models)?.models, router: readable(router), summary: readable(summary),
    cache: readable(cache), hardware: readable(hardware), issue: health.status === "rejected" ? (health.reason as Error).message : undefined};
}
export function HealthPage() {
  const {data, loading, refresh} = useResource(loadSystem);
  const core = !!(data?.health || data?.router || data?.summary);
  return <>
    <PageTitle title="System health" description="Inspect the local gateway, installed models, and router readiness.">
      <Refresh loading={loading} onClick={refresh}/>
    </PageTitle>
    {loading && !data && <Loading label="Checking services…"/>}
    {data?.issue && <Notice message={data.issue} retry={refresh}/>}
    {data && <div className="system-grid">
      <section className="surface glass"><PanelHeading title="Services" detail="Latest connectivity check"/>
        <dl className="system-list">
          <div><dt>FastAPI gateway</dt><dd><Status ok={core}>{core ? "Connected" : "Unavailable"}</Status></dd></div>
          <div><dt>Ollama</dt><dd><Status ok={!!(data.health || data.models)}>{data.health || data.models ? "Connected" : "Unavailable"}</Status></dd></div>
          <div><dt>SQLite</dt><dd><Status ok={!!data.summary}>{data.summary ? "Connected" : "Unavailable"}</Status></dd></div>
          <div><dt>Semantic cache</dt><dd><Status ok={data.cache?.semantic_ready}>{data.cache?.semantic_ready ? "Ready" : "Unavailable"}</Status></dd></div>
          <div><dt>Gateway version</dt><dd className="tabular">{data.health?.version ?? unknown}</dd></div>
        </dl></section>
      <section className="surface"><PanelHeading title="Router artifact" detail="Local supervised model"/>
        <dl className="system-list">
          <div><dt>Status</dt><dd><Status ok={data.router?.status === "ready"}>{data.router?.status === "ready" ? "Ready"
            : data.router?.status === "untrained" ? "Untrained" : data.router?.status === "invalid" ? "Invalid" : "Unavailable"}</Status></dd></div>
          <div><dt>Algorithm</dt><dd>{data.router?.algorithm ?? unknown}</dd></div>
          <div><dt>Version</dt><dd className="tabular">{data.router?.model_version ?? data.router?.artifact_version ?? unknown}</dd></div>
          <div><dt>Training samples</dt><dd className="tabular">{number(data.router?.training_samples)}</dd></div>
          <div><dt>Confidence calibration</dt><dd>{data.router?.calibration === "none" ? "Uncalibrated" : data.router?.calibration ?? unknown}</dd></div>
        </dl></section>
      <section className="surface system-models"><PanelHeading title="Inference resources" detail="Latest on-demand GPU and Ollama sample"/>
        <dl className="system-list">
          <div><dt>Thermal state</dt><dd>{data.hardware?.state ?? unknown}</dd></div>
          <div><dt>GPU temperature</dt><dd>{data.hardware?.temperature_c == null ? unknown : data.hardware.temperature_c + " °C"}</dd></div>
          <div><dt>VRAM used / total</dt><dd>{data.hardware?.used_mib == null ? unknown : number(data.hardware.used_mib) + " / " + number(data.hardware.total_mib) + " MiB"}</dd></div>
          <div><dt>GPU utilization</dt><dd>{data.hardware?.utilization_pct == null ? unknown : data.hardware.utilization_pct + "%"}</dd></div>
          <div><dt>Resident models</dt><dd>{data.hardware?.resident?.map(item => modelName(item.model)).join(", ") || (data.hardware?.resident ? "None" : unknown)}</dd></div>
          <div><dt>Sample time</dt><dd>{data.hardware?.timestamp ? new Date(data.hardware.timestamp).toLocaleTimeString() : unknown}</dd></div>
          <div><dt>Active requests</dt><dd>{number(data.hardware?.active_requests)}</dd></div>
        </dl>
      </section>
      <section className="surface system-models"><PanelHeading title="Model availability" detail="Configured Qwen models reported by Ollama"/>
        {data.models?.length ? <dl className="system-list">{data.models.map(model => <div key={model.name}>
          <dt>{modelName(model.name)} <span className="muted tabular">{model.name}</span></dt>
          <dd><Status ok={model.available}>{model.available ? "Installed" : "Unavailable"}</Status></dd>
        </div>)}</dl> : <Empty title="Model list unavailable">Check the Ollama connection and refresh.</Empty>}
      </section>
    </div>}
  </>;
}
