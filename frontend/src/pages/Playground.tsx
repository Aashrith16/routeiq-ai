import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { ChevronDown, ChevronUp, Copy, MessageSquare, Play, Settings2, Square, Trash2 } from "lucide-react";
import Markdown from "react-markdown";
import { Link } from "react-router-dom";
import { api, ApiError, streamChat } from "../lib/api";
import { useResource } from "../lib/resource";
import { cacheNames, Empty, Notice, PageTitle, PanelHeading, RequestDetails, Status, modelName, ms, number, strategies } from "../components";
import type { ChatPayload, ChatResponse, InferenceMode } from "../types";

export default function Playground() {
  const [prompt, setPrompt] = useState("");
  const [selection, setSelection] = useState("fixed_3b");
  const [mode, setMode] = useState<InferenceMode>("balanced");
  const [outputBudget, setOutputBudget] = useState("128");
  const [preferLatency, setPreferLatency] = useState(false);
  const hardware = useResource(api.resources, selection === "resource_aware");
  const [cache, setCache] = useState<ChatPayload["cache"]>("off");
  const [format, setFormat] = useState("");
  const [requiredFields, setRequiredFields] = useState("");
  const [cascade, setCascade] = useState(false);
  const [fallback, setFallback] = useState("default");
  const [result, setResult] = useState<ChatResponse>();
  const [wall, setWall] = useState<number>();
  const [error, setError] = useState<ApiError>();
  const [streaming, setStreaming] = useState(false);
  const [streamStatus, setStreamStatus] = useState("");
  const [partial, setPartial] = useState("");
  const [running, setRunning] = useState(false);
  const [notice, setNotice] = useState("");
  const [inspector, setInspector] = useState(false);
  const [copied, setCopied] = useState(false);
  const active = useRef<AbortController | null>(null);
  const router = useResource(api.router);
  const models = useResource(api.models);
  const cacheStatus = useResource(api.cache);
  useEffect(() => () => active.current?.abort(), []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!prompt.trim() || active.current) return;
    const fields = format === "json_object" ? requiredFields.split(",").map(value => value.trim()).filter(Boolean) : [];
    setNotice(""); setError(undefined); setCopied(false); setPartial(""); setStreamStatus("");
    if (fields.length > 12 || fields.some(value => value.length > 80)) {
      setError(new ApiError("Use up to 12 required field names, with at most 80 characters each.", 0));
      return;
    }
    const payload: ChatPayload = {model: selection, prompt, cache,
      cascade: Boolean(format && cascade), required_fields: fields};
    if (selection === "ml" || selection === "fixed_3b" || selection === "day2_reference" || selection === "resource_aware") {
      payload.model = "auto";
      payload.strategy = selection;
    }
    if (selection === "resource_aware") {
      payload.inference = {mode, max_output_tokens: Number(outputBudget), prefer_latency: preferLatency};
    }
    if (format === "integer" || format === "json_object") payload.expected_format = format;
    if (fallback !== "default") payload.fallback = fallback === "on";

    const controller = new AbortController();
    active.current = controller;
    setResult(undefined); setWall(undefined); setRunning(true);
    const started = performance.now();
    try {
      const answer = streaming ? await streamChat({...payload, fallback: false}, controller.signal, (kind, data) => {
        if (active.current !== controller) return;
        if (data.content) setPartial(previous => previous + data.content);
        if (kind === "cached") setStreamStatus("Cached response");
        else if (kind === "content") setStreamStatus("Receiving output");
        else if (data.model) setStreamStatus("Provider dispatched / " + modelName(data.model));
        else setStreamStatus(data.state === "selecting" ? "Selecting a model" : "Accepted");
      }) : await api.chat(payload, controller.signal);
      if (active.current === controller) {
        setResult(answer);
        setWall(performance.now() - started);
      }
    } catch (reason) {
      if (active.current === controller && !controller.signal.aborted) {
        setError(reason instanceof ApiError ? reason : new ApiError("Inference could not be completed.", 0));
      }
    } finally {
      if (active.current === controller) {
        active.current = null;
        setRunning(false);
      }
    }
  }

  function cancel() {
    active.current?.abort();
    active.current = null;
    setRunning(false);
    setNotice(streaming ? "Stream cancelled. Any visible text is partial. Provider termination may be unconfirmed."
      : "Stopped waiting. The gateway may finish the request and record it in Routing & traces.");
  }

  async function copy() {
    if (!result) return;
    try { await navigator.clipboard.writeText(result.response); setCopied(true); }
    catch { setNotice("Clipboard access is unavailable. Select the response text to copy it."); }
  }

  return <>
    <PageTitle title="Playground" description="Run a prompt and inspect the gateway’s routing and inference decisions.">
      <button className="button" onClick={() => setInspector(!inspector)} aria-expanded={inspector}>
        {inspector ? <ChevronUp size={16}/> : <ChevronDown size={16}/>} Inspector
      </button>
    </PageTitle>
    <div className="playground-grid surface">
            <div className="inference-toolbar glass" aria-label="Inference controls">
              <label>Routing strategy<select value={selection} onChange={event => setSelection(event.target.value)}>
                <optgroup label="Gateway routing">
                  <option value="fixed_3b">Fixed 3B · baseline</option>
                  {router.data?.available_strategies.includes("resource_aware") && <option value="resource_aware">Resource-aware</option>}
                  <option value="ml" disabled={router.data?.status !== "ready"}>Experimental ML</option>
                  {router.data?.available_strategies.includes("day2_reference") && <option value="day2_reference">Day 2 reference</option>}
                </optgroup>
                <optgroup label="Manual model">
                  {["qwen2.5:1.5b","qwen2.5:3b","qwen2.5:7b"].map(name =>
                    <option key={name} value={name} disabled={models.data?.models.some(model => model.name === name && !model.available)}>
                      {modelName(name)}
                    </option>)}
                </optgroup>
              </select></label>
              <div className="inference-actions">
                <button type="button" className="icon-button" title="Clear workspace" aria-label="Clear workspace" disabled={running}
                  onClick={() => {setPrompt(""); setResult(undefined); setError(undefined); setNotice(""); setCopied(false); setWall(undefined);}}>
                  <Trash2 size={16}/>
                </button>
                {running ? <button className="button" type="button" onClick={cancel}><Square size={14}/> {streaming ? "Stop generation" : "Stop waiting"}</button> :
                  <button className="button primary" disabled={!prompt.trim()} type="submit" form="inference-form"><Play size={15}/> Run inference</button>}
              </div>
            </div>
      {result && <div className="result-strip" aria-label="Inference result summary">
        <div><span>Responding model</span><strong>{modelName(result.responding_model)}</strong></div>
        <div><span>Strategy</span><strong>{strategies[result.routing_strategy]}</strong></div>
        <div><span>Gateway latency</span><strong>{ms(result.latency_ms)}</strong></div>
        <div><span>{result.resource ? "Generated tokens" : "New tokens"}</span><strong>{number(result.resource ? result.live_output_tokens : result.live_total_tokens)}{result.live_token_totals_complete === false ? " · Partial" : ""}</strong></div>
        <div><span>Cache outcome</span><strong>{cacheNames[result.cache_status]}</strong></div>
      </div>}
      <section className="prompt-workspace">
        <form id="inference-form" onSubmit={submit}>
          <PanelHeading title="Request" action={<span className="tabular prompt-count">{prompt.length.toLocaleString()} / 8,000</span>}/>
          <div className="play-form">
            <textarea id="prompt" aria-label="Prompt" placeholder="Enter a prompt for the model…" value={prompt} onChange={event => setPrompt(event.target.value)}
              maxLength={8000} required spellCheck={false} rows={4}/>
            {selection === "resource_aware" && <div className="advanced-grid">
              <label>Inference mode<select value={mode} onChange={event => setMode(event.target.value as InferenceMode)}>
                <option value="economy">Economy</option><option value="balanced">Balanced</option><option value="quality">Quality</option>
              </select></label>
              <label>Maximum output tokens<input type="number" required min={1} max={1024} step={1}
                value={outputBudget} onChange={event => setOutputBudget(event.target.value)}/></label>
              <label className="check"><input type="checkbox" checked={preferLatency}
                onChange={event => setPreferLatency(event.target.checked)}/> Prefer lower latency where possible</label>
              <p className="muted">{mode === "economy" ? "Prefer a smaller eligible model."
                : mode === "balanced" ? "Consider the frozen router and available resources." : "Prefer the largest eligible model."}</p>
              <p className="muted">Hardware {hardware.data?.state ?? "unavailable"}
                {hardware.data?.temperature_c != null ? " / " + hardware.data.temperature_c + " °C" : ""}.</p>
            </div>}
            <label className="check"><input type="checkbox" checked={streaming} disabled={running || !!format || fallback === "on"}
              onChange={event => setStreaming(event.target.checked)}/> Stream response</label>
            {streaming && <p className="muted">Live streaming uses unrestricted text without fallback or cascading.</p>}
            <details className="advanced">
              <summary><Settings2 size={15}/> Advanced settings <ChevronDown size={15} className="summary-chevron"/></summary>
              <div className="advanced-grid">
                <label>Response cache<select value={cache} onChange={event => setCache(event.target.value as ChatPayload["cache"])}>
                  <option value="off">Off</option><option value="exact">Exact match</option>
                  <option value="semantic" disabled={cacheStatus.data?.semantic_ready === false}>Semantic and exact</option>
                </select><small>Eligible public definitions only.</small></label>
                <label>Expected response<select value={format} onChange={event => {setFormat(event.target.value); if (event.target.value) setStreaming(false);}}>
                  <option value="">Unrestricted text</option><option value="integer">Integer</option><option value="json_object">JSON object</option>
                </select></label>
                {format === "json_object" && <label>Required JSON fields<input value={requiredFields}
                  onChange={event => setRequiredFields(event.target.value)} placeholder="status, result"/></label>}
                <label>Operational fallback<select value={fallback} onChange={event => {setFallback(event.target.value); if (event.target.value === "on") setStreaming(false);}}>
                  <option value="default">Gateway default</option><option value="on">Enabled</option><option value="off">Disabled</option>
                </select></label>
                <label className="check"><input type="checkbox" checked={Boolean(format && cascade)}
                  disabled={!format} onChange={event => setCascade(event.target.checked)}/> Cascade on format failure</label>
              </div>
            </details>
          </div>
        </form>
      </section>
        <section className="response-workspace">
          <PanelHeading title="Response" action={result && <button className="button" onClick={copy}><Copy size={14}/> {copied ? "Copied" : "Copy"}</button>}/>
          {notice && <p className="workspace-notice" role="status">{notice}</p>}
          {error && <div className="response-body"><Notice message={error.message}/>
            {error.requestId && <Link to={"/traces?request=" + error.requestId}>Inspect failed request</Link>}</div>}
          {running && <div className="response-body pending" role="status"><span className="loader"/> {streaming ? streamStatus || "Opening stream" : "Waiting for the gateway to complete inference"}…</div>}
          {!result && partial && <div className="response-body"><p className="muted">{running ? "Live output" : "Partial response"}</p>
            <p style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{partial}</p></div>}
          {!running && !result && !error && !partial && <Empty title="No response yet" kind="activity">Run a prompt to see the generated response here.</Empty>}
          {result && <div className="response-body">
            <div className="response-meta"><Status ok>Complete</Status>
              <span className="tabular muted">Round trip {ms(wall)}</span></div>
            {result.delivery?.mode && <p className="muted">
              {result.delivery.mode === "cache" ? "Cached delivery" : "First content " + ms(result.delivery.ttft_ms)}
              {" / Finish " + (result.delivery.finish_reason ?? "unavailable")}
              {" / Output " + number(result.output_tokens)}
              {result.tokens_per_second != null ? " / " + number(result.tokens_per_second, 1) + " tok/s" : ""}
            </p>}
            <div className="markdown"><Markdown skipHtml components={{
              a: ({children, href}) => <a href={href} target="_blank" rel="noreferrer">{children}</a>,
              img: ({alt}) => <span>{alt}</span>,
            }}>{result.response}</Markdown></div>
          </div>}
        </section>
    </div>
      {inspector && <aside className="surface inspector playground-inspector" aria-label="Inference inspector">
        <PanelHeading title="Inference inspector" action={result && <Link className="quiet-link" to={"/traces?request=" + result.request_id}>Open trace</Link>}/>
        {result ? <RequestDetails row={result}/> : <div className="inspector-placeholder"><MessageSquare size={20}/>
          <p>Routing, cache, timing, and token details appear after a request completes.</p></div>}
      </aside>}
  </>;
}
