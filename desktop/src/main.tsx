import React from "react";
import ReactDOM from "react-dom/client";
import "./styles.css";
import App from "./App";
import Overlay from "./Overlay";

const overlay = new URLSearchParams(location.search).get("view") === "overlay";
if (overlay) document.documentElement.style.background = "transparent";

ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
  <React.StrictMode>{overlay ? <Overlay /> : <App />}</React.StrictMode>,
);
