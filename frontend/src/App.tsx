import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Activity, ChartNoAxesCombined, Database, FlaskConical, LayoutDashboard, Menu, PanelLeftClose, PanelLeftOpen, Waypoints, Columns3 } from "lucide-react";
import { BrowserRouter, NavLink, Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { api } from "./lib/api";
import { useResource } from "./lib/resource";
import { Loading, Status } from "./components";
import { CachePage, HealthPage, TracesPage } from "./pages/Operations";

const Overview = lazy(() => import("./pages/Overview"));
const Playground = lazy(() => import("./pages/Playground"));
const ModelArena = lazy(() => import("./pages/ModelArena"));
const BenchmarkLab = lazy(() => import("./pages/BenchmarkLab"));
const navigation = [
  {path:"/", label:"Overview", icon:LayoutDashboard},
  {path:"/playground", label:"Playground", icon:FlaskConical},
  {path:"/traces", label:"Routing & traces", icon:Waypoints},
  {path:"/cache", label:"Semantic cache", icon:Database},
  {path:"/arena", label:"Model Arena", icon:Columns3},
  {path:"/benchmarks", label:"Benchmark lab", icon:ChartNoAxesCombined},
  {path:"/system", label:"System health", icon:Activity},
];

function Shell() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobile, setMobile] = useState(false);
  const mobileToggle = useRef<HTMLButtonElement>(null);
  const sidebar = useRef<HTMLElement>(null);
  const health = useResource(api.health);
  const {pathname} = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  useEffect(() => {
    if (!mobile) return;
    sidebar.current?.querySelector<HTMLAnchorElement>("nav a[aria-current=page]")?.focus();
    function close(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setMobile(false);
        mobileToggle.current?.focus();
      }
    }
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [mobile]);
  const page = navigation.find(item => item.path === pathname);
  return <div className={"shell " + (collapsed ? "collapsed " : "") + (mobile ? "mobile-open" : "")}>
    <a className="skip-link" href="#content">Skip to content</a>
    {mobile && <button className="nav-backdrop" aria-label="Close navigation" onClick={() => setMobile(false)}/>}
    <aside ref={sidebar} className="sidebar" id="workspace-sidebar" aria-label="Workspace sidebar">
      <NavLink to="/" className="brand" onClick={() => setMobile(false)} title="RouteIQ AI">
        <img src="/routeiq.svg" alt=""/><span>RouteIQ <b>AI</b></span>
      </NavLink>
      <div className="nav-label">Workspace</div>
      <nav aria-label="Primary">{navigation.map(({path, label, icon:Icon}) =>
        <NavLink end={path === "/"} key={path} to={path} title={label} aria-label={label} onClick={() => setMobile(false)}>
          <Icon size={17}/><span>{label}</span>
        </NavLink>)}</nav>
      <div className="sidebar-bottom">
        <NavLink to="/system" title="Gateway status" className="gateway" onClick={() => setMobile(false)}>
          <Status ok={health.data ? true : health.error ? false : undefined}>
            {health.data ? "Gateway online" : health.error ? "Gateway unavailable" : "Checking gateway"}</Status>
          <small>Local instance</small>
        </NavLink>
        <button className="sidebar-toggle icon-button" title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} aria-expanded={!collapsed} onClick={() => setCollapsed(!collapsed)}>
          {collapsed ? <PanelLeftOpen size={17}/> : <PanelLeftClose size={17}/>}
        </button>
      </div>
    </aside>
    <div className="workspace">
      <div className="topbar"><div className="topbar-path">
        <button ref={mobileToggle} className="mobile-toggle icon-button" aria-label="Toggle navigation" aria-controls="workspace-sidebar"
          aria-expanded={mobile} onClick={() => setMobile(!mobile)}><Menu size={18}/></button>
        <span className="muted">Workspace</span><span className="path-divider">/</span><span>{page?.label}</span>
      </div><span className="topbar-instance tabular"><span className="topbar-local-dot"/> LOCAL INSTANCE</span></div>
      <main id="content" className="content"><Suspense fallback={<Loading/>}><Outlet/></Suspense></main>
    </div>
  </div>;
}

export default function App() {
  return <BrowserRouter><Routes><Route element={<Shell/>}>
    <Route index element={<Overview/>}/>
    <Route path="playground" element={<Playground/>}/>
    <Route path="traces" element={<TracesPage/>}/>
    <Route path="cache" element={<CachePage/>}/>
    <Route path="arena" element={<ModelArena/>}/>
    <Route path="benchmarks" element={<BenchmarkLab/>}/>
    <Route path="system" element={<HealthPage/>}/>
    <Route path="*" element={<Navigate replace to="/"/>}/>
  </Route></Routes></BrowserRouter>;
}
